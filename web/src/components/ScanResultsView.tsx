import { useRef, useState } from 'react';
import {
  AlertTriangle,
  Camera,
  Check,
  Clock,
  Droplets,
  Flame,
  Layers,
  Lightbulb,
  Loader2,
  ScanSearch,
  ShieldCheck,
  Shirt,
  SlidersHorizontal,
  Sparkles,
  Tag,
  Trash2,
  Wind,
} from 'lucide-react';
import { resolveMediaUrl } from '../lib/api';
import {
  formatConfidencePct,
  formatInputQualityIssue,
  labelize,
  parseInputQuality,
  QUALITY_METRIC_LABELS,
} from '../lib/format';
import {
  useEaseOutReveal,
  useElementScrollProgress,
  useInView,
  usePrefersReducedMotion,
  useWindowScrollCollapse,
} from '../lib/useScrollMotion';
import type { FeedbackAction, ScanResponse } from '../types/api';
import { ConfidenceBadge } from './ConfidenceBadge';
import { OutfitCard } from './OutfitCard';
import { QualityRing } from './QualityRing';
import { RadarChart, type RadarAxis } from './RadarChart';
import { ScrollRevealSection } from './ScrollRevealSection';

interface ScanResultsViewProps {
  scan: ScanResponse;
  isSavedToWardrobe: boolean;
  isSavingWardrobe: boolean;
  onSaveToWardrobe: (garmentId: string) => Promise<void>;
  onDeleteScan: (scanId: string) => Promise<void>;
  onOutfitFeedback: (outfitId: string, action: FeedbackAction) => Promise<void>;
  onOpenPhotoTips?: () => void;
  onRetakePhoto?: () => void;
}

