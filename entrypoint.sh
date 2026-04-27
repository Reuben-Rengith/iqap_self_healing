#!/bin/sh
set -e
cd /app

if [ "${SKIP_DB_MIGRATIONS:-0}" != "1" ]; then
  alembic upgrade head
fi

exec uvicorn app.main:app --host "${BACKEND_HOST:-0.0.0.0}" --port "${BACKEND_PORT:-8000}"
