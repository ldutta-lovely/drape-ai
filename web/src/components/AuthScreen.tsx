import React, { useState } from 'react';
import { Eye, EyeOff, KeyRound, Mail, ShieldCheck, Sparkles } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import {
  sendSupabaseMagicLink,
  signInWithFirebasePassword,
  signInWithSupabasePassword,
  startSupabaseOAuthPkce,
} from '../lib/idp';
import { loadStoredApiOrigin, saveStoredApiOrigin } from '../lib/storage';

type SignInMode = 'idp' | 'dev' | 'jwt';

export function AuthScreen() {
  const allowDevUi = import.meta.env.DEV && import.meta.env.VITE_ALLOW_DEV_AUTH !== 'false';
  const {
    signInDev,
    signInWithToken,
    signOut,
    health,
    authProviders,
    isBusy,
    error,
    clearError,
    refreshHealth,
  } = useAuth();

  const supabaseUrl =
    authProviders?.supabase_url ||
    (import.meta.env.VITE_SUPABASE_URL as string | undefined)?.trim() ||
    '';
  const supabaseAnonKey =
    authProviders?.supabase_anon_key ||
    (import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined)?.trim() ||
    '';
  const firebaseApiKey =
    authProviders?.firebase_api_key ||
    (import.meta.env.VITE_FIREBASE_API_KEY as string | undefined)?.trim() ||
    '';

  const hasSupabase = Boolean(
    supabaseUrl && supabaseAnonKey && (!authProviders || authProviders.auth_provider === 'supabase'),
  );
  const hasFirebase = Boolean(
    firebaseApiKey && (!authProviders || authProviders.auth_provider === 'firebase'),
  );
  const hasIdp = hasSupabase || hasFirebase;
  const hasDev = allowDevUi && (authProviders ? authProviders.dev_auth_enabled : true);

  const [selectedMode, setSelectedMode] = useState<SignInMode | null>(null);
  const mode: SignInMode =
    selectedMode === 'idp' && hasIdp
      ? 'idp'
      : selectedMode === 'dev' && hasDev
        ? 'dev'
        : selectedMode === 'jwt'
          ? 'jwt'
          : hasIdp
            ? 'idp'
            : hasDev
              ? 'dev'
              : 'jwt';
  const setMode = (next: SignInMode) => setSelectedMode(next);
  const [email, setEmail] = useState('asha@drapeai.app');
  const [displayName, setDisplayName] = useState('Asha');
  const [idpEmail, setIdpEmail] = useState('');
  const [idpPassword, setIdpPassword] = useState('');
  const [firebaseCreateAccount, setFirebaseCreateAccount] = useState(false);
  const [idpBusy, setIdpBusy] = useState(false);
  const [idpNotice, setIdpNotice] = useState<string | null>(null);
  const [idpError, setIdpError] = useState<string | null>(null);
  const [jwtToken, setJwtToken] = useState('');
  const [showJwt, setShowJwt] = useState(false);
  const [apiOrigin, setApiOrigin] = useState(() => loadStoredApiOrigin());
  const [originError, setOriginError] = useState<string | null>(null);
  const [showEndpointConfig, setShowEndpointConfig] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    clearError();
    setIdpError(null);
    setIdpNotice(null);
    try {
      if (mode === 'idp' && hasIdp) {
        setIdpBusy(true);
        const token = hasSupabase
          ? await signInWithSupabasePassword(supabaseUrl, supabaseAnonKey, idpEmail.trim(), idpPassword)
          : await signInWithFirebasePassword(
              firebaseApiKey,
              idpEmail.trim(),
              idpPassword,
              firebaseCreateAccount ? 'signUp' : 'signIn',
            );
        setIdpPassword('');
        await signInWithToken(token);
      } else if (mode === 'dev' && hasDev) {
        await signInDev(email.trim(), displayName.trim() || 'Guest');
      } else {
        await signInWithToken(jwtToken);
        setJwtToken('');
      }
    } catch (err) {
      if (mode === 'idp') {
        setIdpError(err instanceof Error ? err.message : 'Account sign-in failed.');
      }
      // Dev and Bearer JWT errors are displayed via AuthContext error state
    } finally {
      setIdpBusy(false);
    }
  };

  const handleMagicLink = async () => {
    if (!hasSupabase || !idpEmail.trim()) {
      setIdpError('Enter your email address first to receive a sign-in link.');
      return;
    }
    clearError();
    setIdpError(null);
    setIdpNotice(null);
    setIdpBusy(true);
    try {
      await sendSupabaseMagicLink(supabaseUrl, supabaseAnonKey, idpEmail.trim());
      setIdpNotice('Check your inbox for your one-time DrapeAI sign-in link.');
    } catch (err) {
      setIdpError(err instanceof Error ? err.message : 'Unable to send magic link.');
    } finally {
      setIdpBusy(false);
    }
  };

  const handleGoogleOAuth = async () => {
    if (!hasSupabase) return;
    clearError();
    setIdpError(null);
    setIdpBusy(true);
    try {
      await startSupabaseOAuthPkce(supabaseUrl, supabaseAnonKey, 'google');
    } catch (err) {
      setIdpBusy(false);
      setIdpError(err instanceof Error ? err.message : 'Unable to start OAuth sign-in.');
    }
  };

  const applyOrigin = async () => {
    setOriginError(null);
    try {
      const normalized = saveStoredApiOrigin(apiOrigin);
      setApiOrigin(normalized);
      signOut();
      await refreshHealth();
    } catch (err) {
      setOriginError(err instanceof Error ? err.message : 'Invalid backend origin URL.');
    }
  };

  return (
    <div className="bg-atelier-grid flex min-h-screen items-center justify-center px-4 py-10">
      <div className="grid w-full max-w-4xl overflow-hidden rounded-3xl border border-[#DFD4C2] bg-white shadow-xl md:grid-cols-5">
        {/* Left editorial panel */}
        <div className="flex flex-col justify-between bg-[#1E2D4C] p-8 text-[#FAF7F2] md:col-span-2">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-medium">
              <Sparkles className="h-3.5 w-3.5 text-[#E8A98E]" />
              <span>Textile Intelligence Atelier</span>
            </div>
            <h1 className="mt-5 text-4xl leading-tight font-bold tracking-tight">DrapeAI</h1>
            <p className="mt-3 text-sm leading-relaxed text-[#EDE6DA]/90">
              Garment identification, estimated fabric &amp; quality scoring, care rituals, and
              explainable outfit combinations—crafted for South Asian handlooms and global wardrobes.
            </p>
          </div>

          <div className="mt-8 space-y-3 border-t border-white/15 pt-5 text-xs text-[#EDE6DA]/85">
            <div className="flex items-start gap-2.5">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#8EC5B2]" />
              <span>EXIF &amp; GPS camera tags stripped automatically before private storage.</span>
            </div>
            <div className="flex items-center justify-between rounded-xl bg-white/8 px-3 py-2 font-mono text-[11px]">
              <span>Backend API</span>
              <span
                className={`inline-flex items-center gap-1.5 font-semibold ${
                  health?.status === 'ok' ? 'text-[#8EC5B2]' : 'text-amber-300'
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    health?.status === 'ok' ? 'bg-[#8EC5B2]' : 'bg-amber-300'
                  }`}
                />
                {health?.status === 'ok' ? 'API ONLINE' : 'OFFLINE'}
              </span>
            </div>
          </div>
        </div>

        {/* Right sign-in form */}
        <div className="p-8 md:col-span-3">
          <h2 className="text-3xl font-bold text-[#1E2D4C]">Enter your studio</h2>
          <p className="mt-1 text-sm text-[#5C6577]">
            Sign in with a local development account or paste a Supabase/Firebase Bearer JWT.
          </p>

          {(hasIdp || hasDev) && (
            <div className="mt-5 flex gap-1 rounded-xl border border-[#EDE6DA] bg-[#FAF7F2] p-1 text-xs font-semibold">
              {hasIdp && (
                <button
                  type="button"
                  onClick={() => {
                    clearError();
                    setIdpError(null);
                    setJwtToken('');
                    setMode('idp');
                  }}
                  className={`flex-1 rounded-lg py-2 transition ${
                    mode === 'idp'
                      ? 'bg-white text-[#1E2D4C] shadow-xs'
                      : 'text-[#5C6577] hover:text-[#1E2D4C]'
                  }`}
                >
                  Account Sign-In
                </button>
              )}
              {hasDev && (
                <button
                  type="button"
                  onClick={() => {
                    clearError();
                    setIdpError(null);
                    setJwtToken('');
                    setMode('dev');
                  }}
                  className={`flex-1 rounded-lg py-2 transition ${
                    mode === 'dev'
                      ? 'bg-white text-[#1E2D4C] shadow-xs'
                      : 'text-[#5C6577] hover:text-[#1E2D4C]'
                  }`}
                >
                  Dev Quick Sign-In
                </button>
              )}
              <button
                type="button"
                onClick={() => {
                  clearError();
                  setIdpError(null);
                  setMode('jwt');
                }}
                className={`flex-1 rounded-lg py-2 transition ${
                  mode === 'jwt'
                    ? 'bg-white text-[#1E2D4C] shadow-xs'
                    : 'text-[#5C6577] hover:text-[#1E2D4C]'
                }`}
              >
                Bearer JWT
              </button>
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            {mode === 'idp' && hasIdp ? (
              <>
                <div>
                  <label htmlFor="idp-email" className="block text-xs font-semibold text-[#1E2D4C]">
                    Email
                  </label>
                  <input
                    id="idp-email"
                    type="email"
                    required
                    maxLength={254}
                    autoComplete="email"
                    value={idpEmail}
                    onChange={(e) => setIdpEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="mt-1.5 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 px-3.5 py-2.5 text-sm text-[#1E2D4C] outline-none transition focus:border-[#1E2D4C] focus:bg-white"
                  />
                </div>
                <div>
                  <label htmlFor="idp-password" className="block text-xs font-semibold text-[#1E2D4C]">
                    Password
                  </label>
                  <input
                    id="idp-password"
                    type="password"
                    required
                    minLength={8}
                    autoComplete={firebaseCreateAccount ? 'new-password' : 'current-password'}
                    value={idpPassword}
                    onChange={(e) => setIdpPassword(e.target.value)}
                    placeholder="••••••••"
                    className="mt-1.5 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 px-3.5 py-2.5 text-sm text-[#1E2D4C] outline-none transition focus:border-[#1E2D4C] focus:bg-white"
                  />
                </div>
                {hasSupabase && (
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <button
                      type="button"
                      disabled={idpBusy || isBusy}
                      onClick={handleMagicLink}
                      className="inline-flex items-center gap-1.5 font-medium text-[#1E2D4C] underline-offset-4 hover:underline disabled:opacity-50"
                    >
                      <Mail className="h-3.5 w-3.5" />
                      Send magic sign-in link instead
                    </button>
                    <button
                      type="button"
                      disabled={idpBusy || isBusy}
                      onClick={handleGoogleOAuth}
                      className="rounded-lg border border-[#DFD4C2] bg-[#FAF7F2] px-3 py-1.5 font-semibold text-[#1E2D4C] hover:bg-white disabled:opacity-50"
                    >
                      Continue with Google
                    </button>
                  </div>
                )}
                {hasFirebase && (
                  <label className="flex items-center gap-2 text-xs text-[#5C6577]">
                    <input
                      type="checkbox"
                      checked={firebaseCreateAccount}
                      onChange={(e) => setFirebaseCreateAccount(e.target.checked)}
                    />
                    Create a new Firebase account instead
                  </label>
                )}
              </>
            ) : mode === 'dev' && hasDev ? (
              <>
                <div>
                  <label htmlFor="auth-email" className="block text-xs font-semibold text-[#1E2D4C]">
                    Email
                  </label>
                  <input
                    id="auth-email"
                    type="email"
                    required
                    maxLength={254}
                    autoComplete="username"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="asha@drapeai.app"
                    className="mt-1.5 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 px-3.5 py-2.5 text-sm text-[#1E2D4C] outline-none transition focus:border-[#1E2D4C] focus:bg-white"
                  />
                </div>
                <div>
                  <label htmlFor="auth-name" className="block text-xs font-semibold text-[#1E2D4C]">
                    Display Name
                  </label>
                  <input
                    id="auth-name"
                    type="text"
                    required
                    maxLength={120}
                    autoComplete="name"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="Asha"
                    className="mt-1.5 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 px-3.5 py-2.5 text-sm text-[#1E2D4C] outline-none transition focus:border-[#1E2D4C] focus:bg-white"
                  />
                </div>
              </>
            ) : (
              <div>
                <label htmlFor="auth-jwt" className="block text-xs font-semibold text-[#1E2D4C]">
                  Bearer Access Token (Supabase / Firebase / Dev JWT)
                </label>
                <div className="relative mt-1.5">
                  <input
                    id="auth-jwt"
                    type={showJwt ? 'text' : 'password'}
                    required
                    autoComplete="off"
                    autoCapitalize="none"
                    autoCorrect="off"
                    spellCheck={false}
                    value={jwtToken}
                    onChange={(e) => setJwtToken(e.target.value)}
                    placeholder="eyJhbGciOi..."
                    className="w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 py-2.5 pr-10 pl-3.5 font-mono text-xs text-[#1E2D4C] outline-none transition focus:border-[#1E2D4C] focus:bg-white"
                  />
                  <button
                    type="button"
                    onClick={() => setShowJwt((prev) => !prev)}
                    aria-label={showJwt ? 'Hide token' : 'Show token'}
                    className="absolute inset-y-0 right-0 flex items-center px-3 text-[#5C6577] hover:text-[#1E2D4C]"
                  >
                    {showJwt ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
                <p className="mt-1.5 text-[11px] text-[#5C6577]">
                  Exchanged for an HttpOnly session cookie and cleared from form state on submit.
                </p>
              </div>
            )}

            {(error || idpError) && (
              <div className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-800">
                {idpError || error}
              </div>
            )}

            {idpNotice && (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs font-medium text-emerald-800">
                {idpNotice}
              </div>
            )}

            <button
              type="submit"
              disabled={isBusy || idpBusy}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#1E2D4C] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[#2D4068] disabled:opacity-60"
            >
              <KeyRound className="h-4 w-4" />
              <span>{isBusy || idpBusy ? 'Signing in...' : 'Continue to DrapeAI'}</span>
            </button>
          </form>

          {/* Optional dev-only API endpoint override */}
          {import.meta.env.DEV && (
            <div className="mt-6 border-t border-[#EDE6DA] pt-4">
              <button
                type="button"
                onClick={() => setShowEndpointConfig((prev) => !prev)}
                className="text-xs font-medium text-[#5C6577] underline-offset-4 hover:text-[#1E2D4C] hover:underline"
              >
                {showEndpointConfig ? 'Hide backend URL settings' : 'Configure custom backend URL'}
              </button>

              {showEndpointConfig && (
                <div className="mt-3 space-y-2">
                  <div className="flex gap-2">
                    <input
                      type="url"
                      autoComplete="off"
                      spellCheck={false}
                      value={apiOrigin}
                      onChange={(e) => {
                        setOriginError(null);
                        setApiOrigin(e.target.value);
                      }}
                      placeholder="Default: Vite /v1 proxy (https://... or http://127.0.0.1:8000)"
                      className="flex-1 rounded-xl border border-[#DFD4C2] bg-[#FAF7F2] px-3 py-2 font-mono text-xs text-[#1E2D4C] outline-none focus:border-[#1E2D4C]"
                    />
                    <button
                      type="button"
                      onClick={applyOrigin}
                      className="rounded-xl border border-[#DFD4C2] bg-white px-3 py-2 text-xs font-semibold text-[#1E2D4C] hover:bg-[#FAF7F2]"
                    >
                      Apply
                    </button>
                  </div>
                  {originError && (
                    <p className="text-xs font-medium text-red-700">{originError}</p>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

