import React, { useState } from 'react';
import { KeyRound, ShieldCheck, Sparkles } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { loadStoredApiOrigin, saveStoredApiOrigin } from '../lib/storage';

export function AuthScreen() {
  const { signInDev, signInWithToken, health, isBusy, error, clearError, refreshHealth } = useAuth();
  const [mode, setMode] = useState<'dev' | 'jwt'>('dev');
  const [email, setEmail] = useState('asha@drapeai.app');
  const [displayName, setDisplayName] = useState('Asha');
  const [jwtToken, setJwtToken] = useState('');
  const [apiOrigin, setApiOrigin] = useState(() => loadStoredApiOrigin());
  const [showEndpointConfig, setShowEndpointConfig] = useState(false);

  const allowDevUi = import.meta.env.VITE_ALLOW_DEV_AUTH !== 'false';

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    clearError();
    if (mode === 'dev' && allowDevUi) {
      await signInDev(email.trim(), displayName.trim() || 'Guest');
    } else {
      await signInWithToken(jwtToken);
    }
  };

  const applyOrigin = async () => {
    saveStoredApiOrigin(apiOrigin);
    await refreshHealth();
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
                {health ? `${health.status.toUpperCase()} · ${health.llm_provider}` : 'OFFLINE'}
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

          {allowDevUi && (
            <div className="mt-5 grid grid-cols-2 rounded-xl border border-[#EDE6DA] bg-[#FAF7F2] p-1 text-xs font-semibold">
              <button
                type="button"
                onClick={() => {
                  clearError();
                  setMode('dev');
                }}
                className={`rounded-lg py-2 transition ${
                  mode === 'dev'
                    ? 'bg-white text-[#1E2D4C] shadow-xs'
                    : 'text-[#5C6577] hover:text-[#1E2D4C]'
                }`}
              >
                Dev Quick Sign-In
              </button>
              <button
                type="button"
                onClick={() => {
                  clearError();
                  setMode('jwt');
                }}
                className={`rounded-lg py-2 transition ${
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
            {mode === 'dev' && allowDevUi ? (
              <>
                <div>
                  <label htmlFor="auth-email" className="block text-xs font-semibold text-[#1E2D4C]">
                    Email
                  </label>
                  <input
                    id="auth-email"
                    type="email"
                    required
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
                <textarea
                  id="auth-jwt"
                  rows={4}
                  required
                  value={jwtToken}
                  onChange={(e) => setJwtToken(e.target.value)}
                  placeholder="eyJhbGciOi..."
                  className="mt-1.5 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 p-3 font-mono text-xs text-[#1E2D4C] outline-none transition focus:border-[#1E2D4C] focus:bg-white"
                />
              </div>
            )}

            {error && (
              <div className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-800">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={isBusy}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#1E2D4C] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[#2D4068] disabled:opacity-60"
            >
              <KeyRound className="h-4 w-4" />
              <span>{isBusy ? 'Signing in...' : 'Continue to DrapeAI'}</span>
            </button>
          </form>

          {/* Optional API endpoint override */}
          <div className="mt-6 border-t border-[#EDE6DA] pt-4">
            <button
              type="button"
              onClick={() => setShowEndpointConfig((prev) => !prev)}
              className="text-xs font-medium text-[#5C6577] underline-offset-4 hover:text-[#1E2D4C] hover:underline"
            >
              {showEndpointConfig ? 'Hide backend URL settings' : 'Configure custom backend URL'}
            </button>

            {showEndpointConfig && (
              <div className="mt-3 flex gap-2">
                <input
                  type="url"
                  value={apiOrigin}
                  onChange={(e) => setApiOrigin(e.target.value)}
                  placeholder="Default: Vite /v1 proxy (http://127.0.0.1:8000)"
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
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

