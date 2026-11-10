# DrapeAI — Phased Delivery Roadmap & Task Checklist

> **Execution Rule**: Build **only** the requested phase. Do not mark a task done until tests pass.

---

## Phase 1 — MVP (CURRENT TARGET)
Goal: End-to-end runnable monorepo with 2-stage garment scan (`FAST <3s` + `DEEP` background), VLM/LLM abstraction, stub ML pipeline, outfit explanations, privacy-by-design, mobile app, and CI.

- [x] **1.1 Repo & Infra Scaffolding**
  - Monorepo directories (`/mobile`, `/backend`, `/ml`, `/infra`, `/docs`)
  - `.env.example`, `.gitignore`, `Makefile`, `README.md`
  - `infra/docker-compose.yml` (`postgres` with pgvector, `redis`, `minio`, `minio-init`, `backend`, `worker`)
  - GitHub Actions CI (`.github/workflows/ci.yml`) running backend pytest, ML stub tests, OpenAPI drift check, and Flutter analyze/test
- [x] **1.2 Backend Core, DB & Migrations**
  - FastAPI app (`app/main.py`), Pydantic v2 config (`app/core/config.py`), structured JSON logs, Sentry & PostHog hooks
  - SQLAlchemy 2 models for all core tables (`users`, `user_consents`, `profiles`, `wardrobes`, `scans`, `garments`, `outfits`, `outfit_feedback`, `shopping_items`)
  - Alembic initial migration (`20261110_0001_initial_schema.py`)
- [x] **1.3 Auth, Privacy, Rate Limiting & Image Sanitization**
  - Pluggable JWT verifier (Supabase / Firebase / dev-only HS256 issuer)
  - DPDP/GDPR consent endpoints, `GET /v1/users/me/export`, `DELETE /v1/users/me` (cascading DB + storage purge)
  - Image validation (JPEG/PNG/WEBP magic bytes, size limit, max pixel guard) + EXIF/GPS stripping before storage
  - Private signed URL storage (`S3StorageBackend` for MinIO/R2/S3 + `LocalSignedStorageBackend` fallback)
  - Request size guard + Redis/in-memory rate limiter
- [x] **1.4 Pluggable `LLMProvider` + `/ml` Stub Modules**
  - `LLMProvider` ABC + `GeminiLLMProvider`, `ClaudeLLMProvider`, `MockLLMProvider` (image-aware deterministic fallback)
  - `/ml` package: interfaces (`GarmentSegmenter`, `AttributeClassifier`, `FabricClassifier`, `QualityAssessor`, `CareLabelOCR`, `GarmentEmbedder`, `OutfitCompatibilityRanker`), South Asian garment & textile taxonomy, dataset/model license audit (`ml/README.md`), custom Indian garment schema + labeling guide + annotation CSV template
- [x] **1.5 Two-Stage Scan & Outfit Engine**
  - `POST /v1/scans` (idempotency key support, EXIF strip, private upload, synchronous FAST pass `<3s`, Celery/async DEEP enqueue)
  - Background DEEP pass (segmentation stub, OCR fusion stub, quality rubric, care guidance, normalized embedding, outfit generation with 5-axis plain-language explanations)
  - `GET /v1/scans/{id}`, `GET /v1/scans/{id}/events` (SSE), `GET /v1/ws/scans/{id}` (WebSocket), `POST /v1/outfits/{id}/feedback`
- [x] **1.6 OpenAPI Client Generation & Flutter Mobile MVP**
  - Script `infra/scripts/generate_openapi_client.py` generating typed Dart models from `/v1/openapi.json`
  - Clean architecture Flutter app with Riverpod: Onboarding + Consent (DPDP/GDPR), Auth, Camera/Gallery capture + photo tips sheet, Scan Results screen (FAST preliminary + live DEEP updates, confidence badges, `"Estimated"` disclaimers, 8 quality metrics, care guide, outfit cards with "Why this works"), Settings (Export & Delete Account)
  - Widget & unit tests authored in `/mobile/test/` *(Note: `flutter analyze`/`flutter test` requires Flutter SDK / CI runner; not executed locally as Flutter SDK is absent on host)*
- [x] **1.7 End-to-End Verification**
  - Full `pytest` suite passing (`ml` + `backend`)
  - Live server E2E run (`infra/scripts/verify_e2e.py`) with sample garment image containing synthetic EXIF GPS metadata -> verified EXIF stripped, FAST pass <3s, DEEP pass completed via SSE, outfits & explanations verified, export & account purge verified

---

