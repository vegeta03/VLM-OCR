.PHONY: all up up-build up-no-build up-cpu up-cpu-build up-cpu-no-build \
	build build-no-cache build-cpu build-cpu-no-cache build-cpu-lean build-cpu-lean-no-cache up-cpu-lean-build \
	down restart logs ps pull-model wait-ollama health smoke-ocr urls \
	disk-usage prune-safe prune-build-cache \
	check frontend-build clean \
	install install-backend install-backend-cpu-lean install-frontend backend backend-cpu-lean frontend backend-dev frontend-dev \
	local-ollama-up local-ollama-up-cpu local-ollama-check local-ocr-ready \
	ensure-accel help

OLLAMA_MODEL ?= glm-ocr:q8_0
OLLAMA_API ?= http://127.0.0.1:11434
BACKEND_HOST ?= 0.0.0.0
BACKEND_PORT ?= 8000
FRONTEND_PORT ?= 3000
PUBLIC_API_BASE ?= http://localhost:$(BACKEND_PORT)
OLLAMA_ACCEL ?= auto
BACKEND_DEP_PROFILE ?= default
SMOKE_FILE ?=

BACKEND_URL := http://127.0.0.1:$(BACKEND_PORT)
FRONTEND_URL := http://127.0.0.1:$(FRONTEND_PORT)

DETECTED_ACCEL := $(shell \
	if command -v nvidia-smi >/dev/null 2>&1; then \
		echo nvidia; \
	elif [ -e /dev/kfd ] && [ -e /dev/dri ]; then \
		echo amd; \
	else \
		echo cpu; \
	fi \
)

ACTIVE_ACCEL := $(strip $(if $(filter auto,$(OLLAMA_ACCEL)),$(DETECTED_ACCEL),$(OLLAMA_ACCEL)))

COMPOSE_FILES := -f docker-compose.yml
ifeq ($(ACTIVE_ACCEL),nvidia)
COMPOSE_FILES += -f docker-compose.gpu-nvidia.yml
endif
ifeq ($(ACTIVE_ACCEL),amd)
COMPOSE_FILES += -f docker-compose.gpu-amd.yml
endif
COMPOSE := docker compose $(COMPOSE_FILES)

# ── Container-first workflow ───────────────────────────────

all: up pull-model health urls

ensure-accel:
	@case "$(ACTIVE_ACCEL)" in \
		cpu|nvidia|amd) ;; \
		*) echo "Invalid OLLAMA_ACCEL='$(OLLAMA_ACCEL)'. Use auto|cpu|nvidia|amd."; exit 1 ;; \
	esac

up: ensure-accel
	@echo "Using Ollama acceleration mode: $(ACTIVE_ACCEL) (requested: $(OLLAMA_ACCEL))"
	@echo "Compose files: $(COMPOSE_FILES)"
	$(COMPOSE) up -d
	@$(MAKE) wait-ollama OLLAMA_ACCEL=$(OLLAMA_ACCEL)
	@$(MAKE) urls

up-build: ensure-accel
	@$(MAKE) build OLLAMA_ACCEL=$(OLLAMA_ACCEL)
	@$(MAKE) up-no-build OLLAMA_ACCEL=$(OLLAMA_ACCEL)

up-no-build: ensure-accel
	@echo "Using Ollama acceleration mode: $(ACTIVE_ACCEL) (requested: $(OLLAMA_ACCEL))"
	@echo "Compose files: $(COMPOSE_FILES)"
	$(COMPOSE) up -d --no-build
	@$(MAKE) wait-ollama OLLAMA_ACCEL=$(OLLAMA_ACCEL)
	@$(MAKE) urls

up-cpu:
	@$(MAKE) up OLLAMA_ACCEL=cpu

up-cpu-build:
	@$(MAKE) up-build OLLAMA_ACCEL=cpu

up-cpu-no-build:
	@$(MAKE) up-no-build OLLAMA_ACCEL=cpu

