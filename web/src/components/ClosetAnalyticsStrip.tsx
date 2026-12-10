import { labelize } from '../lib/format';
import type { WardrobeGarmentResponse } from '../types/api';

export interface ClosetSummary {
  total: number;
  avgQuality: number;
  topColors: Array<{ name: string; hex: string; count: number }>;
  fabricShares: Array<{ fabric: string; count: number; pct: number }>;
  seasonCounts: Array<{ season: string; count: number }>;
  capsuleHint: string;
}

const UPPER_GARMENTS = new Set(['kurta', 'shirt', 't_shirt', 'blouse', 'sweater', 'jacket', 'blazer', 'coat']);
const LOWER_GARMENTS = new Set(['trousers', 'jeans', 'salwar', 'dhoti', 'skirt']);

export function computeClosetSummary(garments: WardrobeGarmentResponse[]): ClosetSummary {
  const total = garments.length;
  if (total === 0) {
    return {
      total: 0,
      avgQuality: 0,
      topColors: [],
      fabricShares: [],
      seasonCounts: [],
      capsuleHint: 'Save garments to unlock closet analytics.',
    };
  }

  let qualitySum = 0;
  const colorMap = new Map<string, { name: string; hex: string; count: number }>();
  const fabricMap = new Map<string, number>();
  const seasonMap = new Map<string, number>();
  let upperCount = 0;
  let lowerCount = 0;

  for (const g of garments) {
    qualitySum += g.quality_overall_score;
    fabricMap.set(g.primary_fabric, (fabricMap.get(g.primary_fabric) ?? 0) + 1);
    seasonMap.set(g.season, (seasonMap.get(g.season) ?? 0) + 1);

    if (UPPER_GARMENTS.has(g.garment_type)) upperCount += 1;
    if (LOWER_GARMENTS.has(g.garment_type)) lowerCount += 1;

    const primaryColor = g.colors[0];
    if (primaryColor?.hex) {
      const hex = primaryColor.hex.toUpperCase();
      const prev = colorMap.get(hex);
      if (prev) {
        prev.count += 1;
      } else {
        colorMap.set(hex, { name: primaryColor.name, hex, count: 1 });
      }
    }
  }

  const topColors = [...colorMap.values()].sort((a, b) => b.count - a.count).slice(0, 6);
  const fabricShares = [...fabricMap.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 4)
    .map(([fabric, count]) => ({
      fabric,
      count,
      pct: Math.round((count / total) * 100),
    }));
  const seasonCounts = [...seasonMap.entries()]
    .sort((a, b) => b[1] - a[1])
    .map(([season, count]) => ({ season, count }));

  let capsuleHint = 'Balanced capsule — try pairing contrasting weaves in the Outfit Builder.';
  if (upperCount >= 2 && lowerCount === 0) {
    capsuleHint = `You have ${upperCount} upper garments saved and no bottomwear yet — add trousers, salwar, or denim for ready-to-wear combinations.`;
  } else if (lowerCount >= 2 && upperCount === 0) {
    capsuleHint = `You have ${lowerCount} lower-wear pieces — scan a kurta, shirt, or blouse to complete daily outfits.`;
  } else if (!seasonMap.has('monsoon') && !seasonMap.has('all_season')) {
    capsuleHint = 'No monsoon or all-season breathable pieces tagged yet — consider saving a lightweight cotton or linen staple.';
  }

  return {
    total,
    avgQuality: qualitySum / total,
    topColors,
    fabricShares,
    seasonCounts,
    capsuleHint,
  };
}

interface ClosetAnalyticsStripProps {
  garments: WardrobeGarmentResponse[];
  onFilterTerm?: (term: string) => void;
}

const FABRIC_BAR_COLORS = ['#1B1F3B', '#3D4D9A', '#E9A93B', '#8FA58B'];

