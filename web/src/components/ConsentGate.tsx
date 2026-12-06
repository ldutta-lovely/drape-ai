import { useState } from 'react';
import { Lock, ShieldCheck } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export function ConsentGate() {
  const { user, saveConsent, signOut, isBusy, error } = useAuth();
  const [essential, setEssential] = useState(true);
  const [mlOptIn, setMlOptIn] = useState(false);
  const [analyticsOptIn, setAnalyticsOptIn] = useState(false);

  const handleSave = async () => {
    await saveConsent({
      policy_version: '2026-11-v1',
      essential_processing: essential,
      ml_training_opt_in: mlOptIn,
      analytics_opt_in: analyticsOptIn,
    });
  };

  return (
    <div className="bg-atelier-grid flex min-h-screen items-center justify-center px-4 py-10">
      <div className="w-full max-w-2xl rounded-3xl border border-[#DFD4C2] bg-white p-8 shadow-xl">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-widest text-[#B85D3B] uppercase">
              DPDP Act &amp; GDPR Governance
            </p>
            <h1 className="mt-1 text-3xl font-bold text-[#1E2D4C]">
              Privacy &amp; Consent Preferences
            </h1>
            <p className="mt-1 text-sm text-[#5C6577]">
              Signed in as <span className="font-semibold text-[#1E2D4C]">{user?.email || user?.user_id}</span>
            </p>
          </div>
          <div className="rounded-2xl bg-[#E5EFEA] p-3 text-[#3E6B5C]">
            <ShieldCheck className="h-6 w-6" />
          </div>
        </div>

        <div className="mt-5 rounded-2xl border border-[#EDE6DA] bg-[#FAF7F2] p-4 text-xs leading-relaxed text-[#1E2D4C]">
          <ul className="space-y-1.5">
            <li>• Your garment photos are stored privately and served only via short-lived signed URLs.</li>
            <li>• EXIF camera &amp; GPS location metadata are stripped before storage.</li>
            <li>• Fabric and quality predictions are visual estimates with confidence scores, never lab tests.</li>
            <li>• You can export or permanently purge all your data anytime in Privacy &amp; Settings.</li>
          </ul>
        </div>

        <div className="mt-6 space-y-3">
          <label className="flex cursor-pointer items-start justify-between gap-4 rounded-2xl border border-[#EDE6DA] bg-white p-4 transition hover:border-[#1E2D4C]/40">
            <div>
              <div className="flex items-center gap-2 text-sm font-semibold text-[#1E2D4C]">
                <span>Essential Garment Analysis</span>
                <span className="rounded-full bg-[#1E2D4C] px-2 py-0.5 text-[10px] font-bold text-white uppercase">
                  Required
                </span>
              </div>
              <p className="mt-1 text-xs text-[#5C6577]">
                Process uploaded garment photos to identify attributes, estimated fabric &amp; quality,
                care guidance, and outfits.
              </p>
            </div>
            <input
              type="checkbox"
              checked={essential}
              onChange={(e) => setEssential(e.target.checked)}
              className="mt-1 h-4 w-4 accent-[#1E2D4C]"
            />
          </label>

          <label className="flex cursor-pointer items-start justify-between gap-4 rounded-2xl border border-[#EDE6DA] bg-white p-4 transition hover:border-[#1E2D4C]/40">
            <div>
              <span className="text-sm font-semibold text-[#1E2D4C]">
                Help Improve Textile Models (Optional Opt-In)
              </span>
              <p className="mt-1 text-xs text-[#5C6577]">
                Allow anonymized, EXIF-stripped garment samples to improve South Asian &amp; global weave
                accuracy. Off by default.
              </p>
            </div>
            <input
              type="checkbox"
              checked={mlOptIn}
              onChange={(e) => setMlOptIn(e.target.checked)}
              className="mt-1 h-4 w-4 accent-[#1E2D4C]"
            />
          </label>

          <label className="flex cursor-pointer items-start justify-between gap-4 rounded-2xl border border-[#EDE6DA] bg-white p-4 transition hover:border-[#1E2D4C]/40">
            <div>
              <span className="text-sm font-semibold text-[#1E2D4C]">
                Product Telemetry (Optional Opt-In)
              </span>
              <p className="mt-1 text-xs text-[#5C6577]">
                Share anonymous latency and crash diagnostics to keep FAST scan responses under 3s.
              </p>
            </div>
            <input
              type="checkbox"
              checked={analyticsOptIn}
              onChange={(e) => setAnalyticsOptIn(e.target.checked)}
              className="mt-1 h-4 w-4 accent-[#1E2D4C]"
            />
          </label>
        </div>

        {error && (
          <div className="mt-4 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-800">
            {error}
          </div>
        )}

        <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={signOut}
            className="text-xs font-semibold text-[#5C6577] hover:text-[#1E2D4C]"
          >
            Sign out
          </button>
          <button
            type="button"
            disabled={!essential || isBusy}
            onClick={handleSave}
            className="inline-flex items-center gap-2 rounded-xl bg-[#1E2D4C] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-[#2D4068] disabled:opacity-50"
          >
            <Lock className="h-4 w-4" />
            <span>{isBusy ? 'Saving...' : 'Save Preferences & Continue'}</span>
          </button>
        </div>
      </div>
    </div>
  );
}

