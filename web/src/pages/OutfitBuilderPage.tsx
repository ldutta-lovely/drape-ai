import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Layers, Loader2, Shirt, Sparkles } from 'lucide-react';
import { OutfitCard } from '../components/OutfitCard';
import { useToast } from '../components/Toast';
import { useAuth } from '../context/AuthContext';
import { drapeApi, DrapeApiError, resolveMediaUrl } from '../lib/api';
import { labelize } from '../lib/format';
import type { FeedbackAction, OutfitResponse, WardrobeGarmentResponse } from '../types/api';

export function OutfitBuilderPage() {
  const { token } = useAuth();
  const { pushToast } = useToast();

  const [garments, setGarments] = useState<WardrobeGarmentResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [title, setTitle] = useState('');
  const [occasion, setOccasion] = useState('smart_casual');
  const [season, setSeason] = useState('summer');
  const [weather, setWeather] = useState('');
  const [building, setBuilding] = useState(false);
  const [builtOutfit, setBuiltOutfit] = useState<OutfitResponse | null>(null);

  const loadGarments = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      const res = await drapeApi.listWardrobeGarments(token, { limit: 100 });
      setGarments(res.items);
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Unable to load wardrobe items.';
      pushToast(msg, 'error');
    } finally {
      setLoading(false);
    }
  }, [token, pushToast]);

  useEffect(() => {
    loadGarments();
  }, [loadGarments]);

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => {
      if (prev.includes(id)) {
        return prev.filter((item) => item !== id);
      }
      if (prev.length >= 6) {
        pushToast('You can combine up to 6 garments in one custom outfit.', 'info');
        return prev;
      }
      return [...prev, id];
    });
  };

  const handleBuild = async () => {
    if (!token || selectedIds.length < 2) return;
    setBuilding(true);
    try {
      const res = await drapeApi.buildOutfit(token, {
        garment_ids: selectedIds,
        title: title.trim() || undefined,
        occasion,
        season,
        weather: weather.trim() || undefined,
      });
      setBuiltOutfit(res);
      pushToast('Custom outfit scored and saved!', 'success');
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Failed to build outfit.';
      pushToast(msg, 'error');
    } finally {
      setBuilding(false);
    }
  };

  const handleFeedback = async (outfitId: string, action: FeedbackAction) => {
    if (!token) return;
    try {
      await drapeApi.submitOutfitFeedback(token, outfitId, action);
      pushToast(`Saved "${action}" feedback.`, 'success');
    } catch (err) {
      const msg = err instanceof DrapeApiError ? err.message : 'Could not save feedback.';
      pushToast(msg, 'error');
    }
  };

  const selectedGarments = garments.filter((g) => selectedIds.includes(g.id));

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      {/* Left: Selection Grid */}
      <div className="space-y-4 lg:col-span-7">
        <div className="rounded-3xl border border-[#DFD4C2] bg-white p-6 shadow-xs">
          <p className="text-xs font-semibold tracking-widest text-[#B85D3B] uppercase">
            5-Axis Compatibility Lab
          </p>
          <h1 className="mt-1 text-3xl font-bold text-[#1E2D4C]">Interactive Outfit Builder</h1>
          <p className="mt-1 text-sm text-[#5C6577]">
            Pick 2 to 6 garments from your wardrobe to score color harmony, texture contrast,
            silhouette proportion, formality, and seasonal fit.
          </p>
        </div>

        {loading ? (
          <div className="flex items-center justify-center rounded-3xl border border-[#EDE6DA] bg-white py-16 text-sm text-[#5C6577]">
            <Loader2 className="mr-2 h-5 w-5 animate-spin text-[#B85D3B]" />
            Loading wardrobe pieces...
          </div>
        ) : garments.length < 2 ? (
          <div className="rounded-3xl border border-dashed border-[#DFD4C2] bg-white p-10 text-center">
            <Layers className="mx-auto h-8 w-8 text-[#B85D3B]" />
            <h2 className="mt-3 text-2xl font-bold text-[#1E2D4C]">
              Save at least 2 garments first
            </h2>
            <p className="mt-1 text-sm text-[#5C6577]">
              Scan garments in Scan Studio and save them to your wardrobe to unlock mixing &amp;
              matching here.
            </p>
          </div>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {garments.map((g) => {
              const selected = selectedIds.includes(g.id);
              const imgUrl = resolveMediaUrl(g.image_urls.primary);
              const primaryColor = g.colors[0];

              return (
                <button
                  key={g.id}
                  type="button"
                  onClick={() => toggleSelect(g.id)}
                  className={`flex items-center gap-3.5 rounded-2xl border p-3 text-left transition ${
                    selected
                      ? 'border-[#1E2D4C] bg-[#FAF7F2] ring-2 ring-[#1E2D4C]'
                      : 'border-[#EDE6DA] bg-white hover:border-[#B85D3B]/40'
                  }`}
                >
                  {imgUrl ? (
                    <img
                      src={imgUrl}
                      alt={labelize(g.garment_type)}
                      className="h-16 w-16 shrink-0 rounded-xl bg-[#FAF7F2] object-cover"
                    />
                  ) : (
                    <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-xl bg-[#FAF7F2] text-[#5C6577]">
                      <Shirt className="h-5 w-5" />
                    </div>
                  )}

                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <p className="truncate text-sm font-bold text-[#1E2D4C]">
                        {labelize(g.garment_type)}
                      </p>
                      {selected && <CheckCircle2 className="h-4 w-4 shrink-0 text-[#1E2D4C]" />}
                    </div>
                    <p className="mt-0.5 truncate text-xs text-[#5C6577]">
                      {primaryColor ? `${primaryColor.name} · ` : ''}
                      {labelize(g.primary_fabric)}
                    </p>
                    <p className="mt-0.5 text-[11px] text-[#5C6577]">
                      {labelize(g.formality)} · {labelize(g.season)}
                    </p>
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Right: Context & Result */}
      <div className="space-y-5 lg:col-span-5">
        <div className="rounded-3xl border border-[#DFD4C2] bg-white p-6 shadow-xs">
          <h2 className="text-2xl font-bold text-[#1E2D4C]">
            Selected Pieces ({selectedIds.length}/6)
          </h2>

          {selectedGarments.length > 0 ? (
            <div className="mt-3 flex flex-wrap gap-2">
              {selectedGarments.map((g) => (
                <span
                  key={g.id}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#DFD4C2] bg-[#FAF7F2] px-3 py-1 text-xs font-semibold text-[#1E2D4C]"
                >
                  {labelize(g.garment_type)}
                  <button
                    type="button"
                    onClick={() => toggleSelect(g.id)}
                    className="ml-1 text-[#5C6577] hover:text-red-700"
                    aria-label={`Remove ${g.garment_type}`}
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>
          ) : (
            <p className="mt-2 text-xs text-[#5C6577]">
              Tap garments on the left to assemble a combination.
            </p>
          )}

          <div className="mt-5 space-y-3">
            <div>
              <label htmlFor="builder-title" className="block text-xs font-semibold text-[#1E2D4C]">
                Outfit Title (optional)
              </label>
              <input
                id="builder-title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Monsoon Linen Brunch"
                className="mt-1 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#1E2D4C] outline-none focus:border-[#1E2D4C] focus:bg-white"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="builder-occasion"
                  className="block text-xs font-semibold text-[#1E2D4C]"
                >
                  Occasion
                </label>
                <select
                  id="builder-occasion"
                  value={occasion}
                  onChange={(e) => setOccasion(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#1E2D4C] outline-none focus:border-[#1E2D4C] focus:bg-white"
                >
                  <option value="casual">Casual</option>
                  <option value="smart_casual">Smart Casual</option>
                  <option value="business_formal">Business Formal</option>
                  <option value="festive">Festive</option>
                  <option value="wedding">Wedding</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="builder-season"
                  className="block text-xs font-semibold text-[#1E2D4C]"
                >
                  Season
                </label>
                <select
                  id="builder-season"
                  value={season}
                  onChange={(e) => setSeason(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#1E2D4C] outline-none focus:border-[#1E2D4C] focus:bg-white"
                >
                  <option value="summer">Summer</option>
                  <option value="monsoon">Monsoon</option>
                  <option value="winter">Winter</option>
                  <option value="all_season">All Season</option>
                </select>
              </div>
            </div>

            <div>
              <label
                htmlFor="builder-weather"
                className="block text-xs font-semibold text-[#1E2D4C]"
              >
                Weather (optional)
              </label>
              <input
                id="builder-weather"
                type="text"
                value={weather}
                onChange={(e) => setWeather(e.target.value)}
                placeholder="e.g., breezy 26C"
                className="mt-1 w-full rounded-xl border border-[#DFD4C2] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#1E2D4C] outline-none focus:border-[#1E2D4C] focus:bg-white"
              />
            </div>

            <button
              type="button"
              disabled={selectedIds.length < 2 || building}
              onClick={handleBuild}
              className="mt-2 flex w-full items-center justify-center gap-2 rounded-xl bg-[#1E2D4C] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[#2D4068] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {building ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4 text-[#E8A98E]" />
              )}
              <span>
                {selectedIds.length < 2
                  ? `Select at least 2 garments (${selectedIds.length}/2)`
                  : `Score & Build Outfit (${selectedIds.length})`}
              </span>
            </button>
          </div>
        </div>

        {builtOutfit && <OutfitCard outfit={builtOutfit} onFeedback={handleFeedback} />}
      </div>
    </div>
  );
}