export function ClosetAnalyticsStrip({ garments, onFilterTerm }: ClosetAnalyticsStripProps) {
  if (garments.length === 0) return null;
  const summary = computeClosetSummary(garments);

  return (
    <section
      aria-label="Closet textile and color analytics"
      className="swatch-card p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-[11px] font-semibold tracking-[0.08em] text-[#3D4D9A] uppercase">
            Atelier Closet Index
          </p>
          <h2 className="font-editorial mt-0.5 text-[22px] leading-tight font-semibold text-[#1B1F3B]">
            Your textile &amp; color fingerprint
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="tabular-nums rounded-xl border border-[#C9C6DD] bg-[#F4EFE6] px-3 py-1.5 font-mono text-xs font-semibold text-[#1B1F3B]">
            {summary.total} {summary.total === 1 ? 'piece' : 'pieces'}
          </span>
          <span className="tabular-nums rounded-xl border border-[#C9C6DD] bg-[#8FA58B] px-3 py-1.5 font-mono text-xs font-semibold text-[#1B1F3B]">
            Avg quality {summary.avgQuality.toFixed(1)}/5.0 (est.)
          </span>
        </div>
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        {/* Fabric mix bar */}
        <div className="rounded-xl border border-[#C9C6DD] bg-[#F4EFE6] p-3.5">
          <p className="text-xs font-semibold text-[#1B1F3B]">Primary fiber mix</p>
          <div className="mt-2 flex h-2.5 overflow-hidden rounded-full bg-[#EAE3D5]">
            {summary.fabricShares.map((item, idx) => (
              <div
                key={item.fabric}
                style={{
                  width: `${Math.max(6, item.pct)}%`,
                  backgroundColor: FABRIC_BAR_COLORS[idx % FABRIC_BAR_COLORS.length],
                }}
                title={`${labelize(item.fabric)}: ${item.pct}%`}
              />
            ))}
          </div>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {summary.fabricShares.map((item, idx) => (
              <button
                key={item.fabric}
                type="button"
                onClick={() => onFilterTerm?.(item.fabric)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#C9C6DD] bg-white px-2.5 py-1 text-[11px] font-medium text-[#1B1F3B] transition hover:border-[#1B1F3B]"
              >
                <span
                  className="h-2 w-2 rounded-full"
                  style={{ backgroundColor: FABRIC_BAR_COLORS[idx % FABRIC_BAR_COLORS.length] }}
                />
                <span>{labelize(item.fabric)}</span>
                <span className="tabular-nums font-mono text-[#5C6577]">{item.pct}%</span>
              </button>
            ))}
          </div>
        </div>

        {/* Dominant closet color swatches */}
        <div className="rounded-xl border border-[#C9C6DD] bg-[#F4EFE6] p-3.5">
          <p className="text-xs font-semibold text-[#1B1F3B]">Dominant color swatches</p>
          {summary.topColors.length > 0 ? (
            <div className="mt-2 flex flex-wrap gap-2">
              {summary.topColors.map((swatch) => (
                <button
                  key={swatch.hex}
                  type="button"
                  onClick={() => onFilterTerm?.(swatch.name)}
                  className="inline-flex items-center gap-2 rounded-xl border border-[#C9C6DD] bg-white px-2.5 py-1.5 text-xs font-medium text-[#1B1F3B] transition hover:border-[#1B1F3B]"
                >
                  <span
                    className="h-3.5 w-3.5 rounded-full border border-black/15"
                    style={{ backgroundColor: swatch.hex }}
                  />
                  <span>{swatch.name}</span>
                  <span className="tabular-nums font-mono text-[10px] text-[#5C6577]">
                    ×{swatch.count}
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <p className="mt-2 text-xs text-[#5C6577]">Scan more pieces to build your swatch wheel.</p>
          )}
        </div>
      </div>

      <p className="mt-3 rounded-xl border border-[#C9C6DD] bg-[#F4EFE6] px-3.5 py-2 text-xs text-[#1B1F3B]">
        <span className="font-semibold text-[#3D4D9A]">Capsule note:</span> {summary.capsuleHint}
      </p>
    </section>
  );
}
