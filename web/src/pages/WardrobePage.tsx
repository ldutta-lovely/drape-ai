import React, { useCallback, useEffect, useState } from 'react';
import {
  Check,
  Loader2,
  Pencil,
  RefreshCw,
  Search,
  Shirt,
  Sparkles,
  Trash2,
  Wand2,
  X,
} from 'lucide-react';
import { ClosetAnalyticsStrip } from '../components/ClosetAnalyticsStrip';
import { ConfidenceBadge } from '../components/ConfidenceBadge';
import { OutfitCard } from '../components/OutfitCard';
import { ScrollRevealSection } from '../components/ScrollRevealSection';
import { useToast } from '../components/Toast';
import { useAuth } from '../context/AuthContext';
import { drapeApi, DrapeApiError, resolveMediaUrl } from '../lib/api';
import { labelize } from '../lib/format';
import type { FeedbackAction, OutfitResponse, WardrobeGarmentResponse } from '../types/api';

interface WardrobePageProps {
  onGarmentsSynced?: (garments: WardrobeGarmentResponse[]) => void;
  onNavigateToScan?: () => void;
}

export function WardrobePage({ onGarmentsSynced, onNavigateToScan }: WardrobePageProps) {
  const { token } = useAuth();
  const { pushToast } = useToast();

  const [garments, setGarments] = useState<WardrobeGarmentResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<string>('');
  const [season, setSeason] = useState<string>('');

  const [outfitsLoading, setOutfitsLoading] = useState(false);
  const [ownOutfits, setOwnOutfits] = useState<OutfitResponse[]>([]);
  const [feedbackApplied, setFeedbackApplied] = useState(false);
  const [anchorName, setAnchorName] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState<{
    garment_type: string;
    primary_fabric: string;
    pattern: string;
    formality: string;
    season: string;
    notes: string;
  }>({
    garment_type: '',
    primary_fabric: '',
    pattern: '',
    formality: '',
    season: '',
    notes: '',
  });
  const [savingEdit, setSavingEdit] = useState(false);

  const loadGarments = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      const res = await drapeApi.listWardrobeGarments(token, {
        cultural_category: category || undefined,
        season: season || undefined,
        q: query.trim() || undefined,
        limit: 100,
      });
      setGarments(res.items);
      setTotal(res.total);
      onGarmentsSynced?.(res.items);
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Unable to load wardrobe.';
      pushToast(msg, 'error');
    } finally {
      setLoading(false);
    }
  }, [token, category, season, query, onGarmentsSynced, pushToast]);

  useEffect(() => {
    loadGarments();
  }, [loadGarments]);

  const handleGenerateOutfits = async (anchorGarment?: WardrobeGarmentResponse) => {
    if (!token) return;
    setOutfitsLoading(true);
    try {
      const res = await drapeApi.outfitsFromWardrobe(token, {
        anchor_garment_id: anchorGarment?.id,
        season: season || undefined,
        limit: 5,
      });
      setOwnOutfits(res.items);
      setFeedbackApplied(res.feedback_applied);
      setAnchorName(anchorGarment ? labelize(anchorGarment.garment_type) : null);
      if (res.items.length === 0) {
        pushToast('Save at least 2 compatible garments to generate owned outfits.', 'info');
      }
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Outfit matching failed.';
      pushToast(msg, 'error');
    } finally {
      setOutfitsLoading(false);
    }
  };

  const handleRemove = async (garmentId: string) => {
    if (!token) return;
    try {
      await drapeApi.removeGarmentFromWardrobe(token, garmentId);
      setGarments((prev) => {
        const next = prev.filter((g) => g.id !== garmentId);
        onGarmentsSynced?.(next);
        return next;
      });
      setTotal((prev) => Math.max(0, prev - 1));
      pushToast('Removed garment from wardrobe.', 'success');
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Failed to remove garment.';
      pushToast(msg, 'error');
    }
  };

  const handleFeedback = async (outfitId: string, action: FeedbackAction) => {
    if (!token) return;
    try {
      await drapeApi.submitOutfitFeedback(token, outfitId, action);
      pushToast(`Recorded "${action}" — future owned-outfit rankings will adapt.`, 'success');
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Failed to submit feedback.';
      pushToast(msg, 'error');
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    loadGarments();
  };

  const startEdit = (garment: WardrobeGarmentResponse) => {
    setEditingId(garment.id);
    setEditDraft({
      garment_type: garment.garment_type,
      primary_fabric: garment.primary_fabric,
      pattern: garment.pattern,
      formality: garment.formality,
      season: garment.season,
      notes: garment.notes || '',
    });
  };

  const handleSaveEdit = async (garmentId: string) => {
    if (!token) return;
    setSavingEdit(true);
    try {
      const updated = await drapeApi.updateWardrobeGarment(token, garmentId, {
        garment_type: editDraft.garment_type.trim() || undefined,
        primary_fabric: editDraft.primary_fabric.trim() || undefined,
        pattern: editDraft.pattern.trim() || undefined,
        formality: editDraft.formality.trim() || undefined,
        season: editDraft.season.trim() || undefined,
        notes: editDraft.notes,
      });
      setGarments((prev) => {
        const next = prev.map((item) => (item.id === garmentId ? updated : item));
        onGarmentsSynced?.(next);
        return next;
      });
      setEditingId(null);
      pushToast('Updated garment tags — future styling & matches will use your corrections.', 'success');
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Failed to update garment tags.';
      pushToast(msg, 'error');
    } finally {
      setSavingEdit(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top header & generator CTA */}
      <div className="flex flex-wrap items-end justify-between gap-4 rounded-3xl border border-[#DFD4C2] bg-white p-6 shadow-xs">
        <div>
          <p className="text-xs font-semibold tracking-widest text-[#B85D3B] uppercase">
            pgvector Similarity + Preference Re-Ranking
          </p>
          <h1 className="mt-1 text-3xl font-bold text-[#1E2D4C]">
            My Digital Wardrobe ({total})
          </h1>
          <p className="mt-1 text-sm text-[#5C6577]">
            Filter your scanned garments, inspect care rituals, or generate outfits exclusively from
            pieces you own.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={loadGarments}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#EDE6DA] bg-[#FAF7F2] px-3.5 py-2.5 text-xs font-semibold text-[#1E2D4C] hover:border-[#1E2D4C]/40"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>

          <button
            type="button"
            disabled={garments.length < 2 || outfitsLoading}
            onClick={() => handleGenerateOutfits()}
            className="inline-flex items-center gap-2 rounded-xl bg-[#1E2D4C] px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-[#2D4068] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {outfitsLoading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Sparkles className="h-4 w-4 text-[#E8A98E]" />
            )}
            <span>
              {garments.length < 2
                ? 'Save 2+ garments for Outfits'
                : 'Outfits From What I Own'}
            </span>
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#EDE6DA] bg-white p-4">
        <form onSubmit={handleSearchSubmit} className="flex min-w-[240px] flex-1 items-center gap-2">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[#5C6577]" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search kurta, silk, indigo, linen..."
              className="w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 py-2 pr-3 pl-9 text-sm text-[#1E2D4C] outline-none focus:border-[#1E2D4C] focus:bg-white"
            />
          </div>
          <button
            type="submit"
            className="rounded-xl border border-[#DFD4C2] bg-white px-3.5 py-2 text-xs font-semibold text-[#1E2D4C] hover:bg-[#FAF7F2]"
          >
            Search
          </button>
        </form>

        <div className="flex flex-wrap items-center gap-2">
          {[
            { label: 'All', value: '' },
            { label: 'South Asian', value: 'south_asian' },
            { label: 'Global', value: 'global' },
          ].map((chip) => (
            <button
              key={chip.label}
              type="button"
              onClick={() => setCategory(chip.value)}
              className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                category === chip.value
                  ? 'border-[#1E2D4C] bg-[#1E2D4C] text-white'
                  : 'border-[#EDE6DA] bg-[#FAF7F2] text-[#5C6577] hover:text-[#1E2D4C]'
              }`}
            >
              {chip.label}
            </button>
          ))}

          <select
            aria-label="Filter by season"
            value={season}
            onChange={(e) => setSeason(e.target.value)}
            className="rounded-full border border-[#EDE6DA] bg-[#FAF7F2] px-3 py-1.5 text-xs font-semibold text-[#1E2D4C] outline-none"
          >
            <option value="">All Seasons</option>
            <option value="summer">Summer</option>
            <option value="monsoon">Monsoon</option>
            <option value="winter">Winter</option>
            <option value="all_season">All Season</option>
          </select>
        </div>
      </div>

      {/* Outfits From What I Own Section */}
      {ownOutfits.length > 0 && (
        <section className="space-y-3 rounded-3xl border border-[#B85D3B]/30 bg-[#F6E6DF]/35 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Wand2 className="h-5 w-5 text-[#B85D3B]" />
              <h2 className="text-2xl font-bold text-[#1E2D4C]">
                {anchorName ? `Outfits Styled Around ${anchorName}` : 'Outfits From What I Own'}
              </h2>
            </div>
            {feedbackApplied && (
              <span className="rounded-full bg-[#E5EFEA] px-3 py-1 text-xs font-semibold text-[#264D40]">
                Personalized via feedback
              </span>
            )}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            {ownOutfits.map((outfit) => (
              <OutfitCard key={outfit.id} outfit={outfit} onFeedback={handleFeedback} />
            ))}
          </div>
        </section>
      )}

      {/* Closet Textile & Palette Analytics */}
      {!loading && garments.length > 0 && (
        <ClosetAnalyticsStrip garments={garments} onFilterTerm={(term) => setQuery(term)} />
      )}

      {/* Garment Grid */}
      {loading ? (
        <div className="flex items-center justify-center py-20 text-sm text-[#5C6577]">
          <Loader2 className="mr-2 h-5 w-5 animate-spin text-[#B85D3B]" />
          Loading your wardrobe...
        </div>
      ) : garments.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-[#DFD4C2] bg-white p-12 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#FAF7F2] text-[#B85D3B]">
            <Shirt className="h-6 w-6" />
          </div>
          <h2 className="mt-3 text-2xl font-bold text-[#1E2D4C]">Your wardrobe is empty</h2>
          <p className="mt-1 text-sm text-[#5C6577]">
            Scan garments in Scan Studio and click &ldquo;Save to Wardrobe&rdquo; to build your
            searchable closet.
          </p>
          {onNavigateToScan && (
            <button
              type="button"
              onClick={onNavigateToScan}
              className="mt-4 rounded-xl bg-[#1E2D4C] px-4 py-2 text-xs font-semibold text-white hover:bg-[#2D4068]"
            >
              Go to Scan Studio
            </button>
          )}
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {garments.map((g, idx) => {
            const imgUrl = resolveMediaUrl(g.image_urls.primary);
            return (
              <ScrollRevealSection key={g.id} delayMs={Math.min(idx * 50, 250)} className="h-full">
                <article
                  className="flex h-full flex-col overflow-hidden rounded-2xl border border-[#DFD4C2] bg-white shadow-xs transition hover:border-[#B85D3B]/40"
                >
                <div className="swatch-card m-2.5 h-48 overflow-hidden p-2">
                  {imgUrl ? (
                    <img
                      src={imgUrl}
                      alt={labelize(g.garment_type)}
                      className="h-full w-full rounded-xl object-cover"
                    />
                  ) : (
                    <div className="flex h-full items-center justify-center text-[#5C6577]">
                      <Shirt className="h-10 w-10 opacity-40" />
                    </div>
                  )}
                  <div className="absolute top-3.5 right-3.5">
                    <ConfidenceBadge
                      confidence={g.fabric_confidence}
                      isEstimated={g.is_estimated}
                    />
                  </div>
                </div>

                <div className="flex flex-1 flex-col p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-[11px] font-bold tracking-wider text-[#B85D3B] uppercase">
                        {labelize(g.cultural_category)}
                      </p>
                      <h3 className="font-editorial text-xl font-bold text-[#1E2D4C]">
                        {labelize(g.garment_type)}
                      </h3>
                    </div>
                    <span className="rounded-lg bg-[#FAF7F2] px-2 py-1 font-mono text-xs font-semibold text-[#1E2D4C]">
                      {g.quality_overall_score.toFixed(1)}/5
                    </span>
                  </div>

                  <p className="mt-1 text-xs text-[#5C6577]">
                    {labelize(g.primary_fabric)} · {labelize(g.pattern)} · {labelize(g.formality)}
                  </p>

                  {g.colors.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {g.colors.slice(0, 3).map((c, idx) => (
                        <span
                          key={`${c.hex}-${idx}`}
                          className="inline-flex items-center gap-1 rounded-full border border-[#EDE6DA] bg-[#FAF7F2] px-2 py-0.5 text-[11px] font-medium text-[#1E2D4C]"
                        >
                          <span
                            className="h-2.5 w-2.5 rounded-full border border-black/15"
                            style={{ backgroundColor: c.hex }}
                          />
                          {c.name}
                        </span>
                      ))}
                    </div>
                  )}

                  {g.care_guidance?.washing && (
                    <p className="mt-3 line-clamp-2 rounded-xl bg-[#FAF7F2] px-2.5 py-2 text-[11px] text-[#5C6577]">
                      <span className="font-semibold text-[#3E6B5C]">Care:</span>{' '}
                      {g.care_guidance.washing}
                    </p>
                  )}

                  {editingId === g.id && (
                    <div className="mt-3 space-y-2 rounded-xl border border-[#DFD4C2] bg-[#FAF7F2] p-3 text-xs">
                      <div className="grid grid-cols-2 gap-2">
                        <label className="block">
                          <span className="text-[10px] font-semibold text-[#5C6577] uppercase">Garment</span>
                          <input
                            type="text"
                            maxLength={64}
                            value={editDraft.garment_type}
                            onChange={(e) => setEditDraft((d) => ({ ...d, garment_type: e.target.value }))}
                            className="mt-0.5 w-full rounded-lg border border-[#DFD4C2] bg-white px-2 py-1 text-xs text-[#1E2D4C]"
                          />
                        </label>
                        <label className="block">
                          <span className="text-[10px] font-semibold text-[#5C6577] uppercase">Fabric</span>
                          <input
                            type="text"
                            maxLength={64}
                            value={editDraft.primary_fabric}
                            onChange={(e) => setEditDraft((d) => ({ ...d, primary_fabric: e.target.value }))}
                            className="mt-0.5 w-full rounded-lg border border-[#DFD4C2] bg-white px-2 py-1 text-xs text-[#1E2D4C]"
                          />
                        </label>
                        <label className="block">
                          <span className="text-[10px] font-semibold text-[#5C6577] uppercase">Season</span>
                          <select
                            value={editDraft.season}
                            onChange={(e) => setEditDraft((d) => ({ ...d, season: e.target.value }))}
                            className="mt-0.5 w-full rounded-lg border border-[#DFD4C2] bg-white px-2 py-1 text-xs text-[#1E2D4C]"
                          >
                            <option value="all_season">All Season</option>
                            <option value="summer">Summer</option>
                            <option value="monsoon">Monsoon</option>
                            <option value="winter">Winter</option>
                            <option value="festive">Festive</option>
                          </select>
                        </label>
                        <label className="block">
                          <span className="text-[10px] font-semibold text-[#5C6577] uppercase">Formality</span>
                          <select
                            value={editDraft.formality}
                            onChange={(e) => setEditDraft((d) => ({ ...d, formality: e.target.value }))}
                            className="mt-0.5 w-full rounded-lg border border-[#DFD4C2] bg-white px-2 py-1 text-xs text-[#1E2D4C]"
                          >
                            <option value="casual">Casual</option>
                            <option value="smart_casual">Smart Casual</option>
                            <option value="formal">Formal</option>
                            <option value="festive">Festive</option>
                          </select>
                        </label>
                      </div>
                      <label className="block">
                        <span className="text-[10px] font-semibold text-[#5C6577] uppercase">Notes</span>
                        <input
                          type="text"
                          maxLength={500}
                          value={editDraft.notes}
                          onChange={(e) => setEditDraft((d) => ({ ...d, notes: e.target.value }))}
                          placeholder="Fit, weave, or tailoring notes..."
                          className="mt-0.5 w-full rounded-lg border border-[#DFD4C2] bg-white px-2 py-1 text-xs text-[#1E2D4C]"
                        />
                      </label>
                      <div className="flex items-center justify-end gap-1.5 pt-1">
                        <button
                          type="button"
                          onClick={() => setEditingId(null)}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#DFD4C2] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#5C6577]"
                        >
                          <X className="h-3 w-3" />
                          Cancel
                        </button>
                        <button
                          type="button"
                          disabled={savingEdit}
                          onClick={() => handleSaveEdit(g.id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#1E2D4C] px-2.5 py-1 text-[11px] font-semibold text-white disabled:opacity-50"
                        >
                          <Check className="h-3 w-3" />
                          {savingEdit ? 'Saving...' : 'Save'}
                        </button>
                      </div>
                    </div>
                  )}

                  <div className="mt-auto flex items-center justify-between gap-2 border-t border-[#EDE6DA] pt-3">
                    <button
                      type="button"
                      disabled={outfitsLoading || garments.length < 2}
                      onClick={() => handleGenerateOutfits(g)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-[#FAF7F2] px-3 py-1.5 text-xs font-semibold text-[#1E2D4C] transition hover:bg-[#1E2D4C] hover:text-white disabled:opacity-45"
                    >
                      <Wand2 className="h-3.5 w-3.5" />
                      <span>Style With This</span>
                    </button>

                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => (editingId === g.id ? setEditingId(null) : startEdit(g))}
                        title="Correct garment & fabric tags"
                        className="rounded-lg p-1.5 text-[#5C6577] transition hover:bg-[#FAF7F2] hover:text-[#1E2D4C]"
                      >
                        <Pencil className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRemove(g.id)}
                        title="Remove from wardrobe"
                        className="rounded-lg p-1.5 text-[#5C6577] transition hover:bg-red-50 hover:text-red-700"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                </div>
              </article>
              </ScrollRevealSection>
            );
          })}
        </div>
      )}
    </div>
  );
}
