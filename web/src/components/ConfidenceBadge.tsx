import { formatConfidencePct, getConfidenceBand } from '../lib/format';

interface ConfidenceBadgeProps {
  confidence: number;
  band?: string;
  isEstimated?: boolean;
  prefix?: string;
}

export function ConfidenceBadge({
  confidence,
  band,
  isEstimated = true,
  prefix,
}: ConfidenceBadgeProps) {
  const pct = formatConfidencePct(confidence);
  const resolvedBand = getConfidenceBand(confidence, band);

  const tone =
    resolvedBand === 'high'
      ? 'border-[#3E6B5C]/30 bg-[#E5EFEA] text-[#264D40]'
      : resolvedBand === 'medium'
        ? 'border-[#B85D3B]/30 bg-[#F6E6DF] text-[#8B3E21]'
        : 'border-amber-300 bg-amber-50 text-amber-900';

  const labelPrefix = prefix ? `${prefix}: ` : isEstimated ? 'Estimated · ' : '';

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold tracking-tight ${tone}`}
      title={`Confidence band: ${resolvedBand} (${pct}%)`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          resolvedBand === 'high'
            ? 'bg-[#3E6B5C]'
            : resolvedBand === 'medium'
              ? 'bg-[#B85D3B]'
              : 'bg-amber-600'
        }`}
      />
      <span>
        {labelPrefix}
        {pct}% ({resolvedBand})
      </span>
    </span>
  );
}

