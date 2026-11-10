.PHONY: help dev dev-down logs test test-backend test-ml test-mobile migrate openapi-client e2e-verify lint

COMPOSE_FILE := infra/docker-compose.yml

help:
	@echo "DrapeAI Monorepo Targets:"
	@echo "  make dev             - Copy .env if missing and start Docker Compose stack"
	@echo "  make dev-down        - Stop Docker Compose stack"
	@echo "  make logs            - Tail backend and worker logs"
	@echo "  make migrate         - Run Alembic database migrations"
	@echo "  make test            - Run backend + ML + mobile tests"
	@echo "  make test-backend    - Run FastAPI pytest suite"
	@echo "  make test-ml         - Run ML stub pytest suite"
	@echo "  make test-mobile     - Run Flutter analyze and tests"
	@echo "  make openapi-client  - Regenerate typed Dart models from OpenAPI"
	@echo "  make e2e-verify      - Run end-to-end garment scan verification script"

.env:
	cp .env.example .env

dev: .env
	docker compose -f $(COMPOSE_FILE) --env-file .env up --build -d
	@echo "DrapeAI stack running: API http://localhost:8000/v1/docs | MinIO http://localhost:9001"

dev-down:
	docker compose -f $(COMPOSE_FILE) down

logs:
	docker compose -f $(COMPOSE_FILE) logs -f backend worker

migrate:
	cd backend && alembic upgrade head

test-backend:
	cd backend && pytest -v

test-ml:
	cd ml && pytest -v

test-mobile:
	cd mobile && flutter analyze && flutter test

test: test-backend test-ml test-mobile

openapi-client:
	python infra/scripts/generate_openapi_client.py

e2e-verify:
	python infra/scripts/verify_e2e.py