export function ScanResultsView({
  scan,
  isSavedToWardrobe,
  isSavingWardrobe,
  onSaveToWardrobe,
  onDeleteScan,
  onOutfitFeedback,
  onOpenPhotoTips,
  onRetakePhoto,
}: ScanResultsViewProps) {
  const [maskMode, setMaskMode] = useState<'split' | 'original' | 'mask'>('split');
  const [maskSplit, setMaskSplit] = useState(50);

  const macroTrackRef = useRef<HTMLElement | null>(null);
  const qualitySectionRef = useRef<HTMLElement | null>(null);
  const reducedMotion = usePrefersReducedMotion();
  const collapseProgress = useWindowScrollCollapse(210);
  const macroProgress = useElementScrollProgress(macroTrackRef);
  const qualityInView = useInView(qualitySectionRef, 0.2);
  const qualityReveal = useEaseOutReveal(qualityInView, 600);

  const fast = scan.fast_result;
  const deep = scan.deep_result;
  const inputQuality = parseInputQuality(scan.context);
  const showQualityWarning = Boolean(inputQuality && inputQuality.status !== 'pass');
  const isProcessingDeep = scan.status === 'pending' || scan.status === 'fast_complete' || scan.status === 'deep_running';

  const primaryUrl = resolveMediaUrl(scan.image_urls.primary);
  const macroUrl = resolveMediaUrl(scan.image_urls.macro);
  const labelUrl = resolveMediaUrl(scan.image_urls.label);
  const maskUrl = resolveMediaUrl(scan.image_urls.segmentation_mask);

  const mediaSlots = [
    { label: 'Primary Garment', url: primaryUrl },
    { label: 'Macro Weave', url: macroUrl },
    { label: 'Care Label', url: labelUrl },
    { label: 'Segmentation Mask', url: maskUrl },
  ].filter((item): item is { label: string; url: string } => Boolean(item.url));

  const displayColors = deep?.colors?.length ? deep.colors : fast?.colors || [];
  const effectiveSplit = maskMode === 'original' ? 0 : maskMode === 'mask' ? 100 : maskSplit;
  const macroZoomScale = reducedMotion ? 1 : 1 + macroProgress * 1.6;
  const zoomTargetUrl = macroUrl || primaryUrl;
  const thumbPx = Math.round(52 - collapseProgress * 16);
  const scorePillVisible = collapseProgress >= 0.6;

  const radarAxes: RadarAxis[] = deep
    ? QUALITY_METRIC_LABELS.map(({ key, title }) => {
        const m = deep.quality[key];
        return {
          key,
          label: title,
          shortLabel: title.split(' ')[0],
          value: m.score,
          maxValue: 5,
          confidence: m.confidence,
          detail: `${labelize(m.label)} — ${m.notes}`,
        };
      })
    : [];

  return (
    <div className="space-y-5">
      {/* Sticky collapsing garment summary bar */}
      {(fast || deep) && (
        <div
          aria-label="Collapsing garment header"
          className="sticky top-[62px] z-20 flex items-center justify-between gap-3 rounded-2xl border border-[#C9C6DD] bg-[#FAF7F2]/95 px-4 py-2.5 backdrop-blur-sm transition-all"
        >
          <div className="flex min-w-0 items-center gap-3">
            {primaryUrl && (
              <div
                style={{ width: thumbPx, height: thumbPx }}
                className="shrink-0 overflow-hidden rounded-xl border border-[#C9C6DD] bg-[#EAE3D5] transition-[width,height] duration-150"
              >
                <img src={primaryUrl} alt="" className="h-full w-full object-cover" />
              </div>
            )}
            <div className="min-w-0">
              <p className="font-editorial truncate text-lg leading-tight font-bold text-[#1B1F3B]">
                {labelize(deep?.garment_type || fast?.garment_type || 'Garment')}
              </p>
              <p
                style={{ opacity: deep ? Math.max(0.45, collapseProgress) : 0.7 }}
                className="truncate text-xs font-medium text-[#3D4D9A] transition-opacity duration-200"
              >
                {deep ? `${labelize(deep.fabric.primary_fabric)} (est.)` : fast ? `${labelize(fast.rough_fabric)} · Reading the weave…` : ''}
              </p>
            </div>
          </div>

          {deep && (
            <span
              style={{
                opacity: scorePillVisible ? 1 : 0,
                transform: scorePillVisible ? 'translateY(0px)' : 'translateY(4px)',
              }}
              className="tabular-nums shrink-0 rounded-full border border-[#C9C6DD] bg-[#E9A93B] px-3 py-1 font-mono text-xs font-bold text-[#1B1F3B] transition-all duration-200"
            >
              {deep.quality.overall_score.toFixed(1)} / 5.0
            </span>
          )}
        </div>
      )}

      {/* Header action bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#DFD4C2] bg-white px-5 py-4 shadow-xs">
        <div className="flex flex-wrap items-center gap-2.5">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold uppercase ${
              scan.status === 'completed'
                ? 'bg-[#E5EFEA] text-[#264D40]'
                : scan.status === 'failed'
                  ? 'bg-red-100 text-red-800'
                  : 'bg-[#F6E6DF] text-[#B85D3B]'
            }`}
          >
            {isProcessingDeep && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            <span>{labelize(scan.status)}</span>
          </span>

          {scan.exif_stripped && (
            <span className="inline-flex items-center gap-1 rounded-full border border-[#EDE6DA] bg-[#FAF7F2] px-2.5 py-1 text-xs font-medium text-[#3E6B5C]">
              <ShieldCheck className="h-3.5 w-3.5" />
              EXIF &amp; GPS Stripped
            </span>
          )}

          {typeof scan.timings_ms?.total_fast_response === 'number' && (
            <span className="inline-flex items-center gap-1 rounded-full border border-[#EDE6DA] bg-[#FAF7F2] px-2.5 py-1 font-mono text-[11px] text-[#5C6577]">
              <Clock className="h-3 w-3" />
              FAST {Math.round(scan.timings_ms.total_fast_response)} ms
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          {scan.garment_id && (
            <button
              type="button"
              disabled={isSavedToWardrobe || isSavingWardrobe}
              onClick={() => onSaveToWardrobe(scan.garment_id!)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold transition ${
                isSavedToWardrobe
                  ? 'border border-[#3E6B5C]/30 bg-[#E5EFEA] text-[#264D40]'
                  : 'bg-[#1E2D4C] text-white hover:bg-[#2D4068] disabled:opacity-50'
              }`}
            >
              {isSavedToWardrobe ? (
                <>
                  <Check className="h-3.5 w-3.5" />
                  <span>Saved to Wardrobe</span>
                </>
              ) : (
                <>
                  <Shirt className="h-3.5 w-3.5" />
                  <span>{isSavingWardrobe ? 'Saving...' : 'Save to Wardrobe'}</span>
                </>
              )}
            </button>
          )}

          <button
            type="button"
            onClick={() => onDeleteScan(scan.scan_id)}
            title="Delete this scan and its stored images"
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#EDE6DA] bg-white px-3 py-2 text-xs font-semibold text-[#5C6577] transition hover:border-red-300 hover:bg-red-50 hover:text-red-700"
          >
            <Trash2 className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Delete</span>
          </button>
        </div>
      </div>

      {/* Private signed media preview strip + Interactive Segmentation Wipe */}
      {primaryUrl && maskUrl && (
        <section className="swatch-card p-5" aria-label="Foreground isolation swatch check">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-[11px] font-semibold tracking-[0.08em] text-[#3D4D9A] uppercase">
                Foreground Isolation Check
              </p>
              <h3 className="font-editorial mt-0.5 text-xl font-semibold text-[#1B1F3B]">
                Compare original frame &amp; segmented mask
              </h3>
            </div>
            <div className="flex flex-wrap items-center gap-1.5 rounded-xl border border-[#C9C6DD] bg-[#F4EFE6] p-1">
              {(
                [
                  { id: 'split', label: 'Split wipe' },
                  { id: 'original', label: 'Original' },
                  { id: 'mask', label: 'Mask' },
                ] as const
              ).map((modeOption) => (
                <button
                  key={modeOption.id}
                  type="button"
                  onClick={() => setMaskMode(modeOption.id)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                    maskMode === modeOption.id
                      ? 'bg-[#E9A93B] text-[#1B1F3B]'
                      : 'text-[#5C6577] hover:text-[#1B1F3B]'
                  }`}
                >
                  {modeOption.label}
                </button>
              ))}
            </div>
          </div>

          <div className="mt-4 grid gap-4 md:grid-cols-12 md:items-center">
            <div className="relative h-64 overflow-hidden rounded-2xl border border-[#C9C6DD] bg-[#F4EFE6] md:col-span-7">
              <img
                src={primaryUrl}
                alt="Original garment frame"
                className="h-full w-full object-contain"
              />
              <img
                src={maskUrl}
                alt="Segmented foreground mask"
                style={{ clipPath: `inset(0 ${100 - effectiveSplit}% 0 0)` }}
                className="pointer-events-none absolute inset-0 h-full w-full bg-[#1B1F3B]/80 object-contain opacity-90"
              />
              {maskMode === 'split' && (
                <div
                  aria-hidden="true"
                  style={{ left: `${effectiveSplit}%` }}
                  className="pointer-events-none absolute inset-y-0 w-0.5 bg-[#E9A93B]"
                />
              )}
            </div>

            <div className="space-y-3 md:col-span-5">
              {maskMode === 'split' && (
                <label className="block rounded-xl border border-[#C9C6DD] bg-[#F4EFE6] p-3 text-xs">
                  <span className="flex items-center justify-between font-semibold text-[#1B1F3B]">
                    <span className="inline-flex items-center gap-1.5">
                      <SlidersHorizontal className="h-3.5 w-3.5 text-[#3D4D9A]" />
                      Mask wipe position
                    </span>
                    <span className="tabular-nums font-mono">{effectiveSplit}%</span>
                  </span>
                  <input
                    type="range"
                    min={0}
                    max={100}
                    value={maskSplit}
                    aria-label="Segmentation mask wipe percentage"
                    onChange={(e) => setMaskSplit(Number(e.target.value))}
                    className="mt-2 w-full accent-[#1B1F3B]"
                  />
                </label>
              )}
              <p className="text-xs leading-relaxed text-[#5C6577]">
                Color swatches and weave embeddings are extracted inside the foreground mask to avoid background wall or floor bias.
              </p>
            </div>
          </div>
        </section>
      )}

      {mediaSlots.length > 0 && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {mediaSlots.map((slot) => (
            <figure
              key={slot.label}
              className="swatch-card overflow-hidden p-2.5"
            >
              <img
                src={slot.url}
                alt={slot.label}
                className="h-32 w-full rounded-xl bg-[#F4EFE6] object-cover"
              />
              <figcaption className="mt-1.5 px-1 text-[11px] font-semibold text-[#5C6577]">
                {slot.label}
              </figcaption>
            </figure>
          ))}
        </div>
      )}

      {/* Input Quality & OOD Retake Banner */}
      {showQualityWarning && inputQuality && (
        <div
          role="status"
          className={`rounded-2xl border p-4 text-sm ${
            inputQuality.status === 'reject'
              ? 'border-[#C97B4A] bg-[#FDF1E8] text-[#6E3617]'
              : 'border-[#E6C78B] bg-[#FFF9EB] text-[#6E4F16]'
          }`}
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-start gap-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-[#B85D3B]" />
              <div>
                <p className="font-semibold">
                  {inputQuality.status === 'reject'
                    ? 'Photo Retake Recommended — Confidence Reduced'
                    : 'Photo Quality Notice'}
                </p>
                {inputQuality.issues.length > 0 && (
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {inputQuality.issues.map((issue) => (
                      <span
                        key={issue}
                        className="rounded-full border border-current/20 bg-white/70 px-2.5 py-0.5 text-[11px] font-semibold"
                      >
                        {formatInputQualityIssue(issue)}
                      </span>
                    ))}
                    <span className="rounded-full border border-current/20 bg-white/70 px-2.5 py-0.5 font-mono text-[11px]">
                      Confidence ×{inputQuality.confidence_multiplier.toFixed(2)}
                    </span>
                  </div>
                )}
                {inputQuality.recommendations.length > 0 && (
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-xs">
                    {inputQuality.recommendations.map((rec, idx) => (
                      <li key={idx}>{rec}</li>
                    ))}
                  </ul>
                )}
                <p className="mt-2 font-mono text-[11px] opacity-80">
                  Sharpness {Math.round(inputQuality.blur_score)} · Brightness{' '}
                  {Math.round(inputQuality.mean_brightness)} · Foreground{' '}
                  {Math.round(inputQuality.foreground_ratio * 100)}%
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {onOpenPhotoTips && (
                <button
                  type="button"
                  onClick={onOpenPhotoTips}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#DFD4C2] bg-white px-3 py-1.5 text-xs font-semibold text-[#1E2D4C] transition hover:border-[#B85D3B]"
                >
                  <Lightbulb className="h-3.5 w-3.5 text-[#B85D3B]" />
                  <span>Photo Tips</span>
                </button>
              )}
              {onRetakePhoto && (
                <button
                  type="button"
                  onClick={onRetakePhoto}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#B85D3B] px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-[#9E4C2D]"
                >
                  <Camera className="h-3.5 w-3.5" />
                  <span>Retake Photo</span>
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Error state if DEEP failed */}
      {scan.status === 'failed' && scan.error_message && (
        <div className="flex items-start gap-3 rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-700" />
          <div>
            <p className="font-semibold">Deep processing encountered an error</p>
            <p className="mt-0.5 text-xs">{scan.error_message}</p>
          </div>
        </div>
      )}

      {/* FAST Result Card */}
      {fast && (
        <section className="rounded-2xl border border-[#DFD4C2] bg-white p-6 shadow-xs">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold tracking-widest text-[#B85D3B] uppercase">
                Stage 1 · Instant Garment Identification ({fast.provider})
              </p>
              <h2 className="mt-1 text-3xl font-bold text-[#1E2D4C]">
                {labelize(deep?.garment_type || fast.garment_type)}
              </h2>
            </div>
            <ConfidenceBadge
              confidence={fast.confidence}
              band={fast.confidence_band}
              isEstimated={fast.is_estimated}
            />
          </div>

          <div className="mt-4 flex flex-wrap gap-2">
            {[
              { k: 'Category', v: labelize(deep?.cultural_category || fast.cultural_category) },
              { k: 'Pattern', v: labelize(deep?.pattern || fast.pattern) },
              { k: 'Style', v: labelize(deep?.style || fast.style) },
              { k: 'Formality', v: labelize(deep?.formality || fast.formality) },
              { k: 'Season', v: labelize(deep?.season || fast.season) },
              { k: 'Initial Weave Guess', v: labelize(fast.rough_fabric) },
            ].map((chip) => (
              <div
                key={chip.k}
                className="rounded-xl border border-[#EDE6DA] bg-[#FAF7F2] px-3 py-1.5 text-xs"
              >
                <span className="text-[#5C6577]">{chip.k}: </span>
                <span className="font-semibold text-[#1E2D4C]">{chip.v}</span>
              </div>
            ))}
          </div>

          {/* Color swatches */}
          {displayColors.length > 0 && (
            <div className="mt-4 flex flex-wrap items-center gap-2.5">
              <span className="text-xs font-semibold text-[#5C6577]">Detected Palette:</span>
              {displayColors.map((c, idx) => (
                <div
                  key={`${c.hex}-${idx}`}
                  className="inline-flex items-center gap-2 rounded-full border border-[#EDE6DA] bg-white px-2.5 py-1 text-xs"
                >
                  <span
                    className="h-3.5 w-3.5 rounded-full border border-black/15"
                    style={{ backgroundColor: c.hex }}
                  />
                  <span className="font-semibold text-[#1E2D4C]">{c.name}</span>
                  <span className="font-mono text-[10px] text-[#5C6577]">
                    {formatConfidencePct(c.confidence)}%
                  </span>
                </div>
              ))}
            </div>
          )}

          <p className="mt-4 text-xs leading-relaxed text-[#5C6577]">{fast.disclaimer}</p>
        </section>
      )}

      {/* Background DEEP indicator */}
      {isProcessingDeep && (
        <div className="animate-pulse-soft flex items-center gap-3 rounded-2xl border border-[#B85D3B]/30 bg-[#F6E6DF]/60 px-5 py-4 text-sm text-[#1E2D4C]">
          <Loader2 className="h-5 w-5 shrink-0 animate-spin text-[#B85D3B]" />
          <div>
            <p className="font-semibold">
              Reading the weave… segmenting foreground, fusing care labels, and scoring 8 textile dimensions.
            </p>
            <p className="text-xs text-[#5C6577]">
              Results stream in automatically via WebSocket as soon as the worker finishes.
            </p>
          </div>
        </div>
      )}

      {/* DEEP Results */}
      {deep && (
        <>
          {/* Fabric Analysis + OCR Fusion */}
          <section className="rounded-2xl border border-[#DFD4C2] bg-white p-6 shadow-xs">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-xs font-semibold tracking-widest text-[#3E6B5C] uppercase">
                  Stage 2 · Estimated Fabric &amp; Textile Composition
                </p>
                <h3 className="font-editorial mt-1 text-2xl font-bold text-[#1E2D4C]">
                  {labelize(deep.fabric.primary_fabric)}
                </h3>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {deep.fabric.ocr_fused && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#1E2D4C] px-2.5 py-0.5 text-xs font-semibold text-white">
                    <Tag className="h-3 w-3" />
                    Care-Label OCR Fused
                  </span>
                )}
                <ConfidenceBadge
                  confidence={deep.fabric.confidence}
                  band={deep.fabric.confidence_band}
                  isEstimated={deep.fabric.is_estimated}
                />
              </div>
            </div>

            {deep.fabric.blend.length > 0 && (
              <div className="mt-4 space-y-2">
                <div className="flex h-3 overflow-hidden rounded-full bg-[#EDE6DA]">
                  {deep.fabric.blend.map((b, i) => (
                    <div
                      key={`${b.material}-${i}`}
                      style={{ width: `${Math.max(5, b.percentage)}%` }}
                      className={
                        i === 0
                          ? 'bg-[#1E2D4C]'
                          : i === 1
                            ? 'bg-[#B85D3B]'
                            : 'bg-[#3E6B5C]'
                      }
                      title={`${labelize(b.material)}: ${b.percentage}% (${b.source})`}
                    />
                  ))}
                </div>
                <div className="flex flex-wrap gap-3 text-xs">
                  {deep.fabric.blend.map((b, i) => (
                    <span key={`${b.material}-legend-${i}`} className="inline-flex items-center gap-1.5">
                      <span
                        className={`h-2.5 w-2.5 rounded-full ${
                          i === 0
                            ? 'bg-[#1E2D4C]'
                            : i === 1
                              ? 'bg-[#B85D3B]'
                              : 'bg-[#3E6B5C]'
                        }`}
                      />
                      <span className="font-semibold text-[#1E2D4C]">
                        {b.percentage}% {labelize(b.material)}
                      </span>
                      <span className="text-[#5C6577]">({labelize(b.source)})</span>
                    </span>
                  ))}
                </div>
              </div>
            )}

            <p className="mt-4 text-sm leading-relaxed text-[#1E2D4C]">
              {deep.fabric.texture_notes}
            </p>
            <p className="mt-2 text-xs text-[#5C6577]">{deep.fabric.disclaimer}</p>
          </section>

      {/* Scroll-driven macro weave zoom (1.0x -> 2.6x) with staged callouts */}
      {deep && zoomTargetUrl && (
        <section
          ref={macroTrackRef}
          aria-label="Scroll-driven weave and texture zoom"
          className="relative min-h-[460px] rounded-[20px] border border-[#C9C6DD] bg-[#EAE3D5] p-5"
        >
          <div className="sticky top-28 grid gap-5 md:grid-cols-12 md:items-center">
            <div className="md:col-span-7">
              <div className="flex items-center justify-between gap-2 pb-2">
                <span className="text-[11px] font-semibold tracking-[0.08em] text-[#3D4D9A] uppercase">
                  {macroUrl ? 'Macro Weave Scroll Zoom' : 'Textile Surface Scroll Zoom'}
                </span>
                <span className="tabular-nums rounded-full border border-[#C9C6DD] bg-[#F4EFE6] px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#1B1F3B]">
                  {macroZoomScale.toFixed(2)}×
                </span>
              </div>
              <div className="swatch-card h-64 overflow-hidden p-2">
                <div className="h-full w-full overflow-hidden rounded-xl bg-[#F4EFE6]">
                  <img
                    src={zoomTargetUrl}
                    alt={macroUrl ? 'Macro weave close-up' : 'Primary textile surface'}
                    style={{
                      transform: `scale(${macroZoomScale.toFixed(3)})`,
                      transformOrigin: 'center center',
                    }}
                    className="h-full w-full object-cover will-change-transform"
                  />
                </div>
              </div>
            </div>

            <div className="space-y-2.5 md:col-span-5">
              <p className="text-xs font-semibold text-[#1B1F3B]">
                Scroll through the weave to inspect thread density &amp; drape notes
              </p>
              {[
                {
                  threshold: 0.25,
                  eyebrow: '25% · Weave Structure',
                  body: `${labelize(deep.quality.weave_density.label)} (${deep.quality.weave_density.score.toFixed(1)}/5)`,
                },
                {
                  threshold: 0.55,
                  eyebrow: '55% · Fiber & Finish',
                  body: `${labelize(deep.fabric.primary_fabric)} · ${labelize(deep.quality.sheen.label)}`,
                },
                {
                  threshold: 0.8,
                  eyebrow: '80% · Durability & Care',
                  body: `${labelize(deep.quality.durability.label)} · ${deep.care_guidance.washing}`,
                },
              ].map((callout) => {
                const visible = reducedMotion || macroProgress >= callout.threshold;
                return (
                  <div
                    key={callout.eyebrow}
                    style={{
                      opacity: visible ? 1 : 0.25,
                      transform: visible ? 'translateY(0px)' : 'translateY(8px)',
                    }}
                    className="rounded-xl border border-[#C9C6DD] bg-[#F4EFE6] px-3.5 py-2.5 transition-all duration-300"
                  >
                    <p className="text-[10px] font-bold tracking-[0.08em] text-[#3D4D9A] uppercase">
                      {callout.eyebrow}
                    </p>
                    <p className="mt-0.5 text-xs font-medium text-[#1B1F3B]">{callout.body}</p>
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      )}

      {/* 8-Metric Quality Rubric */}
      <ScrollRevealSection delayMs={80}>
          <section ref={qualitySectionRef} className="rounded-2xl border border-[#DFD4C2] bg-white p-6 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-4">
                <QualityRing score={deep.quality.overall_score} progress={qualityReveal} />
                <div>
                  <p className="text-xs font-semibold tracking-widest text-[#B85D3B] uppercase">
                    Estimated Quality Rubric
                  </p>
                  <div className="mt-1 flex flex-wrap items-baseline gap-2.5">
                    <h3 className="font-editorial tabular-nums text-2xl font-bold text-[#1E2D4C]">
                      {deep.quality.overall_score.toFixed(1)} / 5.0
                    </h3>
                    {deep.quality.macro_used && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#E5EFEA] px-2.5 py-0.5 text-[11px] font-semibold text-[#264D40]">
                        <ScanSearch className="h-3 w-3" />
                        Macro Close-Up Used
                      </span>
                    )}
                  </div>
                </div>
              </div>
              <ConfidenceBadge
                confidence={deep.quality.confidence}
                band={deep.quality.confidence_band}
                isEstimated={deep.quality.is_estimated}
              />
            </div>

            <div className="mt-5 grid gap-5 lg:grid-cols-12 lg:items-start">
              {radarAxes.length >= 3 && (
                <div className="lg:col-span-5">
                  <RadarChart
                    title="8-Axis Textile Fingerprint"
                    axes={radarAxes}
                    overallConfidence={deep.quality.confidence}
                    revealProgress={qualityReveal}
                  />
                </div>
              )}

              <div className={`grid gap-3.5 sm:grid-cols-2 ${radarAxes.length >= 3 ? 'lg:col-span-7' : 'lg:col-span-12'}`}>
                {QUALITY_METRIC_LABELS.map(({ key, title }) => {
                  const metric = deep.quality[key];
                  const widthPct = Math.max(0, Math.min(100, (metric.score / 5) * 100));
                  return (
                    <div key={key} className="rounded-xl border border-[#C9C6DD] bg-[#F4EFE6]/70 p-3.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-[#1B1F3B]">{title}</span>
                        <span className="tabular-nums font-mono text-xs font-semibold text-[#3D4D9A]">
                          {metric.score.toFixed(1)}/5 · {formatConfidencePct(metric.confidence)}%
                        </span>
                      </div>
                      <div className="mt-2 h-2 overflow-hidden rounded-full bg-[#EAE3D5]">
                        <div
                          className="h-full rounded-full bg-[#1B1F3B] transition-all"
                          style={{ width: `${widthPct}%` }}
                        />
                      </div>
                      <p className="mt-1.5 text-[11px] text-[#5C6577]">
                        <span className="font-semibold text-[#1B1F3B]">{labelize(metric.label)}:</span>{' '}
                        {metric.notes}
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>

            {deep.quality.caveats.length > 0 && (
              <div className="mt-4 rounded-xl bg-[#FAF7F2] px-4 py-3 text-xs text-[#5C6577]">
                {deep.quality.caveats.join(' ')}
              </div>
            )}
          </section>
      </ScrollRevealSection>

          {/* Care Guidance */}
          <section className="rounded-2xl border border-[#DFD4C2] bg-white p-6 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-xs font-semibold tracking-widest text-[#3E6B5C] uppercase">
                  Garment Care Rituals
                </p>
                <h3 className="font-editorial mt-1 text-2xl font-bold text-[#1E2D4C]">
                  Tailored for {labelize(deep.care_guidance.fabric_basis)}
                </h3>
              </div>
            </div>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {[
                { label: 'Washing', value: deep.care_guidance.washing, icon: Droplets },
                { label: 'Drying', value: deep.care_guidance.drying, icon: Wind },
                { label: 'Ironing', value: deep.care_guidance.ironing, icon: Flame },
                { label: 'Storage', value: deep.care_guidance.storage, icon: Layers },
              ].map(({ label, value, icon: Icon }) => (
                <div
                  key={label}
                  className="flex items-start gap-3 rounded-xl border border-[#EDE6DA] bg-[#FAF7F2]/60 p-3.5"
                >
                  <div className="rounded-lg bg-white p-2 text-[#3E6B5C] shadow-xs">
                    <Icon className="h-4 w-4" />
                  </div>
                  <div>
                    <p className="text-xs font-bold text-[#1E2D4C] uppercase">{label}</p>
                    <p className="mt-0.5 text-xs leading-relaxed text-[#5C6577]">{value}</p>
                  </div>
                </div>
              ))}
            </div>

            {deep.care_guidance.special_warnings.length > 0 && (
              <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
                <p className="text-xs font-bold text-amber-900 uppercase">Special Care Warnings</p>
                <ul className="mt-1.5 space-y-1 text-xs text-amber-900">
                  {deep.care_guidance.special_warnings.map((w, idx) => (
                    <li key={idx}>• {w}</li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        </>
      )}

      {/* Outfits */}
      {scan.outfits.length > 0 && (
        <section className="space-y-3">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-[#B85D3B]" />
            <h3 className="font-editorial text-2xl font-bold text-[#1E2D4C]">
              Best-Matching Outfits ({scan.outfits.length})
            </h3>
          </div>
          <div className="space-y-3">
            {scan.outfits.map((outfit) => (
              <OutfitCard key={outfit.id} outfit={outfit} onFeedback={onOutfitFeedback} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
