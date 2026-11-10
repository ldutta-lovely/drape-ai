# DrapeAI — Database Schema (`PostgreSQL 16 + pgvector`)

## 1. Entity-Relationship Diagram (Mermaid)

```mermaid
erDiagram
    users ||--o{ user_consents : gives
    users ||--|| profiles : has
    users ||--o{ wardrobes : owns
    users ||--o{ scans : initiates
    users ||--o{ garments : owns
    wardrobes ||--o{ garments : contains
    scans ||--o| garments : produces
    garments ||--o{ outfits : source_for
    scans ||--o{ outfits : generates
    outfits ||--o{ outfit_feedback : receives
    users ||--o{ outfit_feedback : submits
    outfits ||--o{ shopping_items : links

    users {
        uuid id PK
        string external_auth_id UK
        string auth_provider
        string email
        datetime created_at
        datetime updated_at
    }
    user_consents {
        uuid id PK
        uuid user_id FK
        string policy_version
        bool essential_processing
        bool ml_training_opt_in
        bool analytics_opt_in
        datetime consented_at
        datetime revoked_at
    }
    profiles {
        uuid id PK
        uuid user_id FK
        string display_name
        string undertone
        string body_shape
        json style_prefs
        string region
        string climate_zone
    }
    wardrobes {
        uuid id PK
        uuid user_id FK
        string name
        bool is_default
        datetime created_at
    }
    scans {
        uuid id PK
        uuid user_id FK
        string idempotency_key
        string image_hash
        string status
        string primary_image_key
        string macro_image_key
        string label_image_key
        json context
        json fast_result
        json deep_result
        json timings_ms
        string error_message
        string celery_task_id
        datetime created_at
        datetime updated_at
    }
    garments {
        uuid id PK
        uuid user_id FK
        uuid wardrobe_id FK
        uuid scan_id FK
        json image_urls
        string segmentation_mask_url
        string garment_type
        string cultural_category
        json colors
        string pattern
        string style
        string formality
        string season
        json fabric_pred
        float fabric_confidence
        json label_data
        json quality_scores
        float quality_confidence
        json care_guidance
        vector embedding
        datetime created_at
    }
    outfits {
        uuid id PK
        uuid user_id FK
        uuid source_garment_id FK
        uuid scan_id FK
        string title
        json garment_ids
        json items
        float score
        json explanation
        json context
        datetime created_at
    }
    outfit_feedback {
        uuid id PK
        uuid user_id FK
        uuid outfit_id FK
        string action
        string notes
        datetime created_at
    }
    shopping_items {
        uuid id PK
        uuid outfit_id FK
        string garment_role
        string title
        string brand
        float price
        string currency
        string affiliate_url
        string source
        json metadata_json
        datetime created_at
    }
```

---

## 2. Table Details & Indexes

### `users`
- `id`: UUID primary key
- `external_auth_id`: Indexed unique string (`supabase:<sub >` / `firebase:<uid>` / `dev:<email>`)
- `auth_provider`: `supabase | firebase | dev`
- `email`: Nullable string (for DPDP minimization)
- Cascade delete on all child tables (`user_consents`, `profiles`, `wardrobes`, `scans`, `garments`, `outfits`, `outfit_feedback`).

### `user_consents`
- Tracks DPDP Act / GDPR consent versions (`essential_processing`, `ml_training_opt_in` default `false`, `analytics_opt_in` default `false`).
- Never defaults `ml_training_opt_in` to `true`.

### `profiles`
- `undertone` (nullable until Phase 4 calibrated capture), `body_shape` (nullable), `style_prefs` (JSON list/map), `region` (e.g., `"IN"`, `"US"`), `climate_zone`.

### `scans`
- Unique partial index on `(user_id, idempotency_key)` where `idempotency_key IS NOT NULL` to guarantee idempotent uploads.
- `image_hash`: SHA-256 of stripped primary image for deduplication and idempotent background processing.
- `status`: `pending | fast_complete | deep_running | completed | failed`.
- `timings_ms`: JSON recording `validation_and_strip`, `storage_upload`, `fast_pass`, `deep_pass`, `total_fast_response`.

### `garments`
- `is_in_wardrobe`: Boolean (`false` on initial scan unless explicitly saved via `POST /v1/wardrobes/garments` or `save_to_wardrobe=true`).
- `notes`: Optional user notes / garment label in wardrobe.
- `embedding`: `Vector(768)` on PostgreSQL (`pgvector` HNSW cosine index `vector_cosine_ops`, matching SigLIP/DINOv2 base 768-d embeddings); serialized JSON float list on SQLite for unit tests.
- `fabric_pred`: JSON (`primary_fabric`, `blend`, `texture_notes`, `ocr_fused`, `is_estimated`).
- `quality_scores`: JSON (`weave_density`, `pilling`, `stitching`, `drape`, `sheen`, `wrinkle_tendency`, `durability`, `expected_wash_life`, `overall_score`, `macro_used`, `caveats`).

### `outfits`, `outfit_feedback`, `shopping_items`
- `outfits.explanation`: JSON containing `color`, `texture_contrast`, `silhouette_proportion`, `formality`, `season`, `overall_summary`.
- `outfit_feedback.action`: `like | dislike | save | wear`.
- `shopping_items`: Scaffolded in schema now for Phase 4 affiliate/price-vs-quality checks.

---

## 3. Data Retention & Purge Policy
- `DELETE /v1/users/me` deletes all S3 objects under `users/{user_id}/` and removes the `users` row (cascading to every dependent table).
- `DELETE /v1/scans/{scan_id}` removes the scan, generated garment/outfits if requested, and underlying S3 objects.
