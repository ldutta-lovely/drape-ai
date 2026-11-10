# DrapeAI — System Architecture & Assumptions

## 1. Overview
**DrapeAI** is a mobile-first garment intelligence and outfit styling assistant. Users photograph a garment (plus optional macro texture close-up and care label) and receive:
1. Garment identification (type, color, pattern, style, formality, season, and South Asian cultural taxonomy)
2. Estimated fabric & texture analysis with calibrated confidence scores
3. Estimated quality assessment (weave density, pilling, stitching, drape, sheen, wrinkle tendency, durability, expected wash-life) with confidence scores
4. Fabric-specific care guidance (including handloom, zari, silk, khadi, and delicate weaves)
5. Ranked outfit combinations with plain-language explanations across color harmony, texture contrast, silhouette/proportion, formality, and season/weather

> **Honesty & Calibration Principle**: Every visual prediction includes a numeric confidence score (`0.0–1.0`), a confidence band (`high` / `medium` / `low`), and explicit `"estimated"` framing. DrapeAI never claims lab-grade textile composition testing.

---

## 2. High-Level Architecture (Mermaid)

```mermaid
flowchart LR
    subgraph Mobile["Mobile Client (Flutter + Riverpod)"]
        Cam["Camera / Gallery + Tips"]
        State["Riverpod Controllers"]
        SSE["SSE / Poll Client"]
    end

    subgraph Edge["API & Auth Layer (FastAPI /v1)"]
        Auth["JWT Verifier (Supabase / Firebase / Dev)"]
        RL["Rate Limiter + Size Guard"]
        EXIF["Image Validator + EXIF Stripper"]
        Fast["FAST Pass Orchestrator (<3s)"]
        SSEEp["SSE / Status Stream"]
    end

    subgraph Async["Background Processing"]
        Redis[("Redis (Broker + Cache + PubSub)")]
        Worker["Celery Worker (DEEP Pass)"]
    end

    subgraph AI["Pluggable AI & ML Layer"]
        LLM["LLMProvider (Gemini / Claude / Mock)"]
        Seg["GarmentSegmenter (SAM/YOLO Stub)"]
        Fab["FabricClassifier + CareLabelOCR"]
        Qual["QualityAssessor + CareEngine"]
        Outf["OutfitEngine (pgvector + Re-ranker)"]
    end

    subgraph Data["Data & Storage (Private by Default)"]
        PG[("PostgreSQL 16 + pgvector")]
        S3[("MinIO / S3 / R2 (Private Signed URLs)")]
        Obs["Structured Logs + Sentry + PostHog (Opt-in)"]
    end

    Cam -->|"Multipart Image(s)"| RL --> Auth --> EXIF
    EXIF -->|"Private Stripped Object"| S3
    EXIF -->|"Sync <3s"| Fast
    Fast --> LLM
    Fast -->|"202/201 + fast_result"| State
    Fast -->|"Idempotent Job"| Redis --> Worker
    Worker --> Seg & Fab & Qual & Outf
    Fab --> LLM
    Qual --> LLM
    Outf --> PG
    Worker --> PG
    Worker -->|"Progress Event"| Redis --> SSEEp --> SSE --> State
    S3 -.->|"Short-lived Signed URLs"| Mobile
    Edge & Worker --> Obs
```

---

## 3. Two-Stage Inference Sequence (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant App as Flutter App
    participant API as FastAPI /v1/scans
    participant S3 as MinIO/S3 (Private)
    participant LLM as LLMProvider / Stub ML
    participant Q as Redis / Celery
    participant W as DEEP Worker
    participant DB as PostgreSQL + pgvector

    User->>App: Capture garment (+ optional macro & care label)
    App->>API: POST /v1/scans (JWT, Idempotency-Key, multipart images)
    API->>API: Validate MIME/size/pixels & strip EXIF/GPS
    API->>S3: Upload stripped images (private ACL)
    API->>LLM: FAST Pass (primary image + context)
    LLM-->>API: Type, color, pattern, style, formality, season, rough fabric (<3s)
    API->>DB: Save Scan (status=fast_complete) + initial Garment row
    API->>Q: Enqueue idempotent deep_scan_task(scan_id)
    API-->>App: 201 Created { scan_id, status: "fast_complete", fast_result, signed_urls }
    App-->>User: Render instant preliminary card (<3s)

    App->>API: GET /v1/scans/{id}/events (SSE) [or poll GET /v1/scans/{id}]
    Q->>W: Consume deep_scan_task (retries, backoff)
    W->>S3: Fetch stripped primary/macro/label images
    W->>W: Segmenter + OCR + Fabric Fusion + Quality + Embedding
    W->>LLM: DEEP Pass (fusing macro + OCR fiber % + context)
    W->>DB: Vector search candidate garments + Outfit Re-ranker
    W->>DB: Persist final Garment, Outfits, timings, status=completed
    W-->>API: Publish completion via Redis/DB
    API-->>App: SSE event { status: "completed", scan }
    App-->>User: Update UI with confidence badges, quality breakdown & "Why this works" outfits
