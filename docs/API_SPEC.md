# DrapeAI — REST & Streaming API Specification (`/v1`)

Base prefix: `/v1`  
OpenAPI spec: `GET /v1/openapi.json` (used to generate typed Dart client models in `/mobile/lib/core/network/generated/`)  
Interactive docs (dev only or enabled via config): `GET /v1/docs`

---

## 1. Conventions
- **Authentication**: `Authorization: Bearer <JWT>` (Supabase Auth, Firebase Auth, or dev JWT in `ENVIRONMENT=development`).
- **Privacy**: All garment/scan endpoints require authentication and enforce `resource.user_id == current_user.id`. Image URLs are short-lived signed URLs (`expires_in=900`).
- **Confidence & Honesty**: Every ML/VLM prediction includes:
  - `confidence: float` (`0.0–1.0`)
  - `is_estimated: true`
  - `disclaimer: string` (e.g., `"Estimated visually from photo — not a lab textile composition test."`)
- **Error Envelope**:
```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Uploaded image exceeds 10 MB limit",
    "request_id": "req_01J..."
  }
}
```
- **Rate Limits & Request Limits**:
  - Max request body size: `25 MB` (multipart across up to 3 images).
  - Per-image max size: `10 MB`; allowed formats: `image/jpeg`, `image/png`, `image/webp`.
  - Default rate limits: `20 scans / minute` per user/IP on `POST /v1/scans`, `60 requests / minute` on read endpoints (configurable via env).

---

## 2. Endpoints (Phase 1 Implemented + Phase 2–5 Planned)

### Health & Metadata
- `GET /v1/health` — Public health check (`status`, `version`, `db`, `redis`, `storage`, `llm_provider`).

### Auth (Dev Helper + Session Verification)
- `POST /v1/auth/dev-token` *(only enabled when `ENVIRONMENT=development` and `ALLOW_DEV_AUTH=true`)*  
  Body: `{ "email": "user@example.com", "display_name": "Asha" }`  
  Response `200`: `{ "access_token": "...", "token_type": "bearer", "user_id": "..." }`
- `GET /v1/auth/me` — Validates JWT and returns current authenticated user + consent summary.

### Users, Consent & Privacy (DPDP / GDPR)
- `GET /v1/users/me` — Get user profile and active consent preferences.
- `PATCH /v1/users/me/profile` — Update display name, region, style prefs (Phase 4 adds calibrated undertone/body shape).
- `POST /v1/users/me/consent` — Record explicit consent (`policy_version`, `essential_processing`, `ml_training_opt_in`, `analytics_opt_in`).
- `GET /v1/users/me/export` — Export all personal data (profile, consents, scans, garments, outfits, feedback) as structured JSON.
- `DELETE /v1/users/me` — Permanently purge all user DB records (cascading) and delete all stored images/masks from S3/storage.

### Scans (Two-Stage Inference)
- `POST /v1/scans`  
  Headers: `Authorization: Bearer <token>`, optional `Idempotency-Key: <uuid>`  
  Content-Type: `multipart/form-data`  
  Fields:
  - `primary_image` (required file)
  - `macro_image` (optional close-up weave/stitch file)
  - `label_image` (optional care-label file)
  - `occasion` (optional string, e.g., `"festive"`, `"office"`, `"casual"`, `"wedding"`)
  - `season` (optional string, e.g., `"summer"`, `"monsoon"`, `"winter"`, `"all_season"`)
  - `weather` (optional string, e.g., `"humid 32C"`)
  - `notes` (optional string)  
  Response `201 Created` (returns in `<3s` after FAST pass + enqueuing DEEP pass):
  ```json
  {
    "scan_id": "uuid",
    "status": "fast_complete",
    "idempotent_replay": false,
    "exif_stripped": true,
    "image_urls": {
      "primary": "https://signed-url...",
      "macro": null,
      "label": null
    },
    "timings_ms": {
      "validation_and_strip": 42,
      "storage_upload": 18,
      "fast_pass": 115,
      "total_fast_response": 175
    },
    "fast_result": {
      "garment_type": "kurta",
      "cultural_category": "south_asian",
      "colors": [{ "name": "Indigo", "hex": "#2B3A67", "role": "primary", "confidence": 0.91 }],
      "pattern": "block_print",
      "style": "artisanal_casual",
      "formality": "smart_casual",
      "season": "summer",
      "rough_fabric": "cotton",
      "confidence": 0.84,
      "is_estimated": true,
      "provider": "mock"
    },
    "deep_result": null,
    "outfits": []
  }
  ```
- `GET /v1/scans` — List current user's scans (paginated `limit`, `offset`).
- `GET /v1/scans/{scan_id}` — Poll scan status (`fast_complete`, `deep_running`, `completed`, `failed`), timings, `fast_result`, `deep_result`, and generated `outfits`.
- `GET /v1/scans/{scan_id}/events` — **Server-Sent Events (SSE)** stream emitting `status` updates until `completed` or `failed`.
- `GET /v1/ws/scans/{scan_id}` — **WebSocket** endpoint streaming JSON status updates (mirrors SSE for clients preferring WS).
- `DELETE /v1/scans/{scan_id}` — Delete a scan, linked garment/outfits, and underlying S3 objects.

### Outfits & Feedback
- `GET /v1/outfits/{outfit_id}` — Fetch single outfit with 5-axis explanation.
- `POST /v1/outfits/{outfit_id}/feedback` *(Phase 1 endpoint scaffolded & persisted, Phase 2 drives learning)*  
  Body: `{ "action": "like" | "dislike" | "save" | "wear", "notes": "..." }`

### Signed Private Media (Local Dev Storage Route)
- `GET /v1/media/signed/{object_key:path}?expires=...&sig=...` — HMAC-signed private file download route used when `STORAGE_BACKEND=local` (in Docker/prod, MinIO/S3 presigned URLs are returned directly).

### Phase 2 Endpoints (Wardrobe, Outfits From What I Own, Builder & OCR)
- `GET /v1/wardrobes` — List user's wardrobes (ensures default wardrobe exists).
- `GET /v1/wardrobes/garments` — List garments owned in user's wardrobe (`is_in_wardrobe=true`), filterable by `garment_type`, `cultural_category`, `season`, `formality`, `fabric`, `q`.
- `POST /v1/wardrobes/garments` — Save a scanned garment to the digital wardrobe (`{ "garment_id": "...", "wardrobe_id": "..." }`) and optionally update display tags/notes.
- `DELETE /v1/wardrobes/garments/{garment_id}` — Remove a garment from the digital wardrobe (`is_in_wardrobe=false`).
- `POST /v1/outfits/from-wardrobe` — Generate ranked outfits exclusively from garments the user owns (`is_in_wardrobe=true`), combining `pgvector` cosine similarity search, 5-axis compatibility scoring, and user `OutfitFeedback` (`like`/`dislike`/`save`/`wear`) re-ranking.
- `POST /v1/outfits/build` — Score and save a custom user-selected combination of `garment_ids` from the wardrobe with 5-axis compatibility explanation.

### Phase 4–5 Planned Endpoints
- `GET /v1/wardrobes/gaps`, `GET /v1/shopping/recommendations` *(Phase 4)*
- `POST /v1/try-on` *(Phase 5)*
