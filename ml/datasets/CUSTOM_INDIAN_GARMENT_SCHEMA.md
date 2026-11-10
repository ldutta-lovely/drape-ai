# Custom Indian & South Asian Garment & Quality Dataset Schema

This schema defines the proprietary dataset for Phase 3 fine-tuning across South Asian silhouettes, handloom weaves, and textile quality rubrics.

## 1. Capture Protocol (Per Item)
Each sample item (`item_id`) should include up to 3 standardized views:
1. `primary_image_path`: Full garment laid flat on neutral background or worn in diffuse daylight.
2. `macro_image_path` (strongly recommended): Close-up (`10–15 cm`) focusing on weave intersection, zari/embroidery work, and seam stitching.
3. `label_image_path` (optional): Clear flat photo of fiber composition / handloom mark / GI tag / care label.

## 2. Fairness & Diversity Slice Columns (Required)
To evaluate calibration and accuracy across demographic & environmental conditions:
- `lighting_condition`: `daylight_diffuse | indoor_warm | indoor_cool | harsh_sun | low_light`
- `background_type`: `neutral_flat | textured_surface | worn_indoor | worn_outdoor`
- `monk_skin_tone_bin`: `na_flat_lay | mst_1_3 | mst_4_6 | mst_7_10` (recorded only when worn by consenting models)
- `garment_region`: `pan_india | bengal | banaras | tamil_nadu | gujarat | rajasthan | kashmir | global`

## 3. Core Labels
- `garment_type`: See `drape_ml.taxonomy.GARMENT_TYPES` (`saree`, `kurta`, `lehenga`, `salwar`, `dhoti`, `dupatta`, `blouse`, `sherwani`, `churidar`, `anarkali`, etc.)
- `primary_fabric`: See `drape_ml.taxonomy.FABRIC_TYPES` (`khadi`, `muslin`, `tussar`, `murshidabad_silk`, `handloom`, `banarasi`, `jamdani`, `chanderi`, `kanjeevaram`, `cotton`, `silk`, etc.)
- `secondary_fabric` & `fiber_blend_json`: e.g. `{"silk": 70, "cotton": 30}`
- `craft_technique`: `handloom | powerloom | jamdani_extra_weft | banarasi_kadwa | ikat | block_print | chikankari | kantha | plain`
- `pattern`, `formality`, `season`

## 4. Ordinal Quality Rubric (1–5 Scale)
Each axis rated independently by 2 trained textile annotators (resolve disagreements > 1 point by senior weaver/QC review):
- `weave_density_score` (`1`=loose/sleazy, `5`=tight uniform high-count weave)
- `pilling_score` (`1`=heavy pilling/fuzz, `5`=clean crisp surface)
- `stitching_score` (`1`=uneven/puckered seams, `5`=tight uniform SPI & reinforced finishing)
- `drape_score` (`1`=stiff/papery unless starched, `5`=balanced fluid fall)
- `sheen_score` (`1`=dull/chalky, `5`=clean natural luster without plastic glare)
- `wrinkle_tendency_score` (`1`=severe permanent creasing, `5`=high crease recovery)
- `durability_score` (`1`=fragile single-season, `5`=heirloom-grade longevity)
- `expected_wash_life_score` (`1`=<10 washes, `5`=100+ proper care cycles)