```

---

## 4. Tech Stack Justification
| Layer | Chosen Stack | Justification |
| :--- | :--- | :--- |
| **Mobile** | Flutter + Riverpod + Clean Architecture | Single iOS/Android codebase, deterministic state management, easy camera/image-picker + SSE streaming. |
| **Backend** | Python 3.11+ / FastAPI / Pydantic v2 / SQLAlchemy 2 + Alembic | Native ML/VLM ecosystem integration, typed OpenAPI schema generation for mobile client, async I/O. |
| **DB** | PostgreSQL 16 + pgvector | ACID relational integrity + HNSW/IVFFlat vector search for outfit matching without separate vector DB ops overhead. |
| **Queue/Cache** | Redis + Celery | Mature retry/backoff/idempotency primitives for background DEEP inference and SSE pub/sub. |
| **Storage** | MinIO (local) / S3 or Cloudflare R2 (prod) | S3-compatible presigned URLs keep all user photos private by default. |
| **Auth** | Supabase Auth / Firebase Auth JWT | Industry-standard managed auth with JWKS verification in backend; dev JWT helper strictly gated to `ENVIRONMENT=development`. |
| **LLM/VLM** | `LLMProvider` abstraction (Gemini / Claude / Mock) | Zero vendor lock-in; API keys strictly from env; deterministic local `MockLLMProvider` allows end-to-end verification offline/without billing. |
| **ML** | PyTorch, HF Transformers, OpenCLIP/SigLIP/DINOv2, SAM/YOLO, PaddleOCR | Clear modular interfaces in Phase 1 with stub implementations; drop-in model weights in Phase 3 without API changes. |

---

## 5. Privacy, Security & Inclusivity by Design
1. **EXIF & Metadata Stripping**: All uploaded images are decoded with Pillow (with decompression-bomb limits) and re-encoded into fresh buffers without EXIF, GPS, IPTC, or XMP blocks before persistence.
2. **Private Storage**: Objects are stored under user-scoped keys (`users/{user_id}/scans/{scan_id}/...`) with private access only. API responses issue short-lived signed URLs (`900s` default) only after ownership verification.
3. **DPDP Act & GDPR Compliance**:
   - Explicit consent capture (`essential_processing` required; `ml_training_opt_in` and `analytics_opt_in` opt-in, defaulting to `false`).
   - Full data export (`GET /v1/users/me/export`).
   - Hard account purge (`DELETE /v1/users/me`) deleting DB rows (cascade) and all S3 objects.
4. **No Hardcoded Secrets**: All keys (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `JWT_SECRET`, `S3_SECRET_KEY`, `SENTRY_DSN`, `POSTHOG_API_KEY`) loaded from environment variables.
5. **Inclusivity & Honesty**:
   - First-class taxonomy for Indian & South Asian garments and handloom textiles (`saree`, `kurta`, `lehenga`, `salwar`, `dhoti`, `khadi`, `muslin`, `tussar`, `murshidabad_silk`, `banarasi`, `jamdani`).
   - Undertone/personalization features are gated until Phase 4 calibration checks pass across diverse skin tones and lighting conditions.

---

## 6. Assumptions Made Before Building Phase 1
1. **Monorepo Location (`e:\drapeai`)**: The root drive `e:\` already contains unrelated existing workspace files (`e:\backend`, `e:\docs`, `e:\docker-compose.yml`). To avoid overwriting existing projects, the entire DrapeAI monorepo is created cleanly inside `e:\drapeai\`.
2. **Local No-Docker / No-API-Key Development Fallback**: Because local developer machines or CI runners may lack Docker or paid LLM API keys during initial setup, the backend includes:
   - `StorageBackend`: `S3StorageBackend` (MinIO/R2/S3 in Docker/prod) and `LocalSignedStorageBackend` (HMAC-signed local private files for zero-Docker runs).
   - `TaskExecutor`: `Celery` + `Redis` in Docker/prod, plus `local_async` fallback when Redis/Celery is disabled (`TASK_EXECUTION_MODE=local_async`).
   - `Database`: PostgreSQL + `pgvector` in Docker/prod (`DATABASE_URL`), with SQLite compatibility via a SQLAlchemy `TypeDecorator` for isolated fast `pytest` unit runs and local smoke tests.
   - `LLMProvider`: `GeminiLLMProvider`, `ClaudeLLMProvider`, and `MockLLMProvider` (which analyzes actual image color/texture/aspect features via Pillow/NumPy so local sample image E2E tests produce grounded responses).
3. **Phase 1 Outfit Engine Scope**: In Phase 1 (before Phase 2 digital wardrobe population), the outfit engine generates curated starter outfit combinations seeded from a built-in style/garment compatibility catalog (`style_catalog.py`) combined with vector similarity when wardrobe garments exist, returning full 5-axis plain-language explanations.
4. **Auth in Phase 1**: Backend implements pluggable JWT verification for Supabase (`HS256`/`JWKS`), Firebase (`RS256` JWKS), and a strictly dev-only token issuer (`POST /v1/auth/dev-token`, disabled when `ENVIRONMENT != development`) so local mobile & E2E verification can run immediately.
