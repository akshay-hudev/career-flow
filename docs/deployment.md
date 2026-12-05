# Deployment

| Part | Where | Source |
|---|---|---|
| API | Render web service `career-flow-api`, native Python 3.12 runtime, free plan | `render.yaml`, `backend/docker-entrypoint.sh` |
| Database | Neon PostgreSQL | `DATABASE_URL` on Render |
| Frontend | Vercel project `career-platform`, root directory `frontend` | `frontend/vercel.json` |
| Cache (optional) | Any Redis, e.g. Upstash free tier | `REDIS_URL` on Render |

## API (Render)

- Build command: `pip install -r backend/requirements.txt` (Python version from `.python-version`).
- Start command: `sh backend/docker-entrypoint.sh`, which runs
  `alembic -c backend/alembic.ini upgrade head` and then
  `uvicorn backend.main:create_app --factory --host 0.0.0.0 --port $PORT --no-proxy-headers --no-access-log`.
  The Docker image (`backend/Dockerfile`, used by CI and `docker compose`) runs the
  same script.

### Client IPs behind Render

Requests reach the app through Cloudflare and Render's load balancer, which connects
from Render's private network (`10.0.0.0/8`). The app (`backend/proxy.py`) reads
`X-Forwarded-For` only when the direct peer is in `TRUSTED_PROXIES`, and
`FORWARDED_CLIENT_ENTRY` says which entry is the client:

- `first` on Render. Measured on 2026-12-05: a request sent with
  `X-Forwarded-For: 203.0.113.7` arrived with the caller's real address first and
  `203.0.113.7` after it. Taking the right-most untrusted entry there would let a client
  pick its own IP.
- `nearest-untrusted` (the default) behind proxies that append, such as nginx or
  Cloudflare in front of the app: the right-most entry that is not a trusted proxy.

Uvicorn's own proxy handling is turned off so the rule is applied once.
`--forwarded-allow-ips=*` is not used: it trusts every peer, which is spoofable as
soon as anything other than Render's edge can reach the app or the proxy appends.

To check a deployment, send a forged header and look at the `client_ip` field of the
`request` log line for that request id; it must be your real address:

```
curl -s -o /dev/null -H "X-Forwarded-For: 203.0.113.7" -H "X-Request-ID: xff-check-0001"   https://career-flow-api-eie4.onrender.com/health
```

Environment variables (see the README's configuration table for all of them):

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `FORWARDED_CLIENT_ENTRY` | `first` |
| `DATABASE_URL` | Neon connection string (`postgres://…?sslmode=require`) |
| `SECRET_KEY` | 32+ random characters (`render.yaml` generates one) |
| `CORS_ORIGINS` | `https://career-platform-delta.vercel.app` (plus any other exact origins) |
| `JOB_PROVIDER` | `adzuna` with `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`, or `demo` (the live service uses `demo` until Adzuna keys are added) |
| `GEMINI_API_KEY` | Google AI Studio key (optional; degraded mode without it) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` (the default) |
| `REDIS_URL` | optional |

The app refuses to start in production if `SECRET_KEY` is weak, `CORS_ORIGINS` is
missing or `*`, or `JOB_PROVIDER=adzuna` without keys. The previous configuration
used `DEBUG=false`; that variable is no longer read.

Health checks: Render's `healthCheckPath` is `/health` (liveness, no
dependencies). `/ready` additionally checks the database and is the endpoint to
use for monitoring.

Migrations: `002_constraints_indexes_cleanup` removes duplicate saved jobs
(keeping the earliest), clears match scores saved by the old ranking code, drops
`resumes.embedding_json` and the unused `job_searches` table, and renames
`resumes.ats_score`. Take a Neon branch or backup before the first deploy of this
version. Downgrade is supported but cannot restore dropped data. For the production
rollout, the Neon branch `pre-migration-002-backup` was created from `main` first,
and the migration was rehearsed on a second, throwaway branch copy of production.

With more than one instance, set `RUN_MIGRATIONS=false` and run the migration as
a separate release step so instances do not race.

## Frontend (Vercel)

- Root directory: `frontend`; build command `npm run build`; output `dist`.
- `VITE_API_URL` = the Render service origin, no trailing slash
  (for example `https://career-flow-api-eie4.onrender.com`).
- `vercel.json` rewrites all paths to `index.html` for client-side routing.

## Security notes

- Passwords: bcrypt (12 rounds); login runs a dummy hash for unknown e-mails so
  timing does not reveal which accounts exist.
- Tokens: HS256 JWT with `exp`, `iat` and `typ`, 24-hour lifetime, stored in
  `localStorage` (see the README's trade-offs table).
- Authorization: every query is scoped to the caller; other users' IDs return 404.
- Input limits: request bodies above 5 MB + 64 KB are rejected before parsing;
  uploads must start with `%PDF-`; PDFs are limited to 10 pages; filenames are
  sanitised; text fields have length limits.
- Abuse: per-IP limits on sign-up and login, per-user limits on uploads, search and
  LLM endpoints.
- Errors never include internal exception text; validation errors never echo
  submitted values.
- Prompt injection: resume and job text are fenced and labelled as untrusted data
  in prompts; model output is schema-validated and only shown to the same user.
- Secrets live only in the hosting platforms' environment settings; `.env` is
  git-ignored.
