import { validateApiOrigin } from './storage';

const PKCE_STORAGE_KEY = 'drapeai.oauth.pkce';

interface StoredPkceState {
  verifier: string;
  state: string;
  supabaseUrl: string;
  anonKey: string;
}

function toBase64Url(bytes: Uint8Array): string {
  let binary = '';
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/g, '');
}

function randomUrlSafe(byteLength = 32): string {
  const bytes = new Uint8Array(byteLength);
  globalThis.crypto.getRandomValues(bytes);
  return toBase64Url(bytes);
}

export async function computePkceChallenge(verifier: string): Promise<string> {
  const encoded = new TextEncoder().encode(verifier);
  const digest = await globalThis.crypto.subtle.digest('SHA-256', encoded);
  return toBase64Url(new Uint8Array(digest));
}

export async function signInWithSupabasePassword(
  supabaseUrl: string,
  anonKey: string,
  email: string,
  password: string,
): Promise<string> {
  const base = validateApiOrigin(supabaseUrl);
  const res = await fetch(`${base}/auth/v1/token?grant_type=password`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      apikey: anonKey,
    },
    body: JSON.stringify({ email, password }),
  });
  const data = (await res.json()) as { access_token?: string; error_description?: string; msg?: string };
  if (!res.ok || !data.access_token) {
    throw new Error(data.error_description || data.msg || 'Supabase email sign-in failed.');
  }
  return data.access_token;
}

export async function sendSupabaseMagicLink(
  supabaseUrl: string,
  anonKey: string,
  email: string,
): Promise<void> {
  const base = validateApiOrigin(supabaseUrl);
  const redirectTo = window.location.origin;
  const res = await fetch(`${base}/auth/v1/otp`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      apikey: anonKey,
    },
    body: JSON.stringify({
      email,
      create_user: true,
      options: { emailRedirectTo: redirectTo },
    }),
  });
  if (!res.ok) {
    const data = (await res.json().catch(() => ({}))) as { error_description?: string; msg?: string };
    throw new Error(data.error_description || data.msg || 'Failed to send sign-in link.');
  }
}

export async function startSupabaseOAuthPkce(
  supabaseUrl: string,
  anonKey: string,
  provider: 'google' | 'github' = 'google',
): Promise<void> {
  const base = validateApiOrigin(supabaseUrl);
  const verifier = randomUrlSafe(48);
  const state = randomUrlSafe(24);
  const challenge = await computePkceChallenge(verifier);
  const stored: StoredPkceState = {
    verifier,
    state,
    supabaseUrl: base,
    anonKey,
  };
  window.sessionStorage.setItem(PKCE_STORAGE_KEY, JSON.stringify(stored));

  const redirectTo = `${window.location.origin}${window.location.pathname}?oauth_state=${encodeURIComponent(state)}`;
  const authUrl = new URL(`${base}/auth/v1/authorize`);
  authUrl.searchParams.set('provider', provider);
  authUrl.searchParams.set('redirect_to', redirectTo);
  authUrl.searchParams.set('code_challenge', challenge);
  authUrl.searchParams.set('code_challenge_method', 's256');
  window.location.assign(authUrl.toString());
}

export async function completeSupabaseOAuthCallbackIfPresent(): Promise<string | null> {
  const url = new URL(window.location.href);
  const code = url.searchParams.get('code');
  const oauthState = url.searchParams.get('oauth_state');
  if (!code) return null;

  // Strip OAuth callback parameters immediately so auth codes do not linger in URL bar or history
  url.searchParams.delete('code');
  url.searchParams.delete('oauth_state');
  window.history.replaceState({}, document.title, `${url.pathname}${url.search}${url.hash}`);

  const rawStored = window.sessionStorage.getItem(PKCE_STORAGE_KEY);
  window.sessionStorage.removeItem(PKCE_STORAGE_KEY);
  if (!rawStored) {
    throw new Error('OAuth PKCE session expired. Please try signing in again.');
  }

  const stored = JSON.parse(rawStored) as StoredPkceState;
  if (!oauthState || oauthState !== stored.state) {
    throw new Error('OAuth state mismatch. Sign-in aborted for security.');
  }

  const base = validateApiOrigin(stored.supabaseUrl);
  const res = await fetch(`${base}/auth/v1/token?grant_type=pkce`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      apikey: stored.anonKey,
    },
    body: JSON.stringify({
      auth_code: code,
      code_verifier: stored.verifier,
    }),
  });
  const data = (await res.json()) as { access_token?: string; error_description?: string; msg?: string };
  if (!res.ok || !data.access_token) {
    throw new Error(data.error_description || data.msg || 'OAuth code exchange failed.');
  }
  return data.access_token;
}

export async function signInWithFirebasePassword(
  apiKey: string,
  email: string,
  password: string,
  mode: 'signIn' | 'signUp' = 'signIn',
): Promise<string> {
  const endpoint = mode === 'signUp' ? 'accounts:signUp' : 'accounts:signInWithPassword';
  const res = await fetch(
    `https://identitytoolkit.googleapis.com/v1/${endpoint}?key=${encodeURIComponent(apiKey)}`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password, returnSecureToken: true }),
    },
  );
  const data = (await res.json()) as { idToken?: string; error?: { message?: string } };
  if (!res.ok || !data.idToken) {
    throw new Error(data.error?.message || 'Firebase authentication failed.');
  }
  return data.idToken;
}
