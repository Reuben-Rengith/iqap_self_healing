FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    SKIP_DB_MIGRATIONS=1

RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
        libnss3 \
        libnspr4 \
        libatk-bridge2.0-0 \
        libdrm2 \
        libxkbcommon0 \
        libxcomposite1 \
        libxdamage1 \
        libxrandr2 \
        libgbm1 \
        libxss1 \
        libasound2 \
        libpangocairo-1.0-0 \
        libgtk-3-0 \
        libpq5 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
COPY requirements/ ./requirements/

RUN pip install --upgrade pip && \
    pip install -r requirements.txt

RUN mkdir -p "${PLAYWRIGHT_BROWSERS_PATH}" && \
    playwright install chromium --with-deps

COPY alembic.ini .
COPY migrations/ ./migrations/
COPY app/ ./app/
COPY src/ ./src/
COPY adapters/ ./adapters/
COPY static/ ./static/
COPY .env.sample ./.env
COPY entrypoint.sh .

RUN chmod +x entrypoint.sh && \
    useradd -m -u 1000 appuser && \
    mkdir -p logs uploads && \
    chown -R appuser:appuser /app "${PLAYWRIGHT_BROWSERS_PATH}"

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health >/dev/null || exit 1

ENTRYPOINT ["./entrypoint.sh"]
