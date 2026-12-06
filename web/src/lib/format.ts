/** Formatting utilities for garment labels, confidence bands, and timestamps. */

import type { InputQualityReport } from '../types/api';

const INPUT_QUALITY_ISSUE_LABELS: Record<string, string> = {
  too_small: 'Low Resolution',
  synthetic_or_blank: 'Low Surface Detail',
  blurry: 'Severely Blurry',
  slightly_blurry: 'Slightly Soft Focus',
  underexposed: 'Too Dark',
  overexposed: 'Overexposed',
  no_clear_garment: 'Framing / Background',
  out_of_domain: 'Non-Garment / OOD',
};

export function formatInputQualityIssue(code: string): string {
  return INPUT_QUALITY_ISSUE_LABELS[code] ?? labelize(code);
}

export function parseInputQuality(
  context: Record<string, unknown> | null | undefined,
): InputQualityReport | null {
  if (!context || typeof context !== 'object') return null;
  const raw = context.input_quality;
  if (!raw || typeof raw !== 'object') return null;
  const rec = raw as Record<string, unknown>;
  const status = rec.status;
  if (status !== 'pass' && status !== 'warn' && status !== 'reject') return null;
  return {
    passed: Boolean(rec.passed),
    status,
    width: typeof rec.width === 'number' ? rec.width : 0,
    height: typeof rec.height === 'number' ? rec.height : 0,
    blur_score: typeof rec.blur_score === 'number' ? rec.blur_score : 0,
    mean_brightness: typeof rec.mean_brightness === 'number' ? rec.mean_brightness : 0,
    foreground_ratio: typeof rec.foreground_ratio === 'number' ? rec.foreground_ratio : 0,
    texture_std: typeof rec.texture_std === 'number' ? rec.texture_std : 0,
    ood_score: typeof rec.ood_score === 'number' ? rec.ood_score : null,
    issues: Array.isArray(rec.issues) ? rec.issues.map((item) => String(item)) : [],
    recommendations: Array.isArray(rec.recommendations)
      ? rec.recommendations.map((item) => String(item))
      : [],
    confidence_multiplier:
      typeof rec.confidence_multiplier === 'number' ? rec.confidence_multiplier : 1,
  };
}

export function labelize(raw: string | null | undefined): string {
  if (!raw) return '—';
  return raw
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function formatConfidencePct(confidence: number): number {
  const clamped = Math.max(0, Math.min(1, confidence));
  return Math.round(clamped * 100);
}

export function getConfidenceBand(confidence: number, backendBand?: string): 'high' | 'medium' | 'low' {
  if (backendBand === 'high' || backendBand === 'medium' || backendBand === 'low') {
    return backendBand;
  }
  if (confidence >= 0.8) return 'high';
  if (confidence >= 0.6) return 'medium';
  return 'low';
}

export function formatRelativeDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export const QUALITY_METRIC_LABELS: Array<{
  key:
    | 'weave_density'
    | 'pilling'
    | 'stitching'
    | 'drape'
    | 'sheen'
    | 'wrinkle_tendency'
    | 'durability'
    | 'expected_wash_life';
  title: string;
}> = [
  { key: 'weave_density', title: 'Weave Density' },
  { key: 'stitching', title: 'Stitching & Finish' },
  { key: 'drape', title: 'Drape & Fall' },
  { key: 'durability', title: 'Durability' },
  { key: 'pilling', title: 'Pilling Resistance' },
  { key: 'sheen', title: 'Surface Sheen' },
  { key: 'wrinkle_tendency', title: 'Wrinkle Recovery' },
  { key: 'expected_wash_life', title: 'Expected Wash-Life' },
];

