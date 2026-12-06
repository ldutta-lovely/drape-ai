# DrapeAI ML Package (`/ml`)

This package defines:
1. **Pluggable ML Interfaces** (`drape_ml.interfaces`) for segmentation, garment attributes, fabric/texture estimation, ordinal quality scoring, care-label OCR, visual embeddings, and outfit compatibility re-ranking.
2. **Phase 1 Deterministic Stubs** (`drape_ml.stubs`) so the backend and mobile client run end-to-end before trained weights are plugged in (Phase 3).
3. **South Asian & Global Taxonomy** (`drape_ml.taxonomy`) covering global and Indian/South Asian silhouettes and handloom textiles.
4. **Custom Dataset Schema & Labeling Guide** (`datasets/`) for collecting and annotating Indian garments & textile quality rubrics.

---

## License Audit — Datasets & Pretrained Models

> **CRITICAL COMPLIANCE RULE**: Datasets or weights flagged **NON-COMMERCIAL** must **never** be used to train models shipped in a commercial product without explicit commercial licensing or replacement with permissive/proprietary data.

### Datasets
| Dataset | Intended Use | License Status | Commercial Use Allowed? | Action / Mitigation |
| :--- | :--- | :--- | :--- | :--- |
| **DeepFashion2** | Garment detection, category & landmark pre-research | **Non-commercial research only** (custom academic agreement) | **NO — FLAGGED NON-COMMERCIAL** | Use only for internal academic benchmarking; replace with permissive or proprietary labeled data before commercial Phase 3 weights ship. |
| **Polyvore Outfits** | Outfit compatibility research baselines | **Non-commercial / scraped e-commerce terms** | **NO — FLAGGED NON-COMMERCIAL** | Do not redistribute images or ship weights trained directly on copyrighted product photos without legal clearance; use synthetic/licensed catalog + user opt-in/custom dataset. |
| **DTD (Describable Textures Dataset)** | Texture attribute pretraining (woven, striped, pleated, polka) | Research-oriented / Creative Commons Attribution-style academic terms (check source image copyrights) | **CAUTION — Verify source image rights** | Safe for evaluation & research probes; audit commercial suitability before shipping derived weights. |
| **MINC (Materials in Context)** | Material recognition (cotton, silk, wool, leather) | **Non-commercial research / OpenSurfaces academic terms** | **NO — FLAGGED NON-COMMERCIAL** | Benchmark only; replace with custom fabric macro photography for production fabric classifier. |
| **Custom Indian Garment & Quality Dataset** | Core silhouettes (`saree`, `kurta`, `lehenga`, `salwar`, `dhoti`), handlooms (`khadi`, `jamdani`, `banarasi`, `tussar`, `muslin`, `murshidabad_silk`), quality rubric | **Proprietary / First-Party** | **YES** (when collected with model/photographer releases) | See `datasets/CUSTOM_INDIAN_GARMENT_SCHEMA.md` & `datasets/labeling_guide.md`. |

### Pretrained Backbones & OCR
| Model / Library | Role | License | Commercial Use Allowed? | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **OpenCLIP (ViT-B/16, ViT-L/14)** | Garment & outfit embeddings | MIT License (code); verify specific checkpoint data card (e.g., DataComp / LAION) | **YES (code MIT)** — audit checkpoint | Prefer OpenCLIP checkpoints trained on audited/permissive corpora or Google SigLIP (Apache 2.0). |
| **SigLIP** | Vision-language garment & fabric backbone | **Apache 2.0** | **YES** | Preferred commercially clean backbone. |
| **DINOv2** | Self-supervised texture & weave features | **Apache 2.0** | **YES** | Strong fine-grained texture representation without text bias. |
| **SAM 2 (Segment Anything 2)** | Garment foreground segmentation | **Apache 2.0** | **YES** | Safe for commercial pipeline; export lightweight distillation or MobileSAM for edge. |
| **Ultralytics YOLO (AGPL-3.0)** | Fast garment bounding box detector | **AGPL-3.0** (unless commercial Ultralytics license purchased) | **CAUTION — Copyleft AGPL-3.0** | Flagged! Either obtain commercial license, isolate per AGPL terms, or use Apache-2.0 **RT-DETR / YOLOX / RF-DETR**. |
| **PaddleOCR** | Care-label text extraction | **Apache 2.0** | **YES** | Clean commercial license for Phase 2 care-label OCR. |
| **OOTDiffusion / IDM-VTON** | Phase 5 virtual try-on | Check repo & underlying SDXL / VITON-HD weights (**VITON-HD is Non-Commercial**) | **NO / CAUTION** | Flagged for Phase 5: requires commercial license check or commercially cleared VTON backbone before production release. |

---

## Roadmap in `/ml`
- **Phase 1**: Interfaces, taxonomy, deterministic stubs, license audit, custom dataset annotation schema.
- **Phase 2**: `PaddleCareLabelOCR` + multi-fiber regex/NLP parser (`drape_ml.ocr`).
- **Phase 3 — Stage A & Hardening (Current)**:
  - Real `HFGarmentEmbedder` (`google/siglip-base-patch16-224` or `facebook/dinov2-base` native 768-d, Apache-2.0) with strict dimension-alignment guard (`allow_dimension_mismatch=False` by default) and `StubGarmentEmbedder` fallback (`EMBEDDER_BACKEND=auto|hf|stub`)
  - Commercial-only default license registry (`drape_ml.datasets`), registering `google/mobilenet_v2_1.0_224` (Apache-2.0) and gating `deepfashion2`, `polyvore_outfits`, `minc`, and `dtd` behind explicit `DRAPEAI_ALLOW_NON_COMMERCIAL_RESEARCH=true`
  - Gold-set evaluation harness (`python -m eval.run_eval`) supporting `stub`, `onnx`, `vlm`, and `--compare-vlm` (real `LLMProvider` side-by-side comparison)
  - Non-circular outfit-quality evaluation (`python -m eval.outfit_eval`) tuning threshold strictly on `tune` split and reporting `test` split independently
  - Pretrained `google/mobilenet_v2_1.0_224` fast-pass ONNX export, static per-channel INT8 quantization, and CPU latency/accuracy-impact benchmark (`python -m eval.benchmark_onnx`)
- **Phase 3 — Stage B (Training Scaffold Ready; Custom Weights Awaiting `/ml/data/custom/`)**:
  - `ml/train/` scaffold (`python -m train.run_train`) implementing `CUSTOM_INDIAN_GARMENT_SCHEMA.md` loading, leakage-free grouped stratified splitting, smoothed class-imbalance weighting, two-stage `FastPassMultiHeadNet` fine-tuning with optional W&B logging, per-head temperature scaling (`calibration.json`), slice-fairness parity checks (`lighting_condition`, `garment_region`, `monk_skin_tone_bin`, `cultural_category`), promotion gating, and calibrated FP32/INT8 ONNX export.
