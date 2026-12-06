import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { drapeApi, DrapeApiError } from '../lib/api';
import { loadStoredToken, saveStoredToken } from '../lib/storage';
import type {
  ConsentRequest,
  HealthResponse,
  ProfileUpdateRequest,
  UserMeResponse,
} from '../types/api';

interface AuthContextValue {
  token: string | null;
  user: UserMeResponse | null;
  health: HealthResponse | null;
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
  const [token, setToken] = useState<string | null>(() => loadStoredToken());
  const [user, setUser] = useState<UserMeResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isBusy, setIsBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const clearError = useCallback(() => setError(null), []);

  const refreshHealth = useCallback(async () => {
    try {
      const res = await drapeApi.health();
      setHealth(res);
    } catch {
      setHealth(null);
    }
  }, []);

  const fetchUser = useCallback(async (activeToken: string) => {
    const me = await drapeApi.getMe(activeToken);
    setUser(me);
  }, []);

  const refreshUser = useCallback(async () => {
    if (!token) return;
    await fetchUser(token);
  }, [token, fetchUser]);

  useEffect(() => {
    let active = true;
    (async () => {
      await refreshHealth();
      if (!token) {
        if (active) setIsLoading(false);
        return;
      }
      try {
        await fetchUser(token);
      } catch {
        // Token expired or backend DB reset: drop stale token cleanly
        saveStoredToken(null);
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
  }, [token, fetchUser, refreshHealth]);

  const signInDev = useCallback(
    async (email: string, displayName: string) => {
      setIsBusy(true);
      setError(null);
      try {
        const tok = await drapeApi.createDevToken({ email, display_name: displayName });
        saveStoredToken(tok.access_token);
        setToken(tok.access_token);
        await fetchUser(tok.access_token);
      } catch (err) {
        const msg = err instanceof DrapeApiError ? err.message : 'Unable to sign in with dev token.';
        setError(msg);
        throw err;
      } finally {
        setIsBusy(false);
      }
    },
    [fetchUser],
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
        await fetchUser(clean);
        saveStoredToken(clean);
        setToken(clean);
      } catch (err) {
        const msg = err instanceof DrapeApiError ? err.message : 'Token verification failed.';
        setError(msg);
        throw err;
      } finally {
        setIsBusy(false);
      }
    },
    [fetchUser],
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

  const signOut = useCallback(() => {
    saveStoredToken(null);
    setToken(null);
    setUser(null);
    setError(null);
  }, []);

  const deleteAccount = useCallback(async () => {
    if (!token) return;
    setIsBusy(true);
    setError(null);
    try {
      await drapeApi.deleteAccount(token);
      signOut();
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Failed to purge account.';
      setError(msg);
      throw err;
    } finally {
      setIsBusy(false);
    }
  }, [token, signOut]);

  const hasEssentialConsent = Boolean(user?.latest_consent?.essential_processing);
  const mlTrainingOptIn = Boolean(user?.latest_consent?.ml_training_opt_in);
  const analyticsOptIn = Boolean(user?.latest_consent?.analytics_opt_in);

  return (
    <AuthContext.Provider
      value={{
        token,
        user,
        health,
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

