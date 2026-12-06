import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  History,
  Lightbulb,
  Loader2,
  Sparkles,
  UploadCloud,
} from 'lucide-react';
import { ImageDropSlot } from '../components/ImageDropSlot';
import { PhotoTipsModal } from '../components/PhotoTipsModal';
import { ScanResultsView } from '../components/ScanResultsView';
import { useToast } from '../components/Toast';
import { useAuth } from '../context/AuthContext';
import { drapeApi, DrapeApiError, resolveMediaUrl, subscribeToScanUpdates } from '../lib/api';
import { formatRelativeDate, labelize } from '../lib/format';
import type { FeedbackAction, ScanResponse } from '../types/api';

interface ScanStudioPageProps {
  savedGarmentIds: Set<string>;
  onMarkGarmentSaved: (garmentId: string) => void;
}

export function ScanStudioPage({
  savedGarmentIds,
  onMarkGarmentSaved,
}: ScanStudioPageProps) {
  const { token } = useAuth();
  const { pushToast } = useToast();

  const [primaryFile, setPrimaryFile] = useState<File | null>(null);
  const [macroFile, setMacroFile] = useState<File | null>(null);
  const [labelFile, setLabelFile] = useState<File | null>(null);
  const [occasion, setOccasion] = useState('smart_casual');
  const [season, setSeason] = useState('summer');
  const [weather, setWeather] = useState('');
  const [notes, setNotes] = useState('');
  const [saveToWardrobe, setSaveToWardrobe] = useState(false);

  const [tipsOpen, setTipsOpen] = useState(false);
  const [uploadQualityError, setUploadQualityError] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [isSavingWardrobe, setIsSavingWardrobe] = useState(false);
  const [activeScan, setActiveScan] = useState<ScanResponse | null>(null);
  const [recentScans, setRecentScans] = useState<ScanResponse[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  const unsubscribeRef = useRef<(() => void) | null>(null);

  const fetchHistory = useCallback(async () => {
    if (!token) return;
    setLoadingHistory(true);
    try {
      const list = await drapeApi.listScans(token, 12, 0);
      setRecentScans(list.items);
    } catch {
      // Non-fatal on initial load
    } finally {
      setLoadingHistory(false);
    }
  }, [token]);

  useEffect(() => {
    fetchHistory();
    return () => {
      unsubscribeRef.current?.();
    };
  }, [fetchHistory]);

  const attachLiveListener = useCallback(
    (scan: ScanResponse) => {
      unsubscribeRef.current?.();
      if (!token) return;
      if (scan.status === 'completed' || scan.status === 'failed') return;

      unsubscribeRef.current = subscribeToScanUpdates(scan.scan_id, token, {
        onUpdate: (updated) => {
          setActiveScan(updated);
          setRecentScans((prev) => {
            const exists = prev.some((item) => item.scan_id === updated.scan_id);
            if (!exists) return [updated, ...prev];
            return prev.map((item) => (item.scan_id === updated.scan_id ? updated : item));
          });
          if (updated.status === 'completed') {
            if (saveToWardrobe && updated.garment_id) {
              onMarkGarmentSaved(updated.garment_id);
            }
            pushToast('DEEP fabric, quality & outfit matching completed.', 'success');
          }
        },
        onError: (err) => {
          pushToast(err.message, 'error');
        },
      });
    },
    [token, pushToast, saveToWardrobe, onMarkGarmentSaved],
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !primaryFile) return;

    setIsUploading(true);
    setUploadQualityError(null);
    unsubscribeRef.current?.();
    try {
      const idempotencyKey =
        typeof crypto !== 'undefined' && crypto.randomUUID
          ? crypto.randomUUID()
          : `scan-${Date.now()}`;

      const res = await drapeApi.createScan(token, {
        primaryImage: primaryFile,
        macroImage: macroFile,
        labelImage: labelFile,
        occasion,
        season,
        weather: weather.trim() || undefined,
        notes: notes.trim() || undefined,
        saveToWardrobe,
        idempotencyKey,
      });

      setActiveScan(res);
      setRecentScans((prev) => [res, ...prev.filter((s) => s.scan_id !== res.scan_id)]);
      if (saveToWardrobe && res.garment_id) {
        onMarkGarmentSaved(res.garment_id);
      }
      pushToast('FAST identification ready. Running DEEP pass...', 'info');
      attachLiveListener(res);
    } catch (err) {
      if (err instanceof DrapeApiError && err.code === 'IMAGE_QUALITY_REJECTED') {
        setUploadQualityError(err.message);
      }
      const msg = err instanceof DrapeApiError ? err.message : 'Scan upload failed.';
      pushToast(msg, 'error');
    } finally {
      setIsUploading(false);
    }
  };

  const handleSelectHistory = async (scan: ScanResponse) => {
    setActiveScan(scan);
    if (token && scan.status !== 'completed' && scan.status !== 'failed') {
      try {
        const fresh = await drapeApi.getScan(token, scan.scan_id);
        setActiveScan(fresh);
        attachLiveListener(fresh);
      } catch {
        attachLiveListener(scan);
      }
    }
  };

  const handleSaveToWardrobe = async (garmentId: string) => {
    if (!token) return;
    setIsSavingWardrobe(true);
    try {
      await drapeApi.saveGarmentToWardrobe(token, { garment_id: garmentId });
      onMarkGarmentSaved(garmentId);
      pushToast('Added garment to your digital wardrobe.', 'success');
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Could not save garment.';
      pushToast(msg, 'error');
    } finally {
      setIsSavingWardrobe(false);
    }
  };

  const handleDeleteScan = async (scanId: string) => {
    if (!token) return;
    try {
      await drapeApi.deleteScan(token, scanId);
      setRecentScans((prev) => prev.filter((s) => s.scan_id !== scanId));
      if (activeScan?.scan_id === scanId) {
        unsubscribeRef.current?.();
        setActiveScan(null);
      }
      pushToast('Scan and private stored images deleted.', 'success');
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Failed to delete scan.';
      pushToast(msg, 'error');
    }
  };

  const handleOutfitFeedback = async (outfitId: string, action: FeedbackAction) => {
    if (!token) return;
    try {
      await drapeApi.submitOutfitFeedback(token, outfitId, action);
      pushToast(`Saved "${action}" feedback — future suggestions will adapt.`, 'success');
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Could not record feedback.';
      pushToast(msg, 'error');
    }
  };

  const activeGarmentSaved = Boolean(
    activeScan?.garment_id && savedGarmentIds.has(activeScan.garment_id),
  );

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      {/* Left column: Upload & History */}
      <div className="space-y-6 lg:col-span-5">
        <form
          onSubmit={handleSubmit}
          className="rounded-3xl border border-[#DFD4C2] bg-white p-6 shadow-xs"
        >
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold tracking-widest text-[#B85D3B] uppercase">
                Two-Stage VLM + ML Pipeline
              </p>
              <h1 className="mt-1 text-3xl font-bold text-[#1E2D4C]">Scan a Garment</h1>
            </div>
            <button
              type="button"
              onClick={() => setTipsOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#EDE6DA] bg-[#FAF7F2] px-3 py-2 text-xs font-semibold text-[#1E2D4C] transition hover:border-[#B85D3B]/40"
            >
              <Lightbulb className="h-3.5 w-3.5 text-[#B85D3B]" />
              <span>Photo Tips</span>
            </button>
          </div>

          <div className="mt-5 space-y-3">
            <ImageDropSlot
              title="1. Garment Photo"
              subtitle="Drag & drop or click to upload JPEG, PNG, or WEBP (max 10 MB). EXIF/GPS is stripped."
              required
              file={primaryFile}
              onFileChange={(next) => {
                setPrimaryFile(next);
                setUploadQualityError(null);
              }}
              onValidationError={(m) => pushToast(m, 'error')}
            />

            <div className="grid gap-3 sm:grid-cols-2">
              <ImageDropSlot
                compact
                title="2. Macro Weave"
                subtitle="10–15 cm close-up for stitching & density"
                file={macroFile}
                onFileChange={setMacroFile}
                onValidationError={(m) => pushToast(m, 'error')}
              />
              <ImageDropSlot
                compact
                title="3. Care Label"
                subtitle="Printed fiber % for OCR fusion"
                file={labelFile}
                onFileChange={setLabelFile}
                onValidationError={(m) => pushToast(m, 'error')}
              />
            </div>
          </div>

          {/* Context options */}
          <div className="mt-5 grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="scan-occasion" className="block text-xs font-semibold text-[#1E2D4C]">
                Occasion
              </label>
              <select
                id="scan-occasion"
                value={occasion}
                onChange={(e) => setOccasion(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/70 px-3 py-2 text-sm text-[#1E2D4C] outline-none focus:border-[#1E2D4C] focus:bg-white"
              >
                <option value="casual">Casual</option>
                <option value="smart_casual">Smart Casual</option>
                <option value="office">Office / Business</option>
                <option value="festive">Festive</option>
                <option value="wedding">Wedding</option>
              </select>
            </div>

            <div>
              <label htmlFor="scan-season" className="block text-xs font-semibold text-[#1E2D4C]">
                Season
              </label>
              <select
                id="scan-season"
                value={season}
                onChange={(e) => setSeason(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/70 px-3 py-2 text-sm text-[#1E2D4C] outline-none focus:border-[#1E2D4C] focus:bg-white"
              >
                <option value="summer">Summer</option>
                <option value="monsoon">Monsoon</option>
                <option value="winter">Winter</option>
                <option value="all_season">All Season</option>
              </select>
            </div>

            <div>
              <label htmlFor="scan-weather" className="block text-xs font-semibold text-[#1E2D4C]">
                Weather (optional)
              </label>
              <input
                id="scan-weather"
                type="text"
                value={weather}
                onChange={(e) => setWeather(e.target.value)}
                placeholder="e.g., humid 32C"
                className="mt-1 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/70 px-3 py-2 text-sm text-[#1E2D4C] outline-none focus:border-[#1E2D4C] focus:bg-white"
              />
            </div>

            <div>
              <label htmlFor="scan-notes" className="block text-xs font-semibold text-[#1E2D4C]">
                Notes (optional)
              </label>
              <input
                id="scan-notes"
                type="text"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="e.g., handloom Chanderi kurta"
                className="mt-1 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/70 px-3 py-2 text-sm text-[#1E2D4C] outline-none focus:border-[#1E2D4C] focus:bg-white"
              />
            </div>
          </div>

          <label className="mt-4 flex cursor-pointer items-center gap-2.5 text-xs font-medium text-[#1E2D4C]">
            <input
              type="checkbox"
              checked={saveToWardrobe}
              onChange={(e) => setSaveToWardrobe(e.target.checked)}
              className="h-4 w-4 accent-[#1E2D4C]"
            />
            <span>Automatically save identified garment to My Wardrobe</span>
          </label>

          {uploadQualityError && (
            <div
              role="alert"
              className="mt-4 flex items-start gap-2.5 rounded-2xl border border-[#C97B4A] bg-[#FDF1E8] p-3.5 text-xs text-[#6E3617]"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#B85D3B]" />
              <div className="flex-1">
                <p className="font-semibold">Photo rejected by pre-scan quality gate</p>
                <p className="mt-0.5">{uploadQualityError}</p>
                <button
                  type="button"
                  onClick={() => setTipsOpen(true)}
                  className="mt-2 inline-flex items-center gap-1 font-semibold text-[#B85D3B] underline"
                >
                  <Lightbulb className="h-3.5 w-3.5" />
                  <span>See Photo Tips</span>
                </button>
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={!primaryFile || isUploading}
            className="mt-5 flex w-full items-center justify-center gap-2 rounded-xl bg-[#1E2D4C] px-4 py-3 text-sm font-semibold text-white shadow-xs transition hover:bg-[#2D4068] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isUploading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                <span>Running FAST pass...</span>
              </>
            ) : (
              <>
                <UploadCloud className="h-4 w-4" />
                <span>Analyze Garment</span>
              </>
            )}
          </button>
        </form>

        {/* Recent Scans */}
        <section className="rounded-3xl border border-[#DFD4C2] bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <History className="h-4 w-4 text-[#B85D3B]" />
              <h2 className="text-lg font-bold text-[#1E2D4C]">Recent Scans</h2>
            </div>
            <button
              type="button"
              onClick={fetchHistory}
              className="text-xs font-semibold text-[#5C6577] hover:text-[#1E2D4C]"
            >
              {loadingHistory ? 'Refreshing...' : 'Refresh'}
            </button>
          </div>

          {recentScans.length === 0 ? (
            <p className="mt-3 text-xs text-[#5C6577]">
              No scans yet. Upload a garment photo above to see FAST + DEEP textile analysis.
            </p>
          ) : (
            <div className="mt-3 space-y-2">
              {recentScans.map((item) => {
                const thumb = resolveMediaUrl(item.image_urls.primary);
                const selected = activeScan?.scan_id === item.scan_id;
                const title =
                  item.deep_result?.garment_type ||
                  item.fast_result?.garment_type ||
                  'Garment Scan';
                return (
                  <button
                    key={item.scan_id}
                    type="button"
                    onClick={() => handleSelectHistory(item)}
                    className={`flex w-full items-center gap-3 rounded-2xl border p-2.5 text-left transition ${
                      selected
                        ? 'border-[#1E2D4C] bg-[#FAF7F2]'
                        : 'border-[#EDE6DA] bg-white hover:border-[#B85D3B]/40'
                    }`}
                  >
                    {thumb ? (
                      <img
                        src={thumb}
                        alt={title}
                        className="h-12 w-12 shrink-0 rounded-xl bg-[#FAF7F2] object-cover"
                      />
                    ) : (
                      <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-[#FAF7F2] text-[#5C6577]">
                        <Sparkles className="h-4 w-4" />
                      </div>
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-[#1E2D4C]">
                        {labelize(title)}
                      </p>
                      <p className="text-[11px] text-[#5C6577]">
                        {formatRelativeDate(item.created_at)} ·{' '}
                        <span className="font-semibold text-[#3E6B5C]">
                          {labelize(item.status)}
                        </span>
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </section>
      </div>

      {/* Right column: Active Scan Intelligence */}
      <div className="lg:col-span-7">
        {activeScan ? (
          <ScanResultsView
            scan={activeScan}
            isSavedToWardrobe={activeGarmentSaved}
            isSavingWardrobe={isSavingWardrobe}
            onSaveToWardrobe={handleSaveToWardrobe}
            onDeleteScan={handleDeleteScan}
            onOutfitFeedback={handleOutfitFeedback}
            onOpenPhotoTips={() => setTipsOpen(true)}
            onRetakePhoto={() => {
              setPrimaryFile(null);
              setUploadQualityError(null);
              window.scrollTo({ top: 0, behavior: 'smooth' });
            }}
          />
        ) : (
          <div className="bg-atelier-grid flex h-full min-h-[420px] flex-col items-center justify-center rounded-3xl border border-dashed border-[#DFD4C2] bg-white/70 p-10 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#F6E6DF] text-[#B85D3B]">
              <Sparkles className="h-7 w-7" />
            </div>
            <h2 className="mt-4 text-3xl font-bold text-[#1E2D4C]">
              Instant Visual &amp; Textile Intelligence
            </h2>
            <p className="mt-2 max-w-md text-sm leading-relaxed text-[#5C6577]">
              Upload a garment photo on the left—or select a recent scan—to view calibrated FAST
              identification, estimated fabric blends, 8-metric quality scoring, care rituals, and
              5-axis outfit explanations.
            </p>
          </div>
        )}
      </div>

      <PhotoTipsModal open={tipsOpen} onClose={() => setTipsOpen(false)} />
    </div>
  );
}

