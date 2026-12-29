# Deployment

**Chosen for the MVP (Phase 3, 2026-12-24):** run locally and show a recorded demo video. Hosted model providers (Gemini or Groq free tiers) do the inference, so no GPU or large VM is needed. A public host is the documented next step below; it needs your own cloud account and a decision about exposing demo sign-in.

## 1. Environment variables

Copy `.env.example` to `.env` and replace every `change-me`. The app validates its settings at startup and exits with a clear message if one is missing or invalid.

| Variable | Used by | Notes |
|---|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `db`, `migrate` | Superuser for the database container; used only by the one-shot setup |
| `BRAIN_OWNER_PASSWORD` | `migrate` | Owns the schema; runs migrations |
| `BRAIN_APP_PASSWORD` | `app` | Least-privilege role: no DDL; `audit_log` is insert and select only |
| `SEED_USER_PASSWORD` | `migrate` | Password of the seeded demo users |
| `GEMINI_API_KEY` or `GROQ_API_KEY` | `app` | Chooses the cloud provider automatically; `LLM_PROVIDER` / `EMBEDDING_PROVIDER` override |
| `SESSION_COOKIE_SECURE` | `app` | Default `true`. Set `false` only for plain-HTTP local runs |
| `LOGIN_MAX_FAILURES`, `LOGIN_LOCKOUT_MINUTES` | `app` | Optional. Defaults 5 and 15: failed sign-ins per email before a lockout, and its length in minutes |
| `DEMO_MODE`, `DEMO_USER_PASSWORD` | `web` | One-click demo sign-in on `/login`. Leave unset on any public host |
| `APP_HOST_PORT`, `WEB_HOST_PORT`, `DB_HOST_PORT` | compose | Host ports, bound to 127.0.0.1 only (defaults 8010, 3110, 15432) |

The web app also reads `API_ORIGIN` (where FastAPI listens). Next.js reads its `/api/*` rewrite at build time, so in the container image `API_ORIGIN` is a build argument as well as a runtime variable.

## 2. Run the whole stack with Docker Compose

```bash
docker compose --profile web up --build -d   # db -> migrate (roles, schema, migrations, seed, catalog) -> app -> web
docker compose run --rm app python -m app.ingest corpus   # chunk and embed the corpus once (idempotent)
```

- UI: http://127.0.0.1:3110, API: http://127.0.0.1:8010, health: http://127.0.0.1:8010/health.
- `migrate` runs on every `up` and is idempotent; `app` starts only after it exits successfully.
- Without `--profile web` only `db`, `migrate` and `app` start (the previous default).
- Both images are multi-stage, run as non-root users and have health checks. CI builds both on every push.

## 3. Run without containers (how the demo was recorded)

```bash
docker compose up -d db                       # database only
uv run python -m app.db.manage setup          # roles, schema, migrations, seed users, catalog
uv run python -m app.ingest corpus            # embeddings with the configured provider
uv run uvicorn app.main:app --port 8000       # API
cd web && npm ci && npm run build && npm run start   # UI on http://localhost:3100 (proxies /api/* to :8000)
```

## 4. Smoke test after a deploy

1. `GET /health` returns 200 with the database and providers ready.
2. Sign in as a seeded user. The session cookie is `HttpOnly` and `SameSite`, and `Secure` whenever `SESSION_COOKIE_SECURE` is true.
3. Ask a question from the corpus: the answer is `answered` with at least one citation.
4. Open **Security** and run the three live probes: every citation must be readable by the user.
5. Sign in as an auditor, open **Audit Ledger** and press **Verify Chain Integrity**.
6. Check the logs: JSON lines with `request_id` and `level`, and no question text, answers, emails, cookies or keys (`grep -ci "@\|set-cookie\|AIza"` should print 0).

## 5. Public host (next step, not done)

1. **Database:** any host that runs the `paradedb/paradedb:0.27.1-pg18` image with a persistent volume. A managed Postgres without `pg_search` will not work. ParadeDB lists Render, Fly.io, Railway and DigitalOcean.
2. **API:** the root `Dockerfile` image with `DATABASE_URL` (brain_app role), a provider key, and `SESSION_COOKIE_SECURE=true`. Run the `migrate` command once per release before starting it.
3. **Web:** the `web/Dockerfile` image built with `--build-arg API_ORIGIN=<internal API URL>`, behind HTTPS.
4. **Before going public:**
   - Leave `DEMO_MODE` off, or reset the seeded passwords.
   - Rotate the provider key.
   - Remember that questions and retrieved passages are sent to the model provider (ARCHITECTURE D11).
   - Login throttling is on by default (S3: 5 failed sign-ins per email in 15 minutes lock that email for 15 minutes). A per-IP limit at the proxy or host is still worth adding, because the per-email lock can be triggered on purpose (ARCHITECTURE §9).
