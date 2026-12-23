.PHONY: smoke help dev up down build clean migrate seed test lint format logs local-setup local-infra local-worker logs-worker

# Compose v2 plugin; override with `make COMPOSE=docker-compose ...` on old installs
COMPOSE ?= docker compose

# Default target
.DEFAULT_GOAL := help

help: ## Show this help message
	@echo "CADVisor - Development Commands"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

dev: ## Start all services in development mode
	$(COMPOSE) up

up: ## Start all services in background
	$(COMPOSE) up -d

down: ## Stop all services
	$(COMPOSE) down

build: ## Build all Docker images
	$(COMPOSE) build

rebuild: ## Rebuild all images from scratch
	$(COMPOSE) build --no-cache

clean: ## Stop services and remove volumes (WARNING: deletes data)
	$(COMPOSE) down -v
	rm -rf data/

restart: ## Restart all services
	$(COMPOSE) restart

# Database commands
migrate: ## Run database migrations
	$(COMPOSE) exec api alembic upgrade head

migrate-create: ## Create new migration (use NAME=description)
	$(COMPOSE) exec api alembic revision --autogenerate -m "$(NAME)"

migrate-down: ## Rollback last migration
	$(COMPOSE) exec api alembic downgrade -1

seed: ## Seed database with sample data
	$(COMPOSE) exec api python scripts/seed.py

db-reset: ## Reset database (WARNING: deletes all data)
	$(COMPOSE) down postgres
	docker volume rm cadvisor_postgres_data || true
	$(COMPOSE) up -d postgres
	sleep 5
	$(MAKE) migrate
	$(MAKE) seed

# Ollama commands
ollama-pull: ## Download Ollama models
	$(COMPOSE) exec ollama ollama pull mistral:7b-instruct
	$(COMPOSE) exec ollama ollama pull nomic-embed-text

ollama-list: ## List installed Ollama models
	$(COMPOSE) exec ollama ollama list

ollama-remove: ## Remove a model (use MODEL=name)
	$(COMPOSE) exec ollama ollama rm $(MODEL)

# Testing commands
test: ## Run all tests
	$(COMPOSE) exec api pytest
	$(COMPOSE) exec web npm test

test-api: ## Run API tests
	$(COMPOSE) exec api pytest -v

test-api-cov: ## Run API tests with coverage
	$(COMPOSE) exec api pytest --cov=app --cov-report=html

test-web: ## Run frontend tests
	$(COMPOSE) exec web npm test

test-integration: ## Run integration tests
	$(COMPOSE) exec api pytest tests/integration/ -v

test-e2e: ## Run end-to-end tests
	$(COMPOSE) exec web npm run test:e2e

# Code quality
lint: ## Run linters
	$(COMPOSE) exec api black --check app/ tests/
	$(COMPOSE) exec api isort --check app/ tests/
	$(COMPOSE) exec api flake8 app/ tests/
	$(COMPOSE) exec web npm run lint

format: ## Format code
	$(COMPOSE) exec api black app/ tests/
	$(COMPOSE) exec api isort app/ tests/
	$(COMPOSE) exec web npm run format

typecheck: ## Run type checking
	$(COMPOSE) exec api mypy app/
	$(COMPOSE) exec web npm run typecheck

# Logs
logs: ## Show logs for all services
	$(COMPOSE) logs -f

logs-api: ## Show API logs
	$(COMPOSE) logs -f api

logs-ai: ## Show AI service logs
	$(COMPOSE) logs -f ai

logs-web: ## Show web logs
	$(COMPOSE) logs -f web

logs-celery: ## Show Celery worker logs
	$(COMPOSE) logs -f celery-worker

logs-postgres: ## Show PostgreSQL logs
	$(COMPOSE) logs -f postgres

# Shell access
shell-api: ## Open shell in API container
	$(COMPOSE) exec api bash

shell-ai: ## Open shell in AI container
	$(COMPOSE) exec ai bash

shell-web: ## Open shell in web container
	$(COMPOSE) exec web sh

shell-db: ## Open PostgreSQL shell
	$(COMPOSE) exec postgres sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

smoke: ## End-to-end API + security smoke test against the running local stack
	python3 scripts/smoke_test.py

# Utilities
ps: ## Show running services
	$(COMPOSE) ps

stats: ## Show resource usage
	docker stats

health: ## Check health of all services
	@echo "Checking service health..."
	@curl -f http://localhost:8000/health && echo "✓ API healthy" || echo "✗ API unhealthy"
	@curl -f http://localhost:8001/health && echo "✓ AI service healthy" || echo "✗ AI unhealthy"
	@curl -f http://localhost:3000 && echo "✓ Web healthy" || echo "✗ Web unhealthy"

setup: ## Initial setup (build, migrate, seed, pull models)
	@echo "Setting up CADVisor..."
	$(COMPOSE) up -d postgres redis minio
	@echo "Waiting for database..."
	sleep 10
	$(MAKE) migrate
	$(MAKE) seed
	$(COMPOSE) up -d ollama
	@echo "Waiting for Ollama..."
	sleep 15
	$(MAKE) ollama-pull
	$(COMPOSE) up -d
	@echo "Setup complete! Access the app at http://localhost:3000"

# -------------------------------------------------------
# Local development (without Ollama — uses Jina API + MinIO)
# -------------------------------------------------------
local-setup: ## First-time local setup: copy env, start infra, run migrations
	@if [ ! -f .env ]; then \
	  cp .env.local.example .env; \
	  echo ""; \
	  echo ">> .env created from .env.local.example"; \
	  echo ">> IMPORTANT: open .env and set your JINA_API_KEY before continuing."; \
	  echo ""; \
	else \
	  echo ">> .env already exists — skipping copy"; \
	fi
	$(MAKE) local-infra
	@echo "Waiting for DB to be ready..."
	sleep 8
	$(COMPOSE) exec api alembic upgrade head
	@echo ""
	@echo "Local stack is ready:"
	@echo "  API:          http://localhost:8000"
	@echo "  Web:          http://localhost:3000"
	@echo "  MinIO console: http://localhost:9001  (minioadmin / minioadmin_local)"
	@echo ""
	@echo "To watch Celery logs:  make logs-worker"

local-infra: ## Start only infra + API + worker (no Ollama)
	$(COMPOSE) up -d postgres redis minio minio-init api celery-worker web

local-worker: ## Restart the Celery worker (after code changes)
	$(COMPOSE) restart celery-worker

logs-worker: ## Tail Celery worker logs
	$(COMPOSE) logs -f celery-worker

backup-db: ## Backup database to file
	$(COMPOSE) exec -T postgres sh -c 'pg_dump -U "$$POSTGRES_USER" "$$POSTGRES_DB"' > backup_$(shell date +%Y%m%d_%H%M%S).sql

restore-db: ## Restore database from file (use FILE=backup.sql)
	$(COMPOSE) exec -T postgres sh -c 'psql -U "$$POSTGRES_USER" "$$POSTGRES_DB"' < $(FILE)

# Production commands (use with caution)
prod-build: ## Build production images
	$(COMPOSE) -f $(COMPOSE).yml -f $(COMPOSE).prod.yml build

prod-up: ## Start production stack
	$(COMPOSE) -f $(COMPOSE).yml -f $(COMPOSE).prod.yml up -d

prod-down: ## Stop production stack
	$(COMPOSE) -f $(COMPOSE).yml -f $(COMPOSE).prod.yml down
