# DrapeAI

Mobile-first garment identification, estimated fabric & quality intelligence, care guidance, and explainable outfit combinations — with first-class support for Indian & South Asian garments and textiles.

> **Honesty Note**: Visual fabric and quality predictions include confidence scores and are presented as **estimated** guidance, never lab-grade composition tests.

## Monorepo Structure
- `/backend` — Python 3.11+ FastAPI REST + SSE/WebSocket API, SQLAlchemy 2 + Alembic, Celery worker, pluggable `LLMProvider`, private S3/MinIO storage, DPDP/GDPR compliance
- `/ml` — ML interfaces, deterministic stubs, South Asian garment/textile taxonomy, dataset license audit, and custom Indian garment labeling schema
- `/web` — React + TypeScript + Vite + Tailwind CSS web studio (two-stage FAST + DEEP scan streaming, digital wardrobe, 5-axis outfit builder, DPDP/GDPR privacy controls)
- `/mobile` — Flutter clean-architecture mobile app (Riverpod, OpenAPI-generated models, camera/gallery capture with photo tips, live FAST + DEEP results, privacy settings)
- `/infra` — `docker-compose.yml` (`pgvector/pgvector:pg16`, Redis, MinIO, FastAPI, Celery worker), DB init, OpenAPI client generator, and E2E verification script
- `/docs` — Architecture, folder tree, API spec, DB schema, roadmap, and open questions

## Quickstart (Docker — Recommended)
```bash
cp .env.example .env
make dev
```
- API Docs: `http://localhost:8000/v1/docs`
- OpenAPI JSON: `http://localhost:8000/v1/openapi.json`
- MinIO Console: `http://localhost:9001`

To enable live VLM predictions, set in `.env`:
- `LLM_PROVIDER=gemini` and `GEMINI_API_KEY=...`, **or**
- `LLM_PROVIDER=claude` and `ANTHROPIC_API_KEY=...`

Without an API key, `LLM_PROVIDER=mock` uses an image-aware deterministic mock provider so the entire end-to-end flow works offline.

## Quickstart (Standalone Local / Windows without Docker)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ./ml -e ./backend[dev]

$env:ENVIRONMENT="development"
$env:DATABASE_URL="sqlite+aiosqlite:///./drapeai_local.db"
$env:TASK_EXECUTION_MODE="local_async"
$env:STORAGE_BACKEND="local"
$env:LLM_PROVIDER="mock"
$env:AUTH_PROVIDER="dev"
$env:ALLOW_DEV_AUTH="true"

cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Run tests, Phase 3 evaluations & E2E verification:
```powershell
cd ml; pytest -v -ra
python -m eval.run_eval --gold-dir eval/gold --compare-vlm --vlm-provider gemini
python -m eval.outfit_eval --pairs-csv eval/gold/outfit_pairs.csv
python -m eval.benchmark_onnx --runs 25
cd ..\backend; pytest -v -ra
cd ..; python infra/scripts/verify_e2e.py
```

Run Flutter tests (requires Flutter 3.24+):
```bash
cd mobile
flutter pub get
flutter analyze --fatal-infos --fatal-warnings
flutter test --reporter expanded
```

Run the Web Studio frontend (requires Node 20+):
```powershell
cd web
npm install
npm run dev      # http://localhost:3000 (proxies /v1 & WebSockets to http://127.0.0.1:8000)
```