build: ensure-accel
	@echo "Building service images (mode: $(ACTIVE_ACCEL), backend profile: $(BACKEND_DEP_PROFILE)) with direct docker build ..."
	DOCKER_BUILDKIT=1 BUILDX_NO_DEFAULT_ATTESTATIONS=1 docker build --pull \
		--build-arg BACKEND_DEP_PROFILE=$(BACKEND_DEP_PROFILE) \
		-t vlm-ocr-backend:latest \
		-f backend/Dockerfile \
		backend
	DOCKER_BUILDKIT=1 BUILDX_NO_DEFAULT_ATTESTATIONS=1 docker build --pull \
		--build-arg PUBLIC_API_BASE=$(PUBLIC_API_BASE) \
		-t vlm-ocr-frontend:latest \
		-f frontend/Dockerfile \
		frontend

build-no-cache: ensure-accel
	@echo "Building service images without cache (mode: $(ACTIVE_ACCEL), backend profile: $(BACKEND_DEP_PROFILE)) with direct docker build ..."
	DOCKER_BUILDKIT=1 BUILDX_NO_DEFAULT_ATTESTATIONS=1 docker build --pull --no-cache \
		--build-arg BACKEND_DEP_PROFILE=$(BACKEND_DEP_PROFILE) \
		-t vlm-ocr-backend:latest \
		-f backend/Dockerfile \
		backend
	DOCKER_BUILDKIT=1 BUILDX_NO_DEFAULT_ATTESTATIONS=1 docker build --pull --no-cache \
		--build-arg PUBLIC_API_BASE=$(PUBLIC_API_BASE) \
		-t vlm-ocr-frontend:latest \
		-f frontend/Dockerfile \
		frontend

build-cpu:
	@$(MAKE) build OLLAMA_ACCEL=cpu

build-cpu-no-cache:
	@$(MAKE) build-no-cache OLLAMA_ACCEL=cpu

build-cpu-lean:
	@$(MAKE) build OLLAMA_ACCEL=cpu BACKEND_DEP_PROFILE=cpu-lean

build-cpu-lean-no-cache:
	@$(MAKE) build-no-cache OLLAMA_ACCEL=cpu BACKEND_DEP_PROFILE=cpu-lean

up-cpu-lean-build:
	@$(MAKE) build-cpu-lean
	@$(MAKE) up-cpu-no-build

disk-usage:
	docker system df

prune-build-cache:
	docker builder prune -f --filter "until=168h"

prune-safe:
	docker container prune -f --filter "until=168h"
	docker image prune -f
	docker network prune -f --filter "until=168h"
	@$(MAKE) prune-build-cache

wait-ollama:
	@echo "Waiting for Ollama API ..."
	@for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do \
		if curl -fsS $(OLLAMA_API)/api/version >/dev/null 2>&1; then \
			echo "Ollama API is ready."; \
			exit 0; \
		fi; \
		if $(COMPOSE) exec -T ollama ollama list >/dev/null 2>&1; then \
			echo "Ollama API is ready (via container)."; \
			exit 0; \
		fi; \
		echo "  attempt $$i/15 ..."; \
		sleep 2; \
	done; \
	echo "Ollama did not become ready in time."; \
	exit 1

pull-model: wait-ollama
	@echo "Pulling model $(OLLAMA_MODEL) into Ollama ..."
	$(COMPOSE) exec -T ollama ollama pull $(OLLAMA_MODEL)

health:
	curl -fsS $(BACKEND_URL)/api/health && echo

smoke-ocr:
	@test -n "$(SMOKE_FILE)" || (echo "Set SMOKE_FILE=/absolute/path/to/image-or-pdf"; exit 1)
	@test -f "$(SMOKE_FILE)" || (echo "SMOKE_FILE not found: $(SMOKE_FILE)"; exit 1)
	curl -fsS -F "file=@$(SMOKE_FILE)" $(BACKEND_URL)/api/ocr

logs:
	$(COMPOSE) logs -f --tail=150

ps:
	$(COMPOSE) ps

down:
	$(COMPOSE) down

restart: ensure-accel
	$(COMPOSE) restart
	@$(MAKE) wait-ollama OLLAMA_ACCEL=$(OLLAMA_ACCEL)
	@$(MAKE) urls

urls:
	@echo "Frontend: $(FRONTEND_URL)"
	@echo "Backend : $(BACKEND_URL)"
	@echo "Ollama  : $(OLLAMA_API)"

