# GLM-OCR Web App

Single-page OCR web app with:

- Frontend: HTML5 + strict TypeScript + vanilla CSS (framework-free)
- Backend: FastAPI + GLM-OCR SDK
- Inference runtime: Ollama Docker using model `glm-ocr:q8_0`
- Output formats: Markdown, JSON, LaTeX, Image Links

The app now supports **containerized full-stack deployment** (frontend + backend + Ollama) with:

- **NVIDIA GPU** usage when available
- **AMD GPU (ROCm)** usage when available
- **CPU fallback** when no GPU runtime is available

## URLs

- Frontend: `http://localhost:3000`
- Backend: `http://localhost:8000`
- Ollama API: `http://localhost:11434`

## Container Architecture

```mermaid
flowchart LR
  browser[Browser] -->|http://localhost:3000| frontend[Frontend Container]
  frontend -->|/api/ocr| backend[Backend Container]
  backend -->|/api/generate| ollama[Ollama Container]
```

## Prerequisites

- Docker Engine + Docker Compose v2
- `make`
- `curl`

Optional GPU prerequisites:

### NVIDIA

- NVIDIA driver installed on host
- NVIDIA Container Toolkit installed and configured for Docker
- Verify host GPU visibility:

```bash
nvidia-smi
docker run --rm --gpus all ubuntu nvidia-smi
```

### AMD (ROCm)

- AMD GPU + host ROCm-compatible kernel/driver setup
- Docker host exposes `/dev/kfd` and `/dev/dri`
- Verify devices:

```bash
ls /dev/kfd /dev/dri
```

## Quick Start (Container-First)

1) Start full stack with auto acceleration detection (reuse-first startup):

   ```bash
   make up
   ```

2) Pull the required model (fixed):

   ```bash
   make pull-model
   ```

3) Check health:

   ```bash
   make health
   ```

4) Open the app:

- `http://localhost:3000`

Optional: force a full image rebuild when you intentionally changed Dockerfiles or dependency lockfiles:

```bash
make up-build
```

## Complete Run Workflow

Choose one of these end-to-end paths.

### A) Recommended: Full stack in containers

1) Start services (frontend + backend + Ollama):

```bash
make up
```

1) If you need a guaranteed rebuild (for release prep), run:

```bash
make up-build
```

1) Pull the OCR model into Ollama:

```bash
make pull-model
```

1) Verify backend + Ollama health:

```bash
make health
```

1) Open the app at `http://localhost:3000`.

### B) Local dev servers + Ollama runtime

Use this when you want hot-reload backend/frontend locally but keep Ollama running as a container runtime.

1) Install dependencies:

```bash
make install
```

Or, for local CPU-lean backend deps (no Docker image build):

```bash
make install-backend-cpu-lean
```

1) Start Ollama only, then validate OCR prerequisites:

```bash
make local-ollama-up
make local-ocr-ready
```

1) If the model is missing, pull it:

```bash
make pull-model
```

1) Start backend:

```bash
make backend
```

Or run backend with CPU-lean deps in one command:

```bash
make backend-cpu-lean
```

1) Start frontend in another terminal:

```bash
make frontend
```

1) Open `http://localhost:3000`.

### C) WSL + Ollama running on Windows host

If Ollama is installed on Windows and WSL uses NAT mode, `127.0.0.1` inside WSL may not reach Windows Ollama. Set `OLLAMA_HOST` to the Windows host IP from inside WSL:

```bash
export OLLAMA_HOST="http://$(ip route show | grep -i default | awk '{ print $3}'):11434"
```

Then run:

```bash
make backend
curl -fsS http://127.0.0.1:8000/api/health
```

The health response should show `"ollama_reachable": true`.

### D) CPU-only build and run workflow

Use this when you want deterministic CPU-only behavior and to avoid GPU runtime issues.

1) Build images in CPU mode:

```bash
make build-cpu
```

1) Start the CPU-only stack:

```bash
make up-cpu
```

1) Pull model and verify health:

```bash
make pull-model
make health
```

1) Open `http://localhost:3000`.

### E) CPU-lean build and run workflow (Docker)

Use this on resource-constrained hosts or unstable WSL/Docker environments. The `cpu-lean` backend dependency profile excludes heavy CUDA/torch wheels, producing a significantly smaller backend image.

1) Build cpu-lean images and start the full stack (prints service URLs when ready):

```bash
make up-cpu-lean-build
```

> This builds both images (backend with `cpu-lean` deps, frontend), starts all containers,
> waits for Ollama readiness, and prints the Frontend / Backend / Ollama URLs.
>
> For a clean rebuild without Docker layer cache, run the two steps separately:
>
> ```bash
> make build-cpu-lean-no-cache
> make up-cpu-no-build
> ```

1) Pull the OCR model into Ollama:

```bash
make pull-model
```

1) Verify health:

```bash
make health
```

1) Open `http://localhost:3000`.

## Acceleration Modes

Use `OLLAMA_ACCEL` to control runtime selection:

- `auto` (default): choose NVIDIA if available, else AMD if available, else CPU
- `nvidia`: force NVIDIA compose override
- `amd`: force AMD compose override
- `cpu`: force CPU-only compose

