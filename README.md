# iQAP Backend

FastAPI application (Python) for test execution, AI features, and APIs consumed by the frontend.

## Is this folder enough on its own?

**Mostly, yes** for running the API: Python virtualenv, install requirements, PostgreSQL (or your `DATABASE_URL`), `.env`, then Uvicorn.

**Not included** in this folder: root `docker-compose*.yml`, `terraform-infra/`, root CI, and browser/OS dependencies documented in the main monorepo README (e.g. Playwright, shared memory for containers). After moving to a separate repo, replicate or reference those in your own ops docs.

## Environment variables

Settings are defined in `app/core/config.py` (pydantic-settings).

### How they are loaded

1. **`.env`** in the **backend project root** (same directory as `requirements.txt` / `Dockerfile`, i.e. where you run Uvicorn from in local dev). Pydantic loads this file once at import time.
2. **Process environment** variables (shell, Docker `environment:`, Kubernetes secrets, CI) **override** values from `.env`.

There is **no** loading of a parent repository’s `.env`; each backend repo is self-contained.

### What to set

1. Copy **`cp .env.sample .env`** in this directory.
2. Set at least **`DATABASE_URL`** and any keys required for your **`LLM_PROVIDER`** (e.g. `GROQ_API_KEY`).

Variables used only by **Docker Compose for Postgres** (`POSTGRES_USER`, etc.) stay in **compose** or infra config unless this app reads them.

### Migrating from one shared root `.env`

Copy every **backend-relevant** key into **`backend/.env`** in this repo (or inject them in deployment). Do not rely on a file above this directory.

### CORS

If the React app is served from a different origin than this API, set **`CORS_ORIGINS`** to a comma-separated list of allowed origins (see `.env.sample`). If unset, local Vite URLs remain the default.

## Run (development)

From the **`backend`** directory (with venv activated):

```bash
pip install -r requirements.txt
# Windows: set DATABASE_URL=...  or use .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Use `requirements/dev.txt` if you need test and dev tooling (see comments in `requirements.txt`).

## Splitting secrets from a shared monorepo `.env`

| Variable / group              | Stays on backend? |
|------------------------------|-------------------|
| `DATABASE_URL`, `SECRET_KEY` | Yes               |
| `GROQ_API_KEY`, other LLM keys | Yes               |
| `CORS_ORIGINS`               | Yes (when FE is another origin) |
| `VITE_*`                     | No — those belong in the **frontend** repo only |

The frontend should only receive the **public API base URL** via its own `VITE_API_URL`, not database or LLM secrets.

## Git ignore

This directory includes **`.gitignore`** for a **standalone backend repository**. If this tree still lives inside a monorepo, root and nested rules both apply.
