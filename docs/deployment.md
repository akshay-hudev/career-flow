# Deployment

| Part | Where | Source |
|---|---|---|
| API | Render web service `career-flow-api` (Docker, free plan) | `backend/Dockerfile`, `render.yaml` |
| Database | Neon PostgreSQL | `DATABASE_URL` on Render |
| Frontend | Vercel project `career-platform`, root directory `frontend` | `frontend/vercel.json` |
| Cache (optional) | Any Redis, e.g. Upstash free tier | `REDIS_URL` on Render |

## API (Render)

The image's entrypoint (`backend/docker-entrypoint.sh`) runs
`alembic -c backend/alembic.ini upgrade head` and then:

```
uvicorn backend.main:create_app --factory --host 0.0.0.0 --port $PORT \
  --proxy-headers --forwarded-allow-ips=* --no-access-log
```

`--proxy-headers` makes rate limits see the client IP from Render's proxy. Only
use `--forwarded-allow-ips=*` behind a trusted proxy.

Environment variables (see the README's configuration table for all of them):

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `DATABASE_URL` | Neon connection string (`postgres://…?sslmode=require`) |
| `SECRET_KEY` | 32+ random characters (`render.yaml` generates one) |
| `CORS_ORIGINS` | `https://career-platform-delta.vercel.app` (plus any other exact origins) |
| `JOB_PROVIDER` | `adzuna` with `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`, or `demo` |
| `GEMINI_API_KEY` | Google AI Studio key (optional; degraded mode without it) |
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
version. Downgrade is supported but cannot restore dropped data.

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
