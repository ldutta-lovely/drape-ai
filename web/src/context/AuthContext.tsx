import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { drapeApi, DrapeApiError, setUnauthorizedHandler } from '../lib/api';
import { completeSupabaseOAuthCallbackIfPresent } from '../lib/idp';
import { COOKIE_SESSION_SENTINEL, clearLegacyStoredTokens, saveStoredToken } from '../lib/storage';
import type {
  AuthProvidersResponse,
  ConsentRequest,
  HealthResponse,
  ProfileUpdateRequest,
  UserMeResponse,
} from '../types/api';

interface AuthContextValue {
  token: string | null;
  user: UserMeResponse | null;
  health: HealthResponse | null;
  authProviders: AuthProvidersResponse | null;
  isLoading: boolean;
  isBusy: boolean;
  error: string | null;
  hasEssentialConsent: boolean;
  mlTrainingOptIn: boolean;
  analyticsOptIn: boolean;
  clearError: () => void;
  refreshHealth: () => Promise<void>;
  refreshUser: () => Promise<void>;
  signInDev: (email: string, displayName: string) => Promise<void>;
  signInWithToken: (bearerToken: string) => Promise<void>;
  saveConsent: (payload: ConsentRequest) => Promise<void>;
  updateProfile: (payload: ProfileUpdateRequest) => Promise<void>;
  deleteAccount: () => Promise<void>;
  signOut: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserMeResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [authProviders, setAuthProviders] = useState<AuthProvidersResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isBusy, setIsBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const hasActiveSessionRef = useRef(false);
  hasActiveSessionRef.current = Boolean(token && user);

  const clearError = useCallback(() => setError(null), []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (!hasActiveSessionRef.current) return;
      clearLegacyStoredTokens();
      setToken(null);
      setUser(null);
      setError('Your session expired. Please sign in again.');
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  const refreshHealth = useCallback(async () => {
    const [healthRes, providersRes] = await Promise.allSettled([
      drapeApi.health(),
      drapeApi.authProviders(),
    ]);
    setHealth(healthRes.status === 'fulfilled' ? healthRes.value : null);
    setAuthProviders(providersRes.status === 'fulfilled' ? providersRes.value : null);
  }, []);

  const fetchUser = useCallback(async (activeToken: string) => {
    const me = await drapeApi.getMe(activeToken);
    setUser(me);
  }, []);

  const refreshUser = useCallback(async () => {
    if (!token) return;
    await fetchUser(token);
  }, [token, fetchUser]);

  const establishSession = useCallback(async (accessToken: string) => {
    clearLegacyStoredTokens();
    await drapeApi.createSession(accessToken);
    try {
      const cookieMe = await drapeApi.getMe(COOKIE_SESSION_SENTINEL);
      setUser(cookieMe);
      setToken(COOKIE_SESSION_SENTINEL);
      return;
    } catch {
      // Fallback for cross-origin dev overrides where third-party cookies may be blocked:
      // keep token strictly in React memory (never persisted to Web Storage).
    }
    const me = await drapeApi.getMe(accessToken);
    setUser(me);
    setToken(accessToken);
  }, []);

  useEffect(() => {
    let active = true;
    clearLegacyStoredTokens();
    (async () => {
      await refreshHealth();
      try {
        const oauthToken = await completeSupabaseOAuthCallbackIfPresent();
        if (oauthToken && active) {
          await establishSession(oauthToken);
          return;
        }
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : 'OAuth sign-in failed.');
        }
      }

      try {
        const me = await drapeApi.getMe(COOKIE_SESSION_SENTINEL);
        if (active) {
          setToken(COOKIE_SESSION_SENTINEL);
          setUser(me);
        }
      } catch {
        // No active HttpOnly cookie session
        if (active) {
          setToken(null);
          setUser(null);
        }
      } finally {
        if (active) setIsLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [refreshHealth, establishSession]);

  const signInDev = useCallback(
    async (email: string, displayName: string) => {
      setIsBusy(true);
      setError(null);
      try {
        const tok = await drapeApi.createDevToken({ email, display_name: displayName });
        await establishSession(tok.access_token);
      } catch (err) {
        const msg = err instanceof DrapeApiError ? err.message : 'Unable to sign in with dev token.';
        setError(msg);
        throw err;
      } finally {
        setIsBusy(false);
      }
    },
    [establishSession],
  );

  const signInWithToken = useCallback(
    async (bearerToken: string) => {
      const clean = bearerToken.replace(/^Bearer\s+/i, '').trim();
      if (!clean) {
        setError('Please enter a valid Bearer JWT.');
        return;
      }
      setIsBusy(true);
      setError(null);
      try {
        await establishSession(clean);
      } catch (err) {
        const msg = err instanceof DrapeApiError ? err.message : 'Token verification failed.';
        setError(msg);
        throw err;
      } finally {
        setIsBusy(false);
      }
    },
    [establishSession],
  );

  const saveConsent = useCallback(
    async (payload: ConsentRequest) => {
      if (!token) return;
      setIsBusy(true);
      setError(null);
      try {
        await drapeApi.saveConsent(token, payload);
        await fetchUser(token);
      } catch (err) {
        const msg = err instanceof DrapeApiError ? err.message : 'Failed to save consent.';
        setError(msg);
        throw err;
      } finally {
        setIsBusy(false);
      }
    },
    [token, fetchUser],
  );

  const updateProfile = useCallback(
    async (payload: ProfileUpdateRequest) => {
      if (!token) return;
      setIsBusy(true);
      setError(null);
      try {
        await drapeApi.updateProfile(token, payload);
        await fetchUser(token);
      } catch (err) {
        const msg = err instanceof DrapeApiError ? err.message : 'Failed to update profile.';
        setError(msg);
        throw err;
      } finally {
        setIsBusy(false);
      }
    },
    [token, fetchUser],
  );

  const clearSessionState = useCallback(() => {
    saveStoredToken(null);
    setToken(null);
    setUser(null);
    setError(null);
  }, []);

  const signOut = useCallback(() => {
    if (token) {
      void drapeApi.logout(token).catch(() => {
        // Best-effort server revocation; client token is cleared immediately either way
      });
    }
    clearSessionState();
  }, [token, clearSessionState]);

  const deleteAccount = useCallback(async () => {
    if (!token) return;
    setIsBusy(true);
    setError(null);
    try {
      await drapeApi.deleteAccount(token);
      clearSessionState();
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Failed to purge account.';
      setError(msg);
      throw err;
    } finally {
      setIsBusy(false);
    }
  }, [token, clearSessionState]);

  const hasEssentialConsent = Boolean(user?.latest_consent?.essential_processing);
  const mlTrainingOptIn = Boolean(user?.latest_consent?.ml_training_opt_in);
  const analyticsOptIn = Boolean(user?.latest_consent?.analytics_opt_in);

  return (
    <AuthContext.Provider
      value={{
        token,
        user,
        health,
        authProviders,
        isLoading,
        isBusy,
        error,
        hasEssentialConsent,
        mlTrainingOptIn,
        analyticsOptIn,
        clearError,
        refreshHealth,
        refreshUser,
        signInDev,
        signInWithToken,
        saveConsent,
        updateProfile,
        deleteAccount,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}

