/** Formatting utilities for garment labels, confidence bands, and timestamps. */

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

