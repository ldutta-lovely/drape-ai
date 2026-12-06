import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Download,
  Loader2,
  Save,
  ShieldCheck,
  Trash2,
  User,
} from 'lucide-react';
import { useToast } from '../components/Toast';
import { useAuth } from '../context/AuthContext';
import { drapeApi, DrapeApiError } from '../lib/api';

export function PrivacySettingsPage() {
  const {
    token,
    user,
    mlTrainingOptIn,
    analyticsOptIn,
    updateProfile,
    saveConsent,
    deleteAccount,
    isBusy,
  } = useAuth();
  const { pushToast } = useToast();

  const [displayName, setDisplayName] = useState(user?.profile.display_name || '');
  const [region, setRegion] = useState(user?.profile.region || 'IN');
  const [climateZone, setClimateZone] = useState(user?.profile.climate_zone || '');

  const [mlOpt, setMlOpt] = useState(mlTrainingOptIn);
  const [analyticsOpt, setAnalyticsOpt] = useState(analyticsOptIn);

  const [exporting, setExporting] = useState(false);
  const [exportedJson, setExportedJson] = useState<string | null>(null);
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);
  const [deletePhrase, setDeletePhrase] = useState('');

  useEffect(() => {
    setDisplayName(user?.profile.display_name || '');
    setRegion(user?.profile.region || 'IN');
    setClimateZone(user?.profile.climate_zone || '');
    setMlOpt(mlTrainingOptIn);
    setAnalyticsOpt(analyticsOptIn);
  }, [user, mlTrainingOptIn, analyticsOptIn]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await updateProfile({
        display_name: displayName.trim() || null,
        region: region.trim() || 'IN',
        climate_zone: climateZone.trim() || null,
      });
      pushToast('Profile preferences updated.', 'success');
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Failed to update profile.';
      pushToast(msg, 'error');
    }
  };

  const handleSaveConsent = async () => {
    try {
      await saveConsent({
        policy_version: user?.latest_consent?.policy_version || '2026-11-v1',
        essential_processing: true,
        ml_training_opt_in: mlOpt,
        analytics_opt_in: analyticsOpt,
      });
      pushToast('Consent preferences updated.', 'success');
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Failed to update consent.';
      pushToast(msg, 'error');
    }
  };

  const handleExport = async () => {
    if (!token) return;
    setExporting(true);
    try {
      const payload = await drapeApi.exportMyData(token);
      const pretty = JSON.stringify(payload, null, 2);
      setExportedJson(pretty);

      const blob = new Blob([pretty], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `drapeai-export-${new Date().toISOString().slice(0, 10)}.json`;
      anchor.click();
      URL.revokeObjectURL(url);

      pushToast('Exported personal data JSON.', 'success');
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Data export failed.';
      pushToast(msg, 'error');
    } finally {
      setExporting(false);
    }
  };

  const handlePurge = async () => {
    try {
      await deleteAccount();
      pushToast('Account and all stored media permanently deleted.', 'success');
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Account deletion failed.';
      pushToast(msg, 'error');
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      {/* Profile card */}
      <form
        onSubmit={handleSaveProfile}
        className="rounded-3xl border border-[#DFD4C2] bg-white p-6 shadow-xs"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-widest text-[#B85D3B] uppercase">
              Studio Profile
            </p>
            <h1 className="mt-1 text-3xl font-bold text-[#1E2D4C]">Account &amp; Regional Context</h1>
            <p className="mt-1 text-xs text-[#5C6577]">
              {user?.email || user?.user_id} · Auth provider:{' '}
              <span className="font-mono font-semibold text-[#1E2D4C]">{user?.auth_provider}</span>
            </p>
          </div>
          <div className="rounded-2xl bg-[#FAF7F2] p-3 text-[#1E2D4C]">
            <User className="h-5 w-5" />
          </div>
        </div>

        <div className="mt-5 grid gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="prof-name" className="block text-xs font-semibold text-[#1E2D4C]">
              Display Name
            </label>
            <input
              id="prof-name"
              type="text"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#1E2D4C] outline-none focus:border-[#1E2D4C] focus:bg-white"
            />
          </div>

          <div>
            <label htmlFor="prof-region" className="block text-xs font-semibold text-[#1E2D4C]">
              Region Code
            </label>
            <input
              id="prof-region"
              type="text"
              maxLength={16}
              value={region}
              onChange={(e) => setRegion(e.target.value)}
              placeholder="IN"
              className="mt-1 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#1E2D4C] outline-none focus:border-[#1E2D4C] focus:bg-white"
            />
          </div>

          <div>
            <label htmlFor="prof-climate" className="block text-xs font-semibold text-[#1E2D4C]">
              Climate Zone
            </label>
            <input
              id="prof-climate"
              type="text"
              value={climateZone}
              onChange={(e) => setClimateZone(e.target.value)}
              placeholder="e.g., Tropical humid / Coastal"
              className="mt-1 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#1E2D4C] outline-none focus:border-[#1E2D4C] focus:bg-white"
            />
          </div>
        </div>

        {user?.profile.personalization_note && (
          <p className="mt-4 rounded-xl bg-[#FAF7F2] px-3.5 py-2.5 text-xs text-[#5C6577]">
            {user.profile.personalization_note}
          </p>
        )}

        <div className="mt-4 flex justify-end">
          <button
            type="submit"
            disabled={isBusy}
            className="inline-flex items-center gap-2 rounded-xl bg-[#1E2D4C] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#2D4068] disabled:opacity-50"
          >
            <Save className="h-3.5 w-3.5" />
            <span>Save Profile</span>
          </button>
        </div>
      </form>

      {/* Consent preferences */}
      <section className="rounded-3xl border border-[#DFD4C2] bg-white p-6 shadow-xs">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-widest text-[#3E6B5C] uppercase">
              DPDP Act &amp; GDPR Controls
            </p>
            <h2 className="mt-1 text-2xl font-bold text-[#1E2D4C]">Consent Preferences</h2>
          </div>
          <ShieldCheck className="h-5 w-5 text-[#3E6B5C]" />
        </div>

        <div className="mt-4 space-y-3">
          <label className="flex cursor-pointer items-start justify-between gap-4 rounded-2xl border border-[#EDE6DA] bg-[#FAF7F2]/60 p-4">
            <div>
              <p className="text-sm font-semibold text-[#1E2D4C]">
                Improve Textile Models (Opt-In)
              </p>
              <p className="mt-0.5 text-xs text-[#5C6577]">
                Allow anonymized, EXIF-stripped garment samples to improve South Asian &amp; global
                weave recognition.
              </p>
            </div>
            <input
              type="checkbox"
              checked={mlOpt}
              onChange={(e) => setMlOpt(e.target.checked)}
              className="mt-1 h-4 w-4 accent-[#1E2D4C]"
            />
          </label>

          <label className="flex cursor-pointer items-start justify-between gap-4 rounded-2xl border border-[#EDE6DA] bg-[#FAF7F2]/60 p-4">
            <div>
              <p className="text-sm font-semibold text-[#1E2D4C]">Product Telemetry (Opt-In)</p>
              <p className="mt-0.5 text-xs text-[#5C6577]">
                Anonymous scan latency &amp; error diagnostics.
              </p>
            </div>
            <input
              type="checkbox"
              checked={analyticsOpt}
              onChange={(e) => setAnalyticsOpt(e.target.checked)}
              className="mt-1 h-4 w-4 accent-[#1E2D4C]"
            />
          </label>
        </div>

        <div className="mt-4 flex items-center justify-between gap-3">
          <span className="font-mono text-[11px] text-[#5C6577]">
            Policy: {user?.latest_consent?.policy_version || '2026-11-v1'}
          </span>
          <button
            type="button"
            disabled={isBusy}
            onClick={handleSaveConsent}
            className="rounded-xl border border-[#1E2D4C] bg-white px-4 py-2 text-xs font-semibold text-[#1E2D4C] transition hover:bg-[#1E2D4C] hover:text-white disabled:opacity-50"
          >
            Update Consents
          </button>
        </div>
      </section>

      {/* Export & Purge */}
      <section className="rounded-3xl border border-[#DFD4C2] bg-white p-6 shadow-xs">
        <h2 className="text-2xl font-bold text-[#1E2D4C]">Data Portability &amp; Hard Purge</h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <div className="rounded-2xl border border-[#EDE6DA] bg-[#FAF7F2]/60 p-4">
            <h3 className="text-sm font-bold text-[#1E2D4C]">Export My Data (JSON)</h3>
            <p className="mt-1 text-xs leading-relaxed text-[#5C6577]">
              Download all profile, consent, scan, garment, outfit, and feedback records.
            </p>
            <button
              type="button"
              disabled={exporting}
              onClick={handleExport}
              className="mt-3 inline-flex items-center gap-2 rounded-xl bg-[#1E2D4C] px-4 py-2 text-xs font-semibold text-white hover:bg-[#2D4068] disabled:opacity-50"
            >
              {exporting ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Download className="h-3.5 w-3.5" />
              )}
              <span>Download JSON Export</span>
            </button>
          </div>

          <div className="rounded-2xl border border-red-200 bg-red-50/50 p-4">
            <h3 className="text-sm font-bold text-red-900">Delete Account &amp; Purge Photos</h3>
            <p className="mt-1 text-xs leading-relaxed text-red-800/90">
              Permanently erases all database rows and deletes every private image from storage.
            </p>
            <button
              type="button"
              onClick={() => setConfirmDeleteOpen(true)}
              className="mt-3 inline-flex items-center gap-2 rounded-xl bg-red-700 px-4 py-2 text-xs font-semibold text-white hover:bg-red-800"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span>Delete Everything</span>
            </button>
          </div>
        </div>

        {exportedJson && (
          <div className="mt-4">
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-xs font-semibold text-[#1E2D4C]">Export Preview</span>
              <button
                type="button"
                onClick={() => setExportedJson(null)}
                className="text-xs text-[#5C6577] hover:text-[#1E2D4C]"
              >
                Close preview
              </button>
            </div>
            <pre className="max-h-72 overflow-auto rounded-2xl border border-[#EDE6DA] bg-[#1E2D4C] p-4 font-mono text-[11px] text-[#FAF7F2]">
              {exportedJson}
            </pre>
          </div>
        )}
      </section>

      {/* Delete confirmation modal */}
      {confirmDeleteOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#1E2D4C]/50 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md rounded-2xl border border-red-200 bg-white p-6 shadow-2xl">
            <div className="flex items-start gap-3">
              <div className="rounded-xl bg-red-100 p-2 text-red-700">
                <AlertTriangle className="h-5 w-5" />
              </div>
              <div>
                <h3 className="font-editorial text-2xl font-bold text-[#1E2D4C]">
                  Confirm Hard Account Purge
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-[#5C6577]">
                  This permanently deletes your profile, consents, scans, wardrobe garments, outfits,
                  feedback, and all private images. Type <strong className="text-red-700">DELETE</strong>{' '}
                  to confirm.
                </p>
              </div>
            </div>

            <input
              type="text"
              value={deletePhrase}
              onChange={(e) => setDeletePhrase(e.target.value)}
              placeholder="Type DELETE"
              className="mt-4 w-full rounded-xl border border-red-200 px-3 py-2 text-sm text-[#1E2D4C] outline-none focus:border-red-600"
            />

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  setConfirmDeleteOpen(false);
                  setDeletePhrase('');
                }}
                className="rounded-xl border border-[#EDE6DA] px-4 py-2 text-xs font-semibold text-[#5C6577]"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deletePhrase !== 'DELETE' || isBusy}
                onClick={handlePurge}
                className="rounded-xl bg-red-700 px-4 py-2 text-xs font-semibold text-white hover:bg-red-800 disabled:opacity-40"
              >
                {isBusy ? 'Purging...' : 'Permanently Delete'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