# Local OCR prerequisites (useful for non-containerized backend/frontend dev).
local-ollama-up: ensure-accel
	@echo "Starting Ollama runtime only (mode: $(ACTIVE_ACCEL)) ..."
	$(COMPOSE) up -d ollama
	@$(MAKE) wait-ollama OLLAMA_ACCEL=$(OLLAMA_ACCEL)

local-ollama-up-cpu:
	@$(MAKE) local-ollama-up OLLAMA_ACCEL=cpu

local-ollama-check:
	@echo "Checking Ollama API and model availability ..."
	@curl -fsS $(OLLAMA_API)/api/tags | OLLAMA_MODEL="$(OLLAMA_MODEL)" python3 -c "import json, os, sys; data=json.load(sys.stdin); models={m.get('name') for m in data.get('models', []) if isinstance(m, dict)}; model=os.environ['OLLAMA_MODEL']; ok=model in models; print(f\"Model '{model}' is available in Ollama.\" if ok else f\"Model '{model}' was not found. Run: make pull-model\", file=(sys.stdout if ok else sys.stderr)); sys.exit(0 if ok else 1)"

local-ocr-ready: wait-ollama local-ollama-check
	@echo "Local OCR prerequisites are satisfied."

# ── Local dev workflow (non-containerized) ────────────────

install: install-backend install-frontend

install-backend:
	@test -f backend/.env || cp .env.example backend/.env
	cd backend && uv sync

install-backend-cpu-lean:
	@test -f backend/.env || cp .env.example backend/.env
	cd backend && uv sync --extra cpu-lean

install-frontend:
	cd frontend && bun install

backend: backend-dev

backend-cpu-lean: install-backend-cpu-lean backend-dev

backend-dev:
	cd backend && uv run uvicorn app.main:app --reload --host $(BACKEND_HOST) --port $(BACKEND_PORT)

frontend: frontend-dev

frontend-dev:
	cd frontend && PUBLIC_API_BASE=$(BACKEND_URL) bun run dev

check:
	cd frontend && bun run check

frontend-build:
	cd frontend && bun run build

clean: down
	rm -rf frontend/node_modules frontend/dist backend/.venv backend/.tmp

# ── Help ───────────────────────────────────────────────────

help:
	@echo "GLM-OCR Web App"
	@echo ""
	@echo "Container workflow"
	@echo "  make up [OLLAMA_ACCEL=auto|cpu|nvidia|amd]"
	@echo "  make up-build        Force rebuild and start stack"
	@echo "  make up-no-build     Start stack without rebuilding"
	@echo "  make build           Build service images"
	@echo "  make build-no-cache  Rebuild images without cache"
	@echo "  make up-cpu          Start stack in CPU-only mode"
	@echo "  make build-cpu       Build images in CPU-only mode"
	@echo "  make build-cpu-lean  Build backend with cpu-lean deps + CPU-only runtime"
	@echo "  make build-cpu-lean-no-cache Rebuild cpu-lean backend image without cache"
	@echo "  make up-cpu-lean-build Build cpu-lean images then start CPU-only stack"
	@echo "  make pull-model      Pull $(OLLAMA_MODEL) into Ollama"
	@echo "  make health          Check backend health"
	@echo "  make smoke-ocr SMOKE_FILE=/abs/path/file.png"
	@echo "  make logs            Follow compose logs"
	@echo "  make ps              Show compose services"
	@echo "  make disk-usage      Show Docker disk usage"
	@echo "  make prune-safe      Prune old unused Docker artifacts"
	@echo "  make down            Stop stack"
	@echo ""
	@echo "Local dev workflow"
	@echo "  make install         Install backend + frontend deps"
	@echo "  make install-backend-cpu-lean Sync backend deps with cpu-lean extra"
	@echo "  make local-ollama-up Start Ollama container only"
	@echo "  make local-ollama-up-cpu Start Ollama container only in CPU mode"
	@echo "  make local-ocr-ready Verify Ollama API + pulled model"
	@echo "  make backend         Run backend locally"
	@echo "  make backend-cpu-lean Sync cpu-lean deps then run backend locally"
	@echo "  make frontend        Run frontend locally"
	@echo "  make frontend-build  Build frontend locally"
	@echo ""
	@echo "URLs"
	@echo "  Frontend: $(FRONTEND_URL)"
	@echo "  Backend : $(BACKEND_URL)"
	@echo "  Ollama  : $(OLLAMA_API)"
