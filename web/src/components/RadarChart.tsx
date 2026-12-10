import { useId, useState } from 'react';

export interface RadarAxis {
  key: string;
  label: string;
  shortLabel?: string;
  value: number;
  maxValue?: number;
  confidence?: number;
  detail?: string;
}

interface RadarChartProps {
  title: string;
  axes: RadarAxis[];
  overallConfidence?: number;
  revealProgress?: number;
  size?: number;
  accentColor?: string;
}

function polarPoint(cx: number, cy: number, radius: number, angleRad: number): { x: number; y: number } {
  return {
    x: cx + radius * Math.cos(angleRad),
    y: cy + radius * Math.sin(angleRad),
  };
}

export function RadarChart({
  title,
  axes,
  overallConfidence,
  revealProgress = 1,
  size = 248,
  accentColor = '#3D4D9A',
}: RadarChartProps) {
  const [selectedKey, setSelectedKey] = useState<string | null>(axes[0]?.key ?? null);
  const filterId = useId();

  if (axes.length < 3) return null;

  const cx = size / 2;
  const cy = size / 2;
  const maxRadius = size * 0.34;
  const labelRadius = size * 0.44;
  const rings = [0.25, 0.5, 0.75, 1];
  const stepAngle = (Math.PI * 2) / axes.length;
  const startAngle = -Math.PI / 2;

  // Lower model confidence softly softens the radar edge; higher confidence sharpens it.
  const blurDeviation =
    overallConfidence !== undefined && overallConfidence < 0.75
      ? Math.max(0.4, (0.75 - overallConfidence) * 4)
      : 0;

  const clampedReveal = Math.max(0.05, Math.min(1, revealProgress));
  const vertices = axes.map((axis, idx) => {
    const maxVal = axis.maxValue ?? 5;
    const norm = Math.max(0, Math.min(1, axis.value / maxVal)) * clampedReveal;
    const angle = startAngle + idx * stepAngle;
    const pt = polarPoint(cx, cy, maxRadius * norm, angle);
    const labelPt = polarPoint(cx, cy, labelRadius, angle);
    return { axis, norm, angle, pt, labelPt };
  });

  const polygonPoints = vertices.map((v) => `${v.pt.x.toFixed(1)},${v.pt.y.toFixed(1)}`).join(' ');
  const selected = vertices.find((v) => v.axis.key === selectedKey) ?? vertices[0];

  return (
    <div className="rounded-[20px] border border-[#C9C6DD] bg-[#F4EFE6]/70 p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] font-semibold tracking-[0.08em] text-[#3D4D9A] uppercase">{title}</p>
        {overallConfidence !== undefined && (
          <span className="tabular-nums rounded-full border border-[#C9C6DD] bg-white px-2 py-0.5 font-mono text-[10px] font-medium text-[#1B1F3B]">
            Confidence {Math.round(overallConfidence * 100)}%
          </span>
        )}
      </div>

      <div className="mt-2 flex flex-col items-center">
        <svg
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          role="img"
          aria-label={`${title}: ${axes.map((a) => `${a.label} ${a.value.toFixed(1)}`).join(', ')}`}
          className="overflow-visible select-none"
        >
          <defs>
            {blurDeviation > 0 && (
              <filter id={filterId} x="-15%" y="-15%" width="130%" height="130%">
                <feGaussianBlur stdDeviation={blurDeviation.toFixed(2)} />
              </filter>
            )}
          </defs>

          {rings.map((r) => {
            const pts = axes
              .map((_, idx) => {
                const p = polarPoint(cx, cy, maxRadius * r, startAngle + idx * stepAngle);
                return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;
              })
              .join(' ');
            return (
              <polygon
                key={r}
                points={pts}
                fill="none"
                stroke="#C9C6DD"
                strokeWidth="1"
                strokeDasharray={r < 1 ? '2 2' : undefined}
              />
            );
          })}

          {vertices.map(({ axis, angle }) => {
            const outer = polarPoint(cx, cy, maxRadius, angle);
            return (
              <line
                key={axis.key}
                x1={cx}
                y1={cy}
                x2={outer.x}
                y2={outer.y}
                stroke="#C9C6DD"
                strokeWidth="1"
              />
            );
          })}

          <polygon
            points={polygonPoints}
            fill={accentColor}
            fillOpacity={0.18}
            stroke={accentColor}
            strokeWidth="2"
            filter={blurDeviation > 0 ? `url(#${filterId})` : undefined}
          />

          {vertices.map(({ axis, pt, labelPt }) => {
            const isSelected = selected?.axis.key === axis.key;
            return (
              <g key={axis.key}>
                <text
                  x={labelPt.x}
                  y={labelPt.y}
                  textAnchor="middle"
                  dominantBaseline="central"
                  className="fill-[#1B1F3B] text-[10px] font-semibold"
                >
                  {axis.shortLabel || axis.label}
                </text>
                <circle
                  cx={pt.x}
                  cy={pt.y}
                  r={isSelected ? 5.5 : 4}
                  fill={isSelected ? '#E9A93B' : accentColor}
                  stroke="#1B1F3B"
                  strokeWidth="1.5"
                  className="cursor-pointer transition-all"
                  tabIndex={0}
                  role="button"
                  aria-label={`${axis.label}: ${axis.value.toFixed(1)} out of ${axis.maxValue ?? 5}`}
                  onMouseEnter={() => setSelectedKey(axis.key)}
                  onFocus={() => setSelectedKey(axis.key)}
                  onClick={() => setSelectedKey(axis.key)}
                />
              </g>
            );
          })}
        </svg>
      </div>

      {selected && (
        <div className="mt-2 rounded-xl border border-[#C9C6DD] bg-white px-3 py-2 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-[#1B1F3B]">{selected.axis.label}</span>
            <span className="tabular-nums font-mono font-semibold text-[#3D4D9A]">
              {selected.axis.value.toFixed(1)} / {(selected.axis.maxValue ?? 5).toFixed(1)}
            </span>
          </div>
          {selected.axis.detail && (
            <p className="mt-0.5 text-[11px] leading-snug text-[#5C6577]">{selected.axis.detail}</p>
          )}
        </div>
      )}
    </div>
  );
}
