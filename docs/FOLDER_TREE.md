# DrapeAI — Monorepo Folder Tree

```text
drapeai/
├── .env.example
├── .gitignore
├── Makefile
├── README.md
├── .github/
│   └── workflows/
│       └── ci.yml
├── docs/
│   ├── ARCHITECTURE.md
│   ├── FOLDER_TREE.md
│   ├── API_SPEC.md
│   ├── DB_SCHEMA.md
│   ├── ROADMAP.md
│   └── OPEN_QUESTIONS.md
├── infra/
│   ├── docker-compose.yml
│   ├── postgres/
│   │   └── init.sql
│   └── scripts/
│       ├── generate_openapi_client.py
│       ├── verify_e2e.py
│       └── verify_pgvector_live.py
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/
│   │       ├── 20261110_0001_initial_schema.py
│   │       ├── 20261110_0002_phase2_wardrobe_columns.py
│   │       └── 20261110_0003_phase3_embedding_dim_768.py
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── logging.py
│   │   │   ├── security.py
│   │   │   ├── rate_limit.py
│   │   │   ├── observability.py
│   │   │   └── exceptions.py
│   │   ├── db/
│   │   │   ├── base.py
│   │   │   ├── session.py
│   │   │   ├── types.py
│   │   │   └── models.py
│   │   ├── schemas/
│   │   │   ├── common.py
│   │   │   ├── auth.py
│   │   │   ├── consent.py
│   │   │   ├── user.py
│   │   │   ├── scan.py
│   │   │   ├── garment.py
│   │   │   └── outfit.py
│   │   ├── providers/
│   │   │   ├── auth/
│   │   │   │   ├── base.py
│   │   │   │   └── jwt_verifier.py
│   │   │   ├── llm/
│   │   │   │   ├── base.py
│   │   │   │   ├── gemini.py
│   │   │   │   ├── claude.py
│   │   │   │   ├── mock.py
│   │   │   │   └── factory.py
│   │   │   └── storage/
│   │   │       ├── base.py
│   │   │       ├── s3.py
│   │   │       ├── local.py
│   │   │       └── factory.py
│   │   ├── services/
│   │   │   ├── image_service.py
│   │   │   ├── ml_pipeline.py
│   │   │   ├── care_service.py
│   │   │   ├── outfit_engine.py
│   │   │   ├── style_catalog.py
│   │   │   ├── scan_service.py
│   │   │   ├── wardrobe_service.py
│   │   │   └── privacy_service.py
│   │   ├── workers/
│   │   │   ├── celery_app.py
│   │   │   └── tasks.py
│   │   └── api/
│   │       ├── deps.py
│   │       └── v1/
│   │           ├── router.py
│   │           ├── health.py
│   │           ├── auth.py
│   │           ├── users.py
│   │           ├── scans.py
│   │           ├── wardrobes.py
│   │           └── outfits.py
│   └── tests/
│       ├── conftest.py
│       ├── test_health_and_auth.py
│       ├── test_image_privacy.py
│       ├── test_llm_providers.py
│       ├── test_outfit_engine.py
│       ├── test_embedder_backend.py
│       ├── test_eval_vlm_baseline.py
│       ├── test_pgvector_live.py
│       ├── test_scans_e2e.py
│       ├── test_privacy_export_delete.py
│       └── test_rate_limiting.py
├── ml/
│   ├── README.md
│   ├── pyproject.toml
│   ├── drape_ml/
│   │   ├── __init__.py
│   │   ├── taxonomy.py
│   │   ├── interfaces.py
│   │   ├── embedder.py
│   │   ├── fast_pass_onnx.py
│   │   ├── datasets.py
│   │   ├── ocr.py
│   │   └── stubs.py
│   ├── eval/
│   │   ├── __init__.py
│   │   ├── metrics.py
│   │   ├── run_eval.py
│   │   ├── vlm_baseline.py
│   │   ├── outfit_eval.py
│   │   ├── benchmark_onnx.py
│   │   └── gold/
│   │       ├── labels.csv
│   │       ├── outfit_pairs.csv
│   │       └── images/
│   ├── datasets/
│   │   ├── CUSTOM_INDIAN_GARMENT_SCHEMA.md
│   │   ├── labeling_guide.md
│   │   └── annotation_template.csv
│   └── tests/
│       ├── test_ml_stubs.py
│       ├── test_care_label_ocr.py
│       ├── test_embedder_and_licenses.py
│       ├── test_eval_harness.py
│       └── test_onnx_export.py
└── mobile/
    ├── pubspec.yaml
    ├── analysis_options.yaml
    ├── lib/
    │   ├── main.dart
    │   ├── core/
    │   │   ├── config/app_config.dart
    │   │   ├── network/api_client.dart
    │   │   ├── network/generated/
    │   │   │   └── drapeai_api_models.dart
    │   │   ├── theme/app_theme.dart
    │   │   └── widgets/confidence_badge.dart
    │   └── features/
    │       ├── onboarding/
    │       │   ├── domain/consent_state.dart
    │       │   ├── presentation/onboarding_screen.dart
    │       │   └── presentation/auth_screen.dart
    │       ├── scan/
    │       │   ├── domain/scan_entities.dart
    │       │   ├── data/scan_repository.dart
    │       │   ├── application/scan_controller.dart
    │       │   ├── presentation/capture_screen.dart
    │       │   ├── presentation/photo_tips_sheet.dart
    │       │   ├── presentation/scan_results_screen.dart
    │       │   └── presentation/widgets/outfit_card.dart
    │       ├── wardrobe/
    │       │   ├── domain/wardrobe_entities.dart
    │       │   ├── data/wardrobe_repository.dart
    │       │   ├── application/wardrobe_controller.dart
    │       │   ├── presentation/wardrobe_screen.dart
    │       │   └── presentation/outfit_builder_screen.dart
    │       └── settings/
    │           └── presentation/settings_screen.dart
    └── test/
        ├── widget_test.dart
        ├── scan_controller_test.dart
        ├── wardrobe_controller_test.dart
        └── confidence_badge_test.dart
```
