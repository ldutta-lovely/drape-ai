import { afterEach, describe, expect, it, vi } from 'vitest';
import { DrapeApiError, drapeApi, resolveMediaUrl } from './api';
import { computePkceChallenge } from './idp';
import { COOKIE_SESSION_SENTINEL, validateApiOrigin } from './storage';
import {
  formatBytes,
  formatConfidencePct,
  formatInputQualityIssue,
  getConfidenceBand,
  labelize,
  parseInputQuality,
} from './format';

describe('format helpers', () => {
  it('formats snake_case labels cleanly', () => {
    expect(labelize('south_asian')).toBe('South Asian');
    expect(labelize('smart_casual')).toBe('Smart Casual');
    expect(labelize(null)).toBe('—');
  });

  it('computes confidence percentages and bands accurately', () => {
    expect(formatConfidencePct(0.843)).toBe(84);
    expect(formatConfidencePct(1.5)).toBe(100);
    expect(formatConfidencePct(-0.2)).toBe(0);

    expect(getConfidenceBand(0.85)).toBe('high');
    expect(getConfidenceBand(0.65)).toBe('medium');
    expect(getConfidenceBand(0.45)).toBe('low');
    expect(getConfidenceBand(0.95, 'low')).toBe('low');
  });

  it('formats byte sizes cleanly', () => {
    expect(formatBytes(512)).toBe('512 B');
    expect(formatBytes(2048)).toBe('2 KB');
    expect(formatBytes(2 * 1024 * 1024)).toBe('2.0 MB');
  });
});

describe('api helpers', () => {
  it('resolves relative signed storage paths and absolute URLs', () => {
    expect(resolveMediaUrl(null)).toBeNull();
    expect(resolveMediaUrl('https://cdn.example.com/a.jpg')).toBe('https://cdn.example.com/a.jpg');
    expect(resolveMediaUrl('/v1/media/signed/users/1/primary.jpg?sig=abc')).toBe(
      '/v1/media/signed/users/1/primary.jpg?sig=abc',
    );
  });

  it('preserves structured DrapeApiError metadata', () => {
    const err = new DrapeApiError('Consent needed', 403, 'CONSENT_REQUIRED', 'req_123');
    expect(err.status).toBe(403);
    expect(err.code).toBe('CONSENT_REQUIRED');
    expect(err.requestId).toBe('req_123');
    expect(err.message).toBe('Consent needed');
  });
});

describe('input quality helpers', () => {
  it('parses structured input_quality metadata safely from scan.context', () => {
    expect(parseInputQuality(null)).toBeNull();
    expect(parseInputQuality({})).toBeNull();
    expect(parseInputQuality({ input_quality: { status: 'invalid' } })).toBeNull();

    const parsed = parseInputQuality({
      input_quality: {
        passed: false,
        status: 'reject',
        width: 240,
        height: 320,
        blur_score: 4.5,
        mean_brightness: 22.0,
        foreground_ratio: 0.38,
        texture_std: 1.8,
        ood_score: null,
        issues: ['synthetic_or_blank', 'underexposed'],
        recommendations: ['Move near indirect daylight.'],
        confidence_multiplier: 0.63,
      },
    });
    expect(parsed).not.toBeNull();
    expect(parsed?.status).toBe('reject');
    expect(parsed?.passed).toBe(false);
    expect(parsed?.blur_score).toBe(4.5);
    expect(parsed?.confidence_multiplier).toBe(0.63);
    expect(parsed?.recommendations).toEqual(['Move near indirect daylight.']);
  });

  it('formats machine quality issue codes for UI chips', () => {
    expect(formatInputQualityIssue('synthetic_or_blank')).toBe('Low Surface Detail');
    expect(formatInputQualityIssue('slightly_blurry')).toBe('Slightly Soft Focus');
    expect(formatInputQualityIssue('out_of_domain')).toBe('Non-Garment / OOD');
    expect(formatInputQualityIssue('custom_flag')).toBe('Custom Flag');
  });
});

describe('storage origin validation', () => {
  it('allows https and localhost http origins while rejecting unsafe schemes', () => {
    expect(validateApiOrigin('')).toBe('');
    expect(validateApiOrigin('https://api.drapeai.app/')).toBe('https://api.drapeai.app');
    expect(validateApiOrigin('http://127.0.0.1:8000/')).toBe('http://127.0.0.1:8000');
    expect(validateApiOrigin('http://localhost:8000')).toBe('http://localhost:8000');

    expect(() => validateApiOrigin('http://evil.example.com')).toThrow(/HTTPS/i);
    expect(() => validateApiOrigin('javascript:alert(1)')).toThrow();
    expect(() => validateApiOrigin('https://user:pass@api.drapeai.app')).toThrow(/credentials/i);
    expect(() => validateApiOrigin('https://api.drapeai.app/custom/path')).toThrow(/origin only/i);
  });

  it('computes RFC 7636 S256 PKCE code challenge accurately', async () => {
    const verifier = 'dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk';
    await expect(computePkceChallenge(verifier)).resolves.toBe(
      'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM',
    );
  });
});

describe('api transport security', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('sends credentials=include and anti-CSRF header without leaking cookie sentinel', async () => {
    const fetchMock = vi.fn().mockImplementation(
      async () =>
        new Response(JSON.stringify({ revoked: true }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
    );
    vi.stubGlobal('fetch', fetchMock);

    await drapeApi.logout(COOKIE_SESSION_SENTINEL);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/v1/auth/logout');
    expect(init.credentials).toBe('include');
    const headers = init.headers as Record<string, string>;
    expect(headers['X-Requested-With']).toBe('DrapeAI-Web');
    expect(headers.Authorization).toBeUndefined();

    await drapeApi.createSession('raw.jwt.token');
    const [, sessionInit] = fetchMock.mock.calls[1] as [string, RequestInit];
    const sessionHeaders = sessionInit.headers as Record<string, string>;
    expect(sessionHeaders.Authorization).toBe('Bearer raw.jwt.token');
  });
});

