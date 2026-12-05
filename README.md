# NutriBot

A nutrition, meal, exercise and weight tracker built around Indian food. Log meals against a
176-item Indian food catalogue, track water, weight and exercise, and see your day as a plate with
three bowls (protein, carbs, fat) and a centre well (calories) that fill as you eat.

**Stack:** FastAPI · PostgreSQL · SQLAlchemy 2 (async) · Alembic · Redis · Celery ·
React 19 · TypeScript · Vite · TanStack Query · Docker Compose · nginx

## Testing

- **User test run:** tested by 20 users in a test run; no blocking issues were reported.
- **Backend:** 543 automated tests, 99% coverage.
- **Frontend:** typecheck, lint and 23 unit tests, plus Playwright browser suites against the real API
  (23 checks each in dev and production-style HTTPS mode, and 33 across every screen) with axe
  accessibility checks and layout checks at 390, 768 and 1440 px.
- **Not covered:** Google sign-in was tested against a local stand-in for Google's endpoints, not with
  live Google credentials. The Docker images have not been built in CI.

## Features

- Email/password and Google sign-in; onboarding with live calorie and macro targets
- Today dashboard: plate, week view, weight trend, water glass, exercise, streak
- Diary with meals by type, food search, custom foods, per-day water
- Exercise (estimated or user-entered calories) and weight logging with trend and advisories
- Profile and targets, with manual override or a return to the recommended numbers

## Quick start

```bash
cp .env.example .env
docker compose up --build        # web: http://localhost:3000, API + docs: http://localhost:8000/docs
docker compose run --rm api python -m scripts.seed_foods     # load the starter foods once
```

Without Docker (needs Python 3.12+, uv, Node 22, PostgreSQL and Redis):

```bash
uv sync && uv run alembic upgrade head
uv run uvicorn app.main:create_app --factory --reload        # API on :8000
cd frontend && npm ci && npm run dev                         # web on :5173, proxies /api to :8000
```

## Architecture

```text
app/            backend: API -> services -> repositories -> database (one direction only)
migrations/     Alembic (the schema changes only through migrations)
frontend/src/   api/ (typed client, generated from openapi.json), auth/, data/ (query hooks),
                components/, pages/
frontend/e2e/   Playwright scripts that start the real API and a fake Google, then drive Chromium
tests/          backend unit and integration tests
```

The browser only talks to its own origin: Vite in development and nginx in Docker forward `/api`
and `/health` to the API, so the Google sign-in cookie is first-party and no CORS entry is needed.

## Security

- Argon2id passwords; 15-minute JWT access tokens (kept in memory in the browser); opaque,
  rotating refresh tokens stored as hashes, with reuse detection that revokes the whole token family
- Per-account login lockout, global rate limit, request body limit, host check, security headers
- Google sign-in with PKCE, single-use state, nonce and a state cookie; ID tokens verified against
  Google's keys (RS256 only)
- Token validation fails closed if Redis is down; rate limiting fails open

## Frontend

```bash
cd frontend
npm run dev | build | lint | typecheck | test
npm run api:types        # regenerate src/api/schema.d.ts from ../openapi.json
node e2e/slice.mjs dev   # sign-in, session, refresh, errors, sign-out (also: prod)
node e2e/app.mjs         # every screen
```

The browser tests need Postgres, Redis, the backend `.venv` and Chromium.

## Deployment

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d
```

Put TLS in front (Caddy or a load balancer) and forward `X-Forwarded-Proto: https`. Set
`JWT_SECRET_KEY` (32+ characters), `POSTGRES_PASSWORD`, `ALLOWED_HOSTS`, `CORS_ORIGINS`,
`FRONTEND_BASE_URL`, SMTP settings, `TRUSTED_PROXIES` (the network the web container is on), and for
Google: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI=https://<domain>/auth/google/callback`
(also registered in Google Cloud Console). The API refuses to start in production without a strong
secret, explicit hosts and a real email backend.

## Notes

Calorie targets use Mifflin-St Jeor with safety floors and are estimates, not medical advice.
Adults 18+ only. 
