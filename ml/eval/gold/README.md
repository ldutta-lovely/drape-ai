# DrapeAI Gold Evaluation Set (`/ml/eval/gold`)

Replace the dummy rows in `labels.csv` and sample JPEGs in `images/` with real hold-out garment photos before Stage B gating.

> **Important Note on Sample Placeholders**: Currently `images/sample_*.jpg` are synthetic solid-color rectangles used for pipeline smoke tests. Placing real garment photos (with real weave texture and silhouette variation across categories) activates semantic similarity discrimination assertions in `ml/tests/test_embedder_and_licenses.py`.

## 1. `labels.csv` Columns
- `item_id`: Unique sample ID
- `image_path`: Path relative to `/ml/eval/gold/` (e.g., `images/my_kurta.jpg`)
- `garment_type`: Canonical taxonomy value (`saree`, `kurta`, `lehenga`, `shirt`, `jeans`, ...)
- `cultural_category`: `south_asian` or `global`
- `fabric`: Canonical fabric/textile (`khadi`, `jamdani`, `banarasi`, `tussar`, `cotton`, `denim`, ...)
- `quality_rating`: Human quality rating on `1.0–5.0` scale
- `lighting_condition`: `daylight_diffuse | indoor_warm | indoor_cool | harsh_sun | low_light`
- `garment_region`: e.g., `gujarat`, `banaras`, `bengal`, `global`
- `monk_skin_tone_bin`: `na_flat_lay | mst_1_3 | mst_4_6 | mst_7_10`
- `notes`: Optional notes (ignored by blind evaluation by default)

## 2. `outfit_pairs.csv` Columns (Non-Circular Tune / Test Split)
- `pair_id`, `split` (`tune` or `test`), `anchor_*`, `candidate_*`, `occasion`, `base_color_harmony`, `base_silhouette_fit`, `human_rating` (`good` or `bad`), `notes`
- Thresholds are optimized **strictly on `split=tune`** and evaluated independently on **`split=test`**.

## Running Evaluations
```bash
# Stub baseline vs real VLM baseline side-by-side (uses GEMINI_API_KEY / ANTHROPIC_API_KEY from env)
python -m eval.run_eval --gold-dir ml/eval/gold --compare-vlm --vlm-provider gemini

# Non-circular outfit ranker eval
python -m eval.outfit_eval --pairs-csv ml/eval/gold/outfit_pairs.csv
```
