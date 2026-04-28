# iQAP Backend

FastAPI service for test execution, AI features, and APIs. Configuration: `app/core/config.py` (pydantic-settings). Secrets and overrides: `.env`.

## Prerequisites

- **Python 3.12** (recommended; matches CI)
- **PostgreSQL** for production-like runs; you can point `DATABASE_URL` at Postgres locally too
- **Git** (for pip installs that pull from VCS, if any)

All commands below assume your shell’s **current directory is this repo folder** (`iqap-backend/`).

## Setup steps (local)

1. **Create a virtual environment**

   ```bash
   python -m venv venv
   ```

2. **Activate it**

   - Linux / macOS: `source venv/bin/activate`
   - Windows (cmd): `venv\Scripts\activate.bat`
   - Windows (PowerShell): `venv\Scripts\Activate.ps1`

3. **Install dependencies**

   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

   Optional (formatters, linters, mypy):

   ```bash
   pip install -r requirements/dev.txt
   ```

4. **Configure environment**

   ```bash
   cp .env.sample .env
   ```

   Edit **`.env`**: set at least **`DATABASE_URL`**, **`SECRET_KEY`**, and LLM-related keys as described in **`.env.sample`**. Use PostgreSQL for real environments.

5. **Install Playwright browser (Chromium)**

   ```bash
   playwright install chromium
   ```

6. **Apply database migrations**

   ```bash
   alembic upgrade head
   ```

7. **Run the API (development)**

   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

8. **Check that it is up**

   Open or curl: **`http://localhost:8000/health`**

## Environment notes

- **`.env`** is loaded at startup; variables set by the process, Docker, or CI override file values.
- **`CORS_ORIGINS`**: comma-separated list when the frontend runs on another origin.

## CI and Docker

- Pipeline: **`.gitlab-ci.yml`**
- **Dockerfile** at repo root; **`entrypoint.sh`** runs **`alembic upgrade head`** then **`uvicorn`**. Set **`SKIP_DB_MIGRATIONS=1`** to skip migrations.

```bash
docker build -t iqap-backend .
docker run --rm -p 8000:8000 --env-file .env iqap-backend
```

Pass real secrets with **`--env-file`** or **`-e`** (do not rely on a sample `.env` inside the image for production).
