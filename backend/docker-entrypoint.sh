#!/bin/sh
# Apply migrations, then start the API.
#
# Render's free plan has no pre-deploy hook, so migrations run here. That is
# safe with a single instance; with several instances, run
# `alembic upgrade head` as a separate release step and set RUN_MIGRATIONS=false.
set -eu

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  alembic -c backend/alembic.ini upgrade head
fi

# --proxy-headers: trust X-Forwarded-For from the platform's proxy so rate
# limits see the real client IP. Only safe behind a trusted proxy (Render).
exec uvicorn backend.main:create_app --factory \
  --host 0.0.0.0 --port "${PORT:-8000}" \
  --proxy-headers --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}" \
  --no-access-log