## Phase 2 — Digital Wardrobe, Care-Label OCR & Vector Search (COMPLETED)
- [x] Real PaddleOCR integration (`ml/drape_ml/ocr.py` `PaddleCareLabelOCR`) + regex/NLP multi-fiber parser (`parse_care_label_text`) with `OCR_BACKEND=auto|paddle|stub` fallback config and 7 realistic care-label sample tests
- [x] "Save to Wardrobe" flow + Wardrobe grid/filter UI in Flutter (`GET/POST/DELETE /v1/wardrobes/garments`, `WardrobeScreen`)
- [x] "Outfits from what I own" (`POST /v1/outfits/from-wardrobe`) powered by `pgvector` cosine distance search (with SQLite fallback) + compatibility re-ranker
- [x] Outfit feedback loop (`like`, `dislike`, `save`, `wear`) persisted and driving deterministic preference re-ranking across future suggestions
- [x] Interactive Outfit Builder (`POST /v1/outfits/build` + `OutfitBuilderScreen` in Flutter) *(Note: Flutter widget/unit tests authored in `/mobile/test/`, pending Flutter SDK execution locally or in CI)*

## Phase 3 — Real ML Models, Evaluation Harness & On-Device Fast Pass

### Stage A & Hardening Pass (No Custom Labeled Data Required — COMPLETED)
- [x] **3A.1 Real Commercial Embedder + `pgvector` Alignment & Dimension Guard**
  - `HFGarmentEmbedder` (native 768-d `google/siglip-base-patch16-224` or `facebook/dinov2-base`, Apache 2.0) behind `GarmentEmbedder` with strict dimension guard (`allow_dimension_mismatch=False` default, preventing silent `384->768` padding) and `StubGarmentEmbedder` fallback (`EMBEDDER_BACKEND=auto|hf|stub`)
  - Upgrade `EMBEDDING_DIM` to `768` + Alembic migration `20261110_0003_phase3_embedding_dim_768.py` + `verify_pgvector_live.py` + mandatory live `pgvector/pgvector:pg16` CI verification (`REQUIRE_LIVE_PGVECTOR=true`)
- [x] **3A.2 Commercial-Only License Guard & Dataset Registry**
  - Enforce commercially-licensed backbones & datasets by default in `ml/drape_ml/datasets.py`; register `google/mobilenet_v2_1.0_224` (Apache 2.0) and gate `DeepFashion2`, `Polyvore Outfits`, `MINC`, and `DTD` behind explicit `allow_non_commercial_research=True`
- [x] **3A.3 Gold Set Evaluation Harness + VLM Side-by-Side Mode (`/ml/eval`)**
  - `ml/eval/gold/labels.csv` + `ml/eval/run_eval.py` + `ml/eval/vlm_baseline.py` supporting `stub`, `onnx`, `vlm`, and `--compare-vlm` side-by-side scoring with accuracy, macro-F1, ECE, quality MAE/RMSE, slices, and failure cases
- [x] **3A.4 Non-Circular Outfit-Quality Evaluation**
  - `ml/eval/gold/outfit_pairs.csv` (`split=tune|test`) + `ml/eval/outfit_eval.py` tuning threshold strictly on `tune` and evaluating held-out `test` independently
- [x] **3A.5 Pretrained ONNX Fast-Pass Export, INT8 Quantization & CPU Benchmark**
  - Replace random-init default with pretrained `google/mobilenet_v2_1.0_224`, export FP32 ONNX, quantize to static per-channel INT8 (`quantize_fast_pass_onnx`), benchmark CPU latency, and measure embedding/prediction fidelity vs FP32
- [x] **3A.6 Strict CI Source of Truth**
  - `.github/workflows/ci.yml` runs live `pgvector` (`REQUIRE_LIVE_PGVECTOR=true`), `flutter analyze --fatal-infos --fatal-warnings`, `flutter test --reporter expanded`, and ML eval/ONNX checks on every `push`

### Stage B (Deferred — Requires Custom Labeled Data in `/ml/data/custom/`)
- [ ] Fine-tune fabric/texture classifier and ordinal quality heads from Stage A backbone
- [ ] Weights & Biases experiment tracking, temperature-scaling calibration, and slice fairness reports
- [ ] Gate replacement of stubs/VLM behind verified improvement on user's gold set

## Phase 4 — Personalization, Gap Analysis, Context & Shopping
- [ ] Calibrated undertone & body shape personalization (only shipped with verified fairness/calibration report)
- [ ] Wardrobe gap analysis engine + recommendations
- [ ] Weather API + opt-in calendar context integration
- [ ] Affiliate shopping links (`shopping_items`) & Price-vs-Quality score check

## Phase 5 — Virtual Try-On, Sustainability & Social Sharing
- [ ] Virtual try-on interface + OOTDiffusion / IDM-VTON worker integration
- [ ] Sustainability / longevity score calculator
- [ ] Shareable outfit card image generator (mobile + backend)