Examples:

```bash
make up OLLAMA_ACCEL=auto
make up OLLAMA_ACCEL=nvidia
make up OLLAMA_ACCEL=amd
make up OLLAMA_ACCEL=cpu
```

## Makefile Commands

Container workflow:

- `make up [OLLAMA_ACCEL=auto|cpu|nvidia|amd]` - start stack with image/container reuse-first behavior
- `make up-build [OLLAMA_ACCEL=auto|cpu|nvidia|amd]` - force rebuild then start stack
- `make up-no-build [OLLAMA_ACCEL=auto|cpu|nvidia|amd]` - start only from existing images (fails if missing)
- `make build [OLLAMA_ACCEL=auto|cpu|nvidia|amd]` - build service images with base-image pull
- `make build-no-cache [OLLAMA_ACCEL=auto|cpu|nvidia|amd]` - rebuild service images without cache
- `make up-cpu` - start CPU-only stack
- `make up-cpu-build` - force rebuild then start CPU-only stack
- `make up-cpu-no-build` - start CPU-only stack from existing images (no rebuild)
- `make build-cpu` - build CPU-only images
- `make build-cpu-no-cache` - rebuild CPU-only images without cache
- `make build-cpu-lean` - build CPU-only images with backend `cpu-lean` dependency profile
- `make build-cpu-lean-no-cache` - rebuild `cpu-lean` images without cache
- `make up-cpu-lean-build` - build `cpu-lean` images, then start CPU-only stack
- `make down` - stop stack
- `make restart` - restart stack
- `make logs` - follow logs
- `make ps` - service status
- `make disk-usage` - inspect Docker disk usage (`docker system df`)
- `make prune-safe` - prune only old/unused non-volume artifacts safely
- `make pull-model` - pull `glm-ocr:q8_0`
- `make health` - backend health check
- `make smoke-ocr SMOKE_FILE=/abs/path/file.png` - OCR smoke request
- `make urls` - print service URLs

Local dev workflow (non-containerized):

- `make install` - install backend/frontend dependencies
- `make install-backend-cpu-lean` - sync backend local deps with `cpu-lean` extra
- `make local-ollama-up` - start only the Ollama runtime container
- `make local-ollama-up-cpu` - start only the Ollama runtime container in CPU mode
- `make local-ocr-ready` - verify Ollama API + required model availability
- `make backend` - run FastAPI locally
- `make backend-cpu-lean` - sync `cpu-lean` backend deps then run FastAPI locally
- `make frontend` - run Bun frontend locally
- `make frontend-build` - build frontend bundle locally

## API Contract

### `POST /api/ocr`

Input: `multipart/form-data`

- `file` (required): image or PDF

Response:

```json
{
  "markdown": "...",
  "json_output": {},
  "latex": "",
  "image_links": [],
  "filename": "document.png",
  "duration_ms": 1234.56
}
```

### `GET /api/health`

```json
{
  "status": "ok",
  "model": "glm-ocr:q8_0",
  "ollama_reachable": true,
  "detail": "Model is reachable via Ollama."
}
```

## Verify GPU vs CPU at Runtime

After sending at least one OCR request, check processor placement:

```bash
docker compose exec ollama ollama ps
```

Interpretation (Processor column):

- `100% GPU` or mixed `CPU/GPU` => GPU is in use
- `100% CPU` => CPU fallback or forced CPU mode

## Troubleshooting

- If `make health` is degraded:
  - Ensure `make up` completed and Ollama is listening on `11434`
  - Run `make pull-model` again
  - For local dev: run `make local-ocr-ready` to verify API reachability and model availability
- If repeated builds consume too much disk:
  - Check footprint first with `make disk-usage`
  - Use `make prune-safe` (avoids volume deletion and avoids aggressive full prune)
  - Avoid routine use of `docker system prune -a` on unstable hosts
- If OCR returns `GLM-OCR could not reach Ollama ...`:
  - Confirm `OLLAMA_HOST` points to a reachable host/port from where backend runs
  - In WSL NAT mode with Windows Ollama, set `OLLAMA_HOST` to the Windows host IP (not always `127.0.0.1`)
- If Docker Desktop or WSL shows `Bus error`, `core dumped`, or `Segmentation fault`:
  - Update and restart WSL:

    ```bash
    wsl --update
    wsl --shutdown
    ```

  - Restart Docker Desktop, then retry `make up-cpu` first
  - Collect diagnostics when instability persists:

    ```bash
    docker desktop diagnose
    ```

  - Set WSL resource limits in `%UserProfile%\\.wslconfig`, then run `wsl --shutdown`:

    ```ini
    [wsl2]
    memory=8GB
    processors=4
    swap=8GB
    ```

- If NVIDIA mode fails:
  - Re-check NVIDIA Container Toolkit + Docker runtime config
- If AMD mode fails:
  - Re-check `/dev/kfd` and `/dev/dri` device availability on host
- If frontend cannot reach backend:
  - Ensure backend is healthy on `http://localhost:8000`
  - Keep `PUBLIC_API_BASE` at default unless using a non-localhost setup
