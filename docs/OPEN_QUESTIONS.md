# DrapeAI — Open Questions, Environment Notes & Blockers

## 1. Local Environment Tooling Notes (Phase 1 & Phase 2)
- **Docker / Docker Compose**: Not installed on the current Windows host (`docker` binary unavailable). `infra/docker-compose.yml` and `backend/Dockerfile` are authored and updated for Phase 2 (`OCR_BACKEND`), while end-to-end verification uses the local Python 3.12 runtime with SQLite + `local` signed storage + `local_async` background task execution.
- **Flutter SDK**: Not installed on the current Windows host (`flutter` / `dart` unavailable). The `/mobile` Flutter clean-architecture app (including Phase 2 Wardrobe Grid & Outfit Builder screens) and `flutter_test` suite are authored completely and checked in CI (`.github/workflows/ci.yml`), but `flutter analyze` and `flutter test` require running on a machine with Flutter 3.24+ or in GitHub Actions CI.
- **PaddleOCR / PaddlePaddle Native Runtime**: `PaddleCareLabelOCR` in `/ml/drape_ml/ocr.py` is implemented against `paddleocr` (`[ocr]` extra in `ml/pyproject.toml` and `backend/Dockerfile`). Because `paddlepaddle` + OCR weights (~500+ MB) are not installed in the lightweight local `.venv`, `OCR_BACKEND=auto` defaults cleanly to `StubCareLabelOCR` when `paddleocr` is absent, while `parse_care_label_text` and `PaddleCareLabelOCR` extraction logic are unit-tested with injected OCR engine mocks and 6+ realistic multi-fiber care-label samples.
- **GNU Make**: Not installed natively on Windows host; `Makefile` is provided for macOS/Linux/WSL/Git Bash, alongside direct PowerShell commands documented in `README.md`.

## 2. Missing Secrets / External Services (Defaulted to Safe Dev Fallbacks)
- `GEMINI_API_KEY` / `ANTHROPIC_API_KEY`: Not set in environment. Phase 1 defaults to `LLM_PROVIDER=mock` (an image-aware deterministic VLM mock that inspects color/texture/aspect ratio via Pillow/NumPy) so the full scan flow works without paid keys. Set `LLM_PROVIDER=gemini` + `GEMINI_API_KEY` (or `claude` + `ANTHROPIC_API_KEY`) to enable live VLM inference.
- `SUPABASE_JWT_SECRET` / `FIREBASE_PROJECT_ID`: Not configured yet. Phase 1 includes full Supabase/Firebase JWT verification code plus a strictly dev-only `POST /v1/auth/dev-token` endpoint gated by `ENVIRONMENT=development` and `ALLOW_DEV_AUTH=true`.
- `SENTRY_DSN` & `POSTHOG_API_KEY`: Optional observability hooks are wired and no-op safely when unset.

## 3. Decisions & Assets Needed Before Next Phases
1. **Auth Provider Choice (Before Production / Phase 2)**: Confirm whether production auth will standardize on **Supabase Auth** or **Firebase Auth** so we can disable dev tokens and configure JWKS/project credentials.
2. **Primary VLM Provider (Before Live Staging)**: Confirm `gemini` (e.g., `gemini-2.5-flash` for FAST + `gemini-2.5-pro` for DEEP) vs `claude` (`claude-haiku` + `claude-sonnet`) and budget limits.
3. **Dataset Licensing (Before Phase 3 Commercial Launch)**:
   - **DeepFashion2** and **Polyvore Outfits** carry **non-commercial research-only** licenses. Commercial use requires acquiring commercial licenses or replacing them with permissively licensed / proprietary datasets.
   - **Custom Indian Garment & Quality Dataset**: User will collect & label images using `/ml/datasets/CUSTOM_INDIAN_GARMENT_SCHEMA.md` and `annotation_template.csv` before Phase 3 training.
4. **Undertone Calibration Protocol (Before Phase 4)**: Need curated lighting-controlled reference dataset across Monk Skin Tone (MST) scale 1–10 before enabling undertone personalization.
