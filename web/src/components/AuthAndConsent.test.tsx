// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider, useAuth } from '../context/AuthContext';
import { drapeApi } from '../lib/api';
import { WardrobePage } from '../pages/WardrobePage';
import { AuthScreen } from './AuthScreen';
import { ConsentGate } from './ConsentGate';
import { ErrorBoundary } from './ErrorBoundary';
import { ToastProvider } from './Toast';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('AuthScreen, ConsentGate, 401 expiry & ErrorBoundary', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('renders Supabase IdP mode without dev quick sign-in or llm_provider leak', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/v1/health')) {
        return jsonResponse({
          status: 'ok',
          version: '0.1.0',
          environment: 'production',
          database: 'ok',
          storage: null,
          llm_provider: null,
          task_execution_mode: null,
        });
      }
      if (url.endsWith('/v1/auth/providers')) {
        return jsonResponse({
          auth_provider: 'supabase',
          dev_auth_enabled: false,
          supabase_url: 'https://demo.supabase.co',
          supabase_anon_key: 'anon-key',
          firebase_project_id: null,
          firebase_api_key: null,
        });
      }
      if (url.endsWith('/v1/users/me')) {
        return jsonResponse({ error: { code: 'UNAUTHORIZED', message: 'Not logged in', request_id: null } }, 401);
      }
      return jsonResponse({}, 404);
    });
    vi.stubGlobal('fetch', fetchMock);

    render(
      <AuthProvider>
        <AuthScreen />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText('Account Sign-In')).toBeTruthy();
    });

    expect(screen.queryByText('Dev Quick Sign-In')).toBeNull();
    expect(screen.queryByText(/mock/i)).toBeNull();
    expect(screen.queryByText('Your session expired. Please sign in again.')).toBeNull();

    // Switch to Bearer JWT tab and toggle masking
    fireEvent.click(screen.getByText('Bearer JWT'));
    const jwtInput = screen.getByLabelText(/Bearer Access Token/i) as HTMLInputElement;
    expect(jwtInput.type).toBe('password');
    fireEvent.click(screen.getByLabelText('Show token'));
    expect(jwtInput.type).toBe('text');
  });

  it('submits ConsentGate and transitions back to AuthScreen on 401 session expiry', async () => {
    let consentAccepted = false;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/v1/health')) {
        return jsonResponse({
          status: 'ok',
          version: '0.1.0',
          environment: 'development',
          database: 'ok',
          storage: 'local',
          llm_provider: 'mock',
          task_execution_mode: 'local_async',
        });
      }
      if (url.endsWith('/v1/auth/providers')) {
        return jsonResponse({
          auth_provider: 'dev',
          dev_auth_enabled: true,
          supabase_url: null,
          supabase_anon_key: null,
          firebase_project_id: null,
          firebase_api_key: null,
        });
      }
      if (url.endsWith('/v1/users/me') && !consentAccepted) {
        return jsonResponse({
          user_id: 'u-1',
          email: 'asha@drapeai.app',
          auth_provider: 'dev',
          profile: {
            display_name: 'Asha',
            region: 'IN',
            climate_zone: null,
            style_prefs: {},
            undertone: null,
            body_shape: null,
            personalization_note: '',
          },
          latest_consent: null,
        });
      }
      if (url.endsWith('/v1/users/me/consent') && init?.method === 'POST') {
        consentAccepted = true;
        return jsonResponse({
          id: 'c-1',
          policy_version: '2026-11-v1',
          essential_processing: true,
          ml_training_opt_in: false,
          analytics_opt_in: false,
          consented_at: '2026-12-08T00:00:00Z',
        });
      }
      if (url.endsWith('/v1/users/me') && consentAccepted) {
        return jsonResponse({
          user_id: 'u-1',
          email: 'asha@drapeai.app',
          auth_provider: 'dev',
          profile: {
            display_name: 'Asha',
            region: 'IN',
            climate_zone: null,
            style_prefs: {},
            undertone: null,
            body_shape: null,
            personalization_note: '',
          },
          latest_consent: {
            id: 'c-1',
            policy_version: '2026-11-v1',
            essential_processing: true,
            ml_training_opt_in: false,
            analytics_opt_in: false,
            consented_at: '2026-12-08T00:00:00Z',
          },
        });
      }
      if (url.includes('/v1/wardrobes/garments')) {
        return jsonResponse({ error: { code: 'UNAUTHORIZED', message: 'Expired', request_id: null } }, 401);
      }
      return jsonResponse({}, 404);
    });
    vi.stubGlobal('fetch', fetchMock);

    function AuthScreenOrConsent() {
      const { user, isLoading } = useAuth();
      if (isLoading) return null;
      return user ? <ConsentGate /> : <AuthScreen />;
    }

    function TestHarness() {
      return (
        <AuthProvider>
          <AuthScreenOrConsent />
        </AuthProvider>
      );
    }

    render(<TestHarness />);

    await waitFor(() => {
      expect(screen.getByText('Privacy & Consent Preferences')).toBeTruthy();
    });

    fireEvent.click(screen.getByRole('button', { name: /Save Preferences & Continue/i }));
    await waitFor(() => {
      expect(consentAccepted).toBe(true);
    });

    // Simulate a 401 on an active authenticated API call -> global handler flags session expiry
    await expect(drapeApi.listWardrobeGarments('__http_only_cookie__')).rejects.toThrow(/Expired/);
    await waitFor(() => {
      expect(screen.getByText('Your session expired. Please sign in again.')).toBeTruthy();
    });
  });

  it('catches rendering exceptions inside ErrorBoundary and recovers on reset', () => {
    const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    let shouldCrash = true;

    function MaybeCrash() {
      if (shouldCrash) {
        throw new Error('Synthetic render crash');
      }
      return <div>Workspace healthy</div>;
    }

    render(
      <ErrorBoundary>
        <MaybeCrash />
      </ErrorBoundary>,
    );

    expect(screen.getByText('Studio hit an unexpected error')).toBeTruthy();
    expect(screen.getByText('Synthetic render crash')).toBeTruthy();

    shouldCrash = false;
    fireEvent.click(screen.getByRole('button', { name: /Recover Workspace/i }));
    expect(screen.getByText('Workspace healthy')).toBeTruthy();
    consoleSpy.mockRestore();
  });

  it('allows correcting garment and fabric tags inline in WardrobePage', async () => {
    let currentFabric = 'cotton';
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/v1/health')) {
        return jsonResponse({ status: 'ok', version: '0.1.0', environment: 'test', database: 'ok', storage: 'local', llm_provider: 'mock', task_execution_mode: 'local_async' });
      }
      if (url.endsWith('/v1/auth/providers')) {
        return jsonResponse({ auth_provider: 'dev', dev_auth_enabled: true, supabase_url: null, supabase_anon_key: null, firebase_project_id: null, firebase_api_key: null });
      }
      if (url.endsWith('/v1/users/me')) {
        return jsonResponse({
          user_id: 'u-1',
          email: 'asha@drapeai.app',
          auth_provider: 'dev',
          profile: { display_name: 'Asha', region: 'IN', climate_zone: null, style_prefs: {}, undertone: null, body_shape: null, personalization_note: '' },
          latest_consent: { id: 'c-1', policy_version: '2026-11-v1', essential_processing: true, ml_training_opt_in: false, analytics_opt_in: false, consented_at: '2026-12-08T00:00:00Z' },
        });
      }
      if (url.includes('/v1/wardrobes/garments/g-1') && init?.method === 'PATCH') {
        const body = JSON.parse(String(init.body)) as { primary_fabric?: string };
        currentFabric = (body.primary_fabric || 'cotton').toLowerCase().replace(/\s+/g, '_');
        return jsonResponse({
          id: 'g-1',
          wardrobe_id: 'w-1',
          scan_id: 's-1',
          is_in_wardrobe: true,
          garment_type: 'kurta',
          cultural_category: 'south_asian',
          colors: [],
          pattern: 'solid',
          style: 'casual',
          formality: 'smart_casual',
          season: 'summer',
          primary_fabric: currentFabric,
          fabric_confidence: 1.0,
          quality_overall_score: 4.2,
          quality_confidence: 0.85,
          care_guidance: {},
          image_urls: {},
          notes: null,
          is_estimated: false,
          created_at: '2026-12-08T00:00:00Z',
        });
      }
      if (url.includes('/v1/wardrobes/garments')) {
        return jsonResponse({
          items: [
            {
              id: 'g-1',
              wardrobe_id: 'w-1',
              scan_id: 's-1',
              is_in_wardrobe: true,
              garment_type: 'kurta',
              cultural_category: 'south_asian',
              colors: [],
              pattern: 'solid',
              style: 'casual',
              formality: 'smart_casual',
              season: 'summer',
              primary_fabric: currentFabric,
              fabric_confidence: 0.72,
              quality_overall_score: 4.2,
              quality_confidence: 0.85,
              care_guidance: {},
              image_urls: {},
              notes: null,
              is_estimated: true,
              created_at: '2026-12-08T00:00:00Z',
            },
          ],
          total: 1,
        });
      }
      return jsonResponse({}, 404);
    });
    vi.stubGlobal('fetch', fetchMock);

    render(
      <ToastProvider>
        <AuthProvider>
          <WardrobePage />
        </AuthProvider>
      </ToastProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText('Kurta')).toBeTruthy();
    });

    fireEvent.click(screen.getByTitle('Correct garment & fabric tags'));
    const fabricInput = screen.getByDisplayValue('cotton');
    fireEvent.change(fabricInput, { target: { value: 'Chanderi Silk' } });
    fireEvent.click(screen.getByRole('button', { name: /^Save$/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/Chanderi Silk/i).length).toBeGreaterThanOrEqual(2);
    });
  });
});
