# DrapeAI Gold Evaluation Set (`/ml/eval/gold`)

Replace the dummy rows in `labels.csv` and `outfit_pairs.csv` with your real hold-out test items to measure model accuracy, calibration (ECE), fairness slices, and outfit-ranker alignment.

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
- `notes`: Optional notes (leave empty during blind visual eval so stubs/VLMs aren't hinted)

## 2. `outfit_pairs.csv` Columns
- `pair_id`, `anchor_*`, `candidate_*`, `occasion`, `base_color_harmony`, `base_silhouette_fit`, `human_rating` (`good` or `bad`), `notes`

## Running Evaluations
```bash
python -m eval.run_eval --gold-dir ml/eval/gold
python -m eval.outfit_eval --pairs-csv ml/eval/gold/outfit_pairs.csv
```
