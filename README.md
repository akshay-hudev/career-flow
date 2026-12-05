# CareerFlow

A job-search assistant: upload a PDF resume, search job listings, and see every
listing ranked by how closely it matches the resume, with the skills you have and
the ones you are missing. For any listing you can get resume suggestions,
interview tips and a cover-letter draft, practise a mock interview, and track
applications from "saved" to "offer".

- **Live app:** https://career-platform-delta.vercel.app
- **API:** https://career-flow-api-eie4.onrender.com (`/docs` for OpenAPI)
- The API runs on Render's free plan, which sleeps after about 15 idle minutes.
  The first request after that takes up to a minute; the app shows a
  "waking up the server" banner and retries automatically.

## Contents

- [Architecture](#architecture)
- [How ranking works](#how-ranking-works)
- [Data model](#data-model)
- [Design decisions and trade-offs](#design-decisions-and-trade-offs)
- [Failure modes](#failure-modes)
- [API](#api)
- [Running locally](#running-locally)
- [Configuration](#configuration)
- [Testing and CI](#testing-and-ci)
- [Deployment](#deployment)
- [Known limitations](#known-limitations)

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>React 18 + TypeScript SPA<br/>Vercel] -->|HTTPS, Bearer JWT| API

    subgraph API[FastAPI on Render]
        MW[Middleware<br/>trusted-proxy client IP · request ID · access log · body-size limit · CORS]
        R[Routers<br/>auth · resume · jobs · match · interview · health]
        S[Services<br/>resume parser · TF-IDF matcher · job search · guidance]
        MW --> R --> S
    end

    S -->|SQLAlchemy 2 + psycopg 3| PG[(PostgreSQL<br/>Neon)]
    S -->|optional| RD[(Redis<br/>cache + rate-limit counters)]
    S -->|httpx, timeout + retries| AZ[Adzuna jobs API]
    S -->|google-genai async, timeout + retries| GM[Gemini]
```

A typical session:

1. `POST /api/v1/resume/upload`: the PDF's magic bytes and size are checked, pdfplumber
   extracts the text in a worker thread, keyword rules find skills, education,
   experience and a summary section, and Gemini writes a short summary.
2. `POST /api/v1/jobs/search` with `resume_id`: listings come from Adzuna (cached), and are
   ranked against the resume in one TF-IDF space (below). Each result carries
   `match_score`, `matched_skills` and `missing_skills`.
3. `POST /api/v1/match/advice`: local skill matching plus Gemini suggestions, interview tips
   and a cover-letter draft for one listing.
4. `POST /api/v1/jobs/save` and `PATCH /api/v1/jobs/saved/{id}/status`: the application tracker.
5. `POST /api/v1/interview/questions` and `/evaluate`: mock interview.

Code layout:

```
backend/
  main.py            app factory (uvicorn backend.main:create_app --factory)
  config.py          settings, validated at startup
  observability.py   JSON logs, request IDs, body-size limit
  errors.py          error types and the single error response shape
  rate_limit.py      fixed-window limits (Redis or in-memory)
  proxy.py           client IP from X-Forwarded-For, trusting only known proxies
  repository.py      owner-scoped queries
  routers/           HTTP layer
  services/          skills, resume_parser, semantic_matcher, job_search, cache, llm, guidance
  alembic/           migrations 001 (initial) and 002 (constraints, indexes, cleanup)
  tests/             pytest suite (PostgreSQL)
frontend/src/
  api/               typed client, cold-start monitor
  components/        UI primitives, job card, advice dialog, layout
  pages/             landing, auth, dashboard, resumes, jobs, tracker, interview
```

## How ranking works

For each search, one `TfidfVectorizer` is fitted on the corpus
`[resume, job_1 … job_n]` (title + description), and the resume row is compared
with every job row using `sklearn.metrics.pairwise.cosine_similarity`. The score
shown is that cosine × 100.

- All vectors share one vocabulary and one set of IDF weights, so the comparison
  is meaningful. Nothing is persisted: a vector fitted for one search means nothing
  in another.
- A new vectorizer is created per request, so concurrent requests cannot interfere.
- `sublinear_tf` dampens keyword stuffing; unigrams and bigrams keep phrases such
  as "machine learning" and "spring boot".
- It is lexical similarity. It does not know that "k8s" and "Kubernetes" are
  related unless both appear. Skills are therefore also matched separately
  against a curated list of about 60 skills with synonyms (`services/skills.py`),
  which is what the "you have / missing" badges show.

The previous implementation fitted a vectorizer per document and zero-padded the
vectors to equal length, so index *i* meant a different word in each vector. The
regression tests in `backend/tests/test_semantic_matcher.py` pin the corrected
behaviour: a Python resume ranks a Python job first with a clear margin, and a job
with no shared vocabulary scores 0 (the old code gave it 71.8).

## Data model

```mermaid
erDiagram
    users ||--o{ resumes : owns
    users ||--o{ saved_jobs : owns
    resumes |o--o{ saved_jobs : "ranked with (SET NULL on delete)"

    users {
        int id PK
        string email UK "lower-cased"
        string name
        string hashed_password "bcrypt; NULL only for legacy rows"
        timestamptz created_at
    }
    resumes {
        int id PK
        int user_id FK "ON DELETE CASCADE"
        string filename
        text raw_text
        json parsed_data "skills, education, experience, summary"
        float completeness_score "CHECK 0-100"
        timestamptz uploaded_at
    }
    saved_jobs {
        int id PK
        int user_id FK "ON DELETE CASCADE"
        int resume_id FK "nullable"
        string job_external_id "UNIQUE with user_id"
        string title
        text description
        float match_score "CHECK 0-100"
        enum status "saved|applied|interviewing|offered|rejected"
        text notes
        timestamptz saved_at
        timestamptz applied_at
    }
```

Indexes: `(user_id, uploaded_at)` on resumes and `(user_id, saved_at)` on
saved_jobs serve the list queries and cover the `user_id` foreign keys;
`saved_jobs.resume_id` is indexed so deleting a resume does not scan the table;
`UNIQUE(user_id, job_external_id)` prevents duplicate saves.

Migrations are hand-written Alembic revisions. `002_constraints_indexes_cleanup`
de-duplicates existing saved jobs before adding the unique constraint, fixes
foreign keys (deleting a resume used to fail with a foreign-key error), drops the
non-comparable `embedding_json` column and the never-used `job_searches` table, and
renames `ats_score` to `completeness_score`.

## Design decisions and trade-offs

| Decision | Why | Cost |
|---|---|---|
| TF-IDF per request instead of embeddings | Explainable, no model download, a few ms per search, easy to test | Lexical only; synonyms are handled by the skill list, not the score |
| Plain service functions for guidance, no agent framework | The flow is fixed (parse, search, rank, advise), so a framework added indirection without control-flow benefits. An earlier LangGraph pipeline that the UI never called was removed | No built-in tracing UI |
| `degraded: true` instead of silent fallbacks | Users and logs can tell model output from built-in text. A failed evaluation returns no score rather than a made-up one | The UI has to handle two shapes of content |
| Job provider is explicit (`JOB_PROVIDER=adzuna\|demo`) | Production never shows sample listings by accident; Adzuna failures return 503 | Without Adzuna keys, production needs `JOB_PROVIDER=demo`, which labels every result as sample data |
| Redis optional, in-process TTL cache otherwise | One less paid service on a free deployment; Redis errors fall back per call instead of failing requests | Without Redis, cache and rate limits are per process and reset on restart |
| Sync SQLAlchemy, async only where it matters | DB queries are short; LLM and Adzuna calls are long and run on the event loop with timeouts. DB work in async endpoints runs in the threadpool | Two concurrency styles in one codebase |
| Fixed-window rate limits | Simple, one Redis round trip | Up to 2× the limit across a window boundary |
| X-Forwarded-For read only from listed proxies (`TRUSTED_PROXIES`: Render's private network, Cloudflare's ranges); the client is the right-most entry that is not a proxy | Proxies append, so the left part of the header is whatever the client sent; taking it would let a client pick its own IP and dodge per-IP limits. Done in the app, with uvicorn's own proxy handling off, so tests cover the rule | Render's header shape is observed, not documented, so it is re-checked with a forged header after deploys (`LOG_FORWARDING_HEADERS`); the Cloudflare list needs refreshing if Cloudflare adds ranges |
| JWT in `localStorage`, 24 h expiry, no refresh token | Simple cross-origin setup (Vercel + Render) without cookies or CSRF handling | A token stolen through XSS is valid until expiry; there is no server-side revocation |
| Migrations run in the start script | Render's free plan has no pre-deploy hook | Unsafe with several instances starting at once (set `RUN_MIGRATIONS=false` and run them as a release step) |
| Settings default to production | A missing variable fails closed: weak `SECRET_KEY`, wildcard CORS or missing Adzuna keys stop startup | Local development needs `APP_ENV=development` |

## Failure modes

| Failure | Behaviour |
|---|---|
| API asleep (Render free plan) | The SPA polls `/health`, shows a banner with elapsed time, then sends the queued request; platform 502/503 responses are retried once, and so are network errors and 504s except for uploads, saves and sign-ups (which the API may already have applied); after 2 minutes it shows "not responding" with a retry button |
| Gemini slow, rate-limited or down | Each attempt is limited to `LLM_TIMEOUT_SECONDS` (15 s); timeouts, 429, 5xx and invalid JSON are retried with jittered backoff up to `LLM_MAX_ATTEMPTS` (2); then `degraded: true` with rule-based content and a notice. 400/403 are not retried |
| Gemini returns malformed or out-of-range JSON | Rejected by Pydantic and treated as a failure (retry, then degraded) |
| `GEMINI_API_KEY` not set | Startup warning; guidance endpoints answer in degraded mode |
| Adzuna down or erroring | Up to 2 attempts for 5xx/429/network errors; then `503 job_provider_unavailable`. No fake jobs |
| Redis down | Logged; cache and rate limits fall back to process memory for that call; `/ready` reports it but stays ready |
| PostgreSQL down | `/ready` returns 503; `/health` stays 200 (liveness) |
| Concurrent duplicate save | The unique constraint rejects the second insert; the API returns `409 already_saved` |
| Oversized or fake upload | 413 before parsing (body-size middleware and streaming read); non-PDF bytes 415; PDFs without a text layer 422 |
| Unhandled exception | Logged with stack trace and request ID; client gets a generic 500 with the same request ID |

All errors use one shape:

```json
{"error": {"code": "not_found", "message": "Resume not found.", "details": null}, "request_id": "3f2a…"}
```

## API

Interactive docs: `/docs`. All routes except auth and health need `Authorization: Bearer <token>`.

| Method | Path | Notes | Rate limit |
|---|---|---|---|
| GET | `/health` | Liveness | |
| GET | `/ready` | Database check, cache backend | |
| POST | `/api/v1/auth/register` | 201, returns token | 5 / 10 min per IP |
| POST | `/api/v1/auth/login` | | 10 / min per IP |
| GET | `/api/v1/auth/me` | | |
| POST | `/api/v1/resume/upload` | PDF, max 5 MB, 10 pages | 10 / 10 min per user |
| GET | `/api/v1/resume/list` | Newest first | |
| GET, DELETE | `/api/v1/resume/{id}` | Owner only (404 otherwise) | |
| POST | `/api/v1/jobs/search` | `{query, location, results, resume_id?}` | 30 / min per user |
| POST | `/api/v1/jobs/save` | 201, 409 if already saved | |
| GET | `/api/v1/jobs/saved?status=` | | |
| PATCH | `/api/v1/jobs/saved/{id}/status` | `{status, notes?}` | |
| DELETE | `/api/v1/jobs/saved/{id}` | | |
| POST | `/api/v1/match/advice` | Score, skills, suggestions, cover letter | 20 / 10 min per user (shared LLM budget) |
| POST | `/api/v1/interview/questions` | 1–10 questions | shared LLM budget |
| POST | `/api/v1/interview/evaluate` | 0–10 score or `null` when degraded | shared LLM budget |

Other users' resources always return 404, never 403, so IDs cannot be probed.

## Running locally

Requirements: Python 3.12, Node 22, Docker.

```bash
# 1. Database, Redis and the API (auto-reload) in Docker
cp .env.example .env            # JOB_PROVIDER=demo works without any API keys
docker compose up --build       # API on http://localhost:8000

# 2. Frontend
cd frontend
npm ci
npm run dev                     # http://localhost:5173, proxies /api to :8000
```

Without Docker for the API:

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r backend/requirements-dev.txt
export APP_ENV=development DATABASE_URL=postgresql://postgres:postgres@localhost:5432/careerflow JOB_PROVIDER=demo
alembic -c backend/alembic.ini upgrade head
uvicorn backend.main:create_app --factory --reload
```

Dependencies are pinned. To change one, edit `backend/requirements.in` and run
`uv pip compile backend/requirements.in --universal --python-version 3.12 -o backend/requirements.txt`
(and the same for `requirements-dev.in`).

## Configuration

Settings are read from the environment (and `.env`) and validated at startup.

| Variable | Default | Notes |
|---|---|---|
| `APP_ENV` | `production` | `development`, `test` or `production`. Production enforces the checks below |
| `DATABASE_URL` | required | `postgres://` and `postgresql://` URLs are normalised to psycopg 3 |
| `SECRET_KEY` | required in production | JWT signing key, 32+ random characters. In development a random key is generated per process |
| `CORS_ORIGINS` | required in production | Comma-separated or JSON list of exact origins; `*` is rejected. Development defaults to `http://localhost:5173` |
| `ACCESS_TOKEN_TTL_MINUTES` | `1440` | |
| `JOB_PROVIDER` | `adzuna` | `adzuna` or `demo` (sample listings, labelled in API and UI) |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | none | Required when `JOB_PROVIDER=adzuna` in production |
| `ADZUNA_COUNTRY` | `in` | Two-letter Adzuna country code |
| `GEMINI_API_KEY` | none | Without it, guidance runs in degraded mode |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | `gemini-2.5-flash` returns 404 for new API keys. In two small probes on 2026-12-05, `gemini-3.5-flash` took 20–22 s (over the 15 s timeout) and `-lite` 2–4 s |
| `LLM_TIMEOUT_SECONDS` | `15` | Per attempt |
| `LLM_MAX_ATTEMPTS` | `2` | Including the first try |
| `REDIS_URL` | none | Enables the shared cache and rate-limit counters |
| `CACHE_TTL_SECONDS` | `3600` | Job search cache |
| `RATE_LIMIT_ENABLED` | `true` | |
| `TRUSTED_PROXIES` | loopback, `10.0.0.0/8`, Cloudflare ranges | IPs or CIDRs whose `X-Forwarded-For` is read; `*` is rejected (see `backend/proxy.py`) |
| `LOG_FORWARDING_HEADERS` | `false` | Logs each request's raw forwarding headers, to check what a platform's proxy sends |
| `FORWARDED_ALLOW_IPS` | set by the platform | Read by uvicorn itself. Must not be `*` unless uvicorn runs with `--no-proxy-headers`; the app warns at startup |
| `MAX_UPLOAD_BYTES` | `5242880` | |
| `JOB_SEARCH_TIMEOUT_SECONDS` | `10` | Adzuna HTTP timeout |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | `5`, `5` | Keep small for Neon's free tier |
| `BCRYPT_ROUNDS` | `12` | Tests use 4 |
| `LOG_LEVEL`, `LOG_JSON` | `INFO`, `true` | JSON lines include `request_id` |
| `RUN_MIGRATIONS` | `true` | Read by `backend/docker-entrypoint.sh` |
| `VITE_API_URL` (frontend build) | empty | API origin without trailing slash; empty in development (Vite proxy) |

**Which cache runs in production:** the in-process cache, unless `REDIS_URL` is
set on the Render service. The same applies to rate-limit counters.

## Testing and CI

```bash
# Backend: needs a disposable PostgreSQL database (its public schema is dropped).
docker run -d -p 55432:5432 -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=careerflow_test postgres:16-alpine
cd backend
TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:55432/careerflow_test \
TEST_REDIS_URL=redis://localhost:6379/0 \
python -m pytest --cov            # Redis tests are skipped if TEST_REDIS_URL is unset
ruff check . && ruff format --check . && mypy .

# Frontend
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
```

What the backend suite covers (136 tests; 98% line coverage of `backend/`, measured
locally with PostgreSQL 16 and Redis 7):

- The schema comes from `alembic upgrade head`, not `create_all`. One test compares
  the models with the migrated database (no drift); another applies 002 to legacy
  rows (duplicates, NULL ids) and runs a full downgrade/upgrade.
- No test overrides authentication. Negative cases: missing, malformed, expired and
  forged tokens, a deleted user, a legacy password-less account; user B gets 404 for
  every one of user A's resumes and saved jobs.
- Ranking quality (see above), upload validation (magic bytes, size cap, corrupt
  and text-less PDFs, filename sanitising), duplicate saves, LLM success / failure /
  invalid output, retry and timeout policy (including that a slow model call does not
  block the event loop), Adzuna normalisation and retries, cache keys and Redis
  fallback, rate limits, readiness, CORS, error shape.
- Client IP resolution, including the exact header Render delivered for a forged
  request: forged entries are ignored, Cloudflare hops are skipped, an untrusted peer
  cannot set the header, and rotating forged values does not get past the login limit.

The frontend has 15 Vitest tests (cold-start monitor, retry rules, error mapping, job card and
degraded advice rendering).

CI (`.github/workflows/ci.yml`) runs on every pull request:

1. **Backend:** ruff, mypy `--strict`, Alembic upgrade → downgrade → upgrade on a
   PostgreSQL service container, then pytest against PostgreSQL and Redis with
   coverage (fails below 90%; the measured value is written to the job summary).
2. **Frontend:** `npm ci`, ESLint (including jsx-a11y), `tsc`, Vitest, production build.
3. **Docker:** builds the image, starts it with production settings against
   PostgreSQL, checks `/health`, `/ready`, a real sign-up (proves migrations ran) and
   a 401, and checks that the app refuses to start without `SECRET_KEY`/`CORS_ORIGINS`.

## Deployment

See [docs/deployment.md](docs/deployment.md). In short: the API runs on Render's
native Python runtime (free plan), installing `backend/requirements.txt` and
starting through `backend/docker-entrypoint.sh` (migrations, then uvicorn), the
same script the Docker image in `backend/Dockerfile` runs. The database is Neon
PostgreSQL, and the frontend is the `frontend/` directory on Vercel with
`VITE_API_URL` set to the Render URL.

## Known limitations

- Ranking is lexical TF-IDF; it does not understand meaning, seniority or location.
- Skill detection uses a fixed list of about 60 skills.
- The "section completeness" score only checks which resume sections were found.
  It is not an applicant-tracking-system score.
- Scanned (image-only) PDFs are rejected; there is no OCR. Multi-column layouts may
  extract in a scrambled order.
- No refresh tokens or token revocation; no e-mail verification or password reset.
- Without `REDIS_URL`, cache and rate limits are per process and reset on restart.
- List endpoints are not paginated (per-user lists are small).
- Job search uses Adzuna's India endpoint by default (`ADZUNA_COUNTRY`).
- The free Render plan sleeps when idle, so the first request can take up to a minute.

The slides in `docs/presentation/` describe the first version of the project and
are kept for reference only.
