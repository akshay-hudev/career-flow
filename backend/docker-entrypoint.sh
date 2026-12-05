#!/bin/sh
# Apply migrations, then start the API. Used as the Docker CMD and as the
# start command on Render's native Python runtime.
#
# Render's free plan has no pre-deploy hook, so migrations run here. That is
# safe with a single instance; with several instances, run
# `alembic upgrade head` as a separate release step and set RUN_MIGRATIONS=false.
set -eu

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  alembic -c backend/alembic.ini upgrade head
fi

# X-Forwarded-For is handled inside the app, which trusts only the proxy
# networks in TRUSTED_PROXIES (backend/proxy.py), so uvicorn's own proxy
# handling is switched off instead of being configured a second time.
exec uvicorn backend.main:create_app --factory \
  --host 0.0.0.0 --port "${PORT:-8000}" \
  --no-proxy-headers \
  --no-access-log
