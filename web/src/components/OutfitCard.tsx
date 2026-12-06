import { useState } from 'react';
import {
  Bookmark,
  ChevronDown,
  ChevronUp,
  Shirt,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-react';
import { labelize } from '../lib/format';
import type { FeedbackAction, OutfitResponse } from '../types/api';
import { ConfidenceBadge } from './ConfidenceBadge';

interface OutfitCardProps {
  outfit: OutfitResponse;
  onFeedback: (outfitId: string, action: FeedbackAction) => Promise<void>;
}

const AXES: Array<{ key: keyof OutfitResponse['explanation']; label: string }> = [
  { key: 'color', label: 'Color Harmony' },
  { key: 'texture_contrast', label: 'Texture Contrast' },
  { key: 'silhouette_proportion', label: 'Silhouette & Proportion' },
  { key: 'formality', label: 'Formality' },
  { key: 'season', label: 'Season & Weather' },
];

export function OutfitCard({ outfit, onFeedback }: OutfitCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [activeAction, setActiveAction] = useState<FeedbackAction | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleAction = async (action: FeedbackAction) => {
    setSubmitting(true);
    try {
      await onFeedback(outfit.id, action);
      setActiveAction(action);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <article className="rounded-2xl border border-[#DFD4C2] bg-white p-5 shadow-xs transition hover:border-[#B85D3B]/40">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-[#B85D3B]" />
            <h3 className="font-editorial text-xl font-bold text-[#1E2D4C]">{outfit.title}</h3>
          </div>
          {Object.keys(outfit.context).length > 0 && (
            <div className="mt-1 flex flex-wrap gap-1.5">
              {Object.entries(outfit.context).map(([k, v]) => (
                <span
                  key={k}
                  className="rounded-md bg-[#FAF7F2] px-2 py-0.5 text-[11px] font-medium text-[#5C6577]"
                >
                  {labelize(k)}: {labelize(v)}
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          <span className="rounded-full bg-[#1E2D4C]/5 px-2.5 py-0.5 font-mono text-xs font-medium text-[#1E2D4C]">
            Score {Math.round(outfit.score * 100)}
          </span>
          <ConfidenceBadge confidence={outfit.confidence} isEstimated={false} prefix="Match" />
        </div>
      </div>

      {/* Garment chips */}
      <div className="mt-4 flex flex-wrap gap-2">
        {outfit.items.map((item, idx) => (
          <div
            key={`${item.role}-${item.garment_type}-${idx}`}
            className="flex items-center gap-2 rounded-xl border border-[#EDE6DA] bg-[#FAF7F2] px-3 py-1.5 text-xs"
          >
            <span className="font-semibold text-[#B85D3B] uppercase">{labelize(item.role)}</span>
            <span className="font-medium text-[#1E2D4C]">
              {item.color} {labelize(item.garment_type)}
            </span>
            <span className="text-[#5C6577]">({labelize(item.fabric)})</span>
            <span
              className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                item.source === 'wardrobe'
                  ? 'bg-[#E5EFEA] text-[#264D40]'
                  : 'bg-[#EDE6DA] text-[#5C6577]'
              }`}
            >
              {item.source === 'wardrobe' ? 'Owned' : 'Catalog'}
            </span>
          </div>
        ))}
      </div>

      {outfit.explanation.overall_summary && (
        <p className="mt-3.5 text-sm leading-relaxed text-[#1E2D4C]">
          {outfit.explanation.overall_summary}
        </p>
      )}

      {/* 5-Axis expandable explanation */}
      <div className="mt-3 border-t border-[#EDE6DA] pt-3">
        <button
          type="button"
          onClick={() => setExpanded((prev) => !prev)}
          className="flex w-full items-center justify-between text-left text-xs font-semibold tracking-wide text-[#1E2D4C] uppercase transition hover:text-[#B85D3B]"
        >
          <span>Why this works · 5-axis breakdown</span>
          {expanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>

        {expanded && (
          <dl className="mt-3 grid gap-2.5 sm:grid-cols-2">
            {AXES.map(({ key, label }) => {
              const value = outfit.explanation[key];
              if (!value) return null;
              return (
                <div key={key} className="rounded-xl bg-[#FAF7F2] p-3">
                  <dt className="text-[11px] font-bold tracking-wider text-[#B85D3B] uppercase">
                    {label}
                  </dt>
                  <dd className="mt-1 text-xs leading-relaxed text-[#1E2D4C]">{value}</dd>
                </div>
              );
            })}
          </dl>
        )}
      </div>

      {/* Feedback actions */}
      <div className="mt-4 flex flex-wrap items-center justify-end gap-2 border-t border-[#EDE6DA] pt-3">
        {(
          [
            { action: 'like', label: 'Like', icon: ThumbsUp },
            { action: 'dislike', label: 'Dislike', icon: ThumbsDown },
            { action: 'save', label: 'Save', icon: Bookmark },
            { action: 'wear', label: 'Wear', icon: Shirt },
          ] as const
        ).map(({ action, label, icon: Icon }) => {
          const selected = activeAction === action;
          return (
            <button
              key={action}
              type="button"
              disabled={submitting}
              onClick={() => handleAction(action)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition disabled:opacity-50 ${
                selected
                  ? 'border-[#1E2D4C] bg-[#1E2D4C] text-white'
                  : 'border-[#EDE6DA] bg-white text-[#1E2D4C] hover:border-[#B85D3B]/50 hover:bg-[#FAF7F2]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span>{label}</span>
            </button>
          );
        })}
      </div>
    </article>
  );
}

