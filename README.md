# iQAP Backend

FastAPI service for test execution, AI features, and APIs used by the frontend. Settings live in `app/core/config.py` (pydantic-settings).

## Install (local)

From the **repository root** (this folder):

```bash
python -m venv venv
source venv/bin/activate   # Linux / macOS
venv\Scripts\activate      # Windows

pip install -r requirements.txt
pip install -r requirements/dev.txt   # optional: formatters, linters, mypy

cp .env.sample .env
# Edit .env: set DATABASE_URL (PostgreSQL), SECRET_KEY, LLM keys (see .env.sample)

playwright install chromium

alembic upgrade head

uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Use **PostgreSQL** for `DATABASE_URL` in real environments. Python **3.12** is the smoothest choice on Windows (see `requirements.txt`).

## Environment

- **`.env`** in this repo root is loaded at startup; **process / Docker / CI** env vars override it.
- **`CORS_ORIGINS`**: comma-separated list when the frontend is on another origin; defaults include local Vite URLs if unset.
- Frontend **`VITE_*`** variables belong only in the frontend repo, not here.

## CI / GitLab

Pipeline definition: **`.gitlab-ci.yml`** (lint, format, `code_quality`, mypy, tests with coverage, security templates, optional container push / ECS deploy). Tune job variables and rules in GitLab as needed.

## Docker

Image layout matches a typical service Dockerfile: **`requirements.txt`** install, **`PLAYWRIGHT_BROWSERS_PATH=/ms-playwright`**, copy **`alembic.ini`**, **`migrations/`**, **`app/`**, **`src/`**, **`adapters/`**, **`static/`**, seed **`.env`** from **`.env.sample`**, non-root **`appuser`**, **`entrypoint.sh`**.

**`entrypoint.sh`** runs **`alembic upgrade head`** then **`uvicorn`** (no `--reload`). Set **`SKIP_DB_MIGRATIONS=1`** to skip migrations. **`BACKEND_HOST`** / **`BACKEND_PORT`** default to `0.0.0.0` / `8000`.

```bash
docker build -t iqap-backend .
docker run --rm -p 8000:8000 --env-file .env iqap-backend
```

Override config with **`--env-file`** or **`-e`**; do not rely on the baked-in sample **`.env`** for real secrets. Health check: **`GET /health`** on port **8000** (align compose health checks with **`BACKEND_PORT`** if you change it).
