# Enterprise AI Brain

A permission-aware question-answering service over company documents. Every answer comes only from documents the asking user may read, cites its sources inline, or says there is not enough evidence; every question lands in a tamper-evident audit log.

> **Status:** MVP tasks T00–T11 are done (see [docs/TASKS.md](docs/TASKS.md)). Still open: the recall benchmark on user-written questions (T12), the full end-to-end leak and injection suite (T13), the latency/token benchmark (T14) and a hardening pass (T15). No hosted demo yet.

## The problem

A normal RAG chatbot searches every document and filters later, if at all, so it can quote a salary sheet to someone who should never see it. Here the access check is part of the ranking SQL: restricted text never reaches the search ranking, the language model, or the answer.

## Architecture

```mermaid
flowchart LR
    B["Browser"] --> WEB["Next.js (web/)<br/>/api/* rewrite, one origin"]
    WEB --> API["FastAPI<br/>auth, CSRF, roles"]
    MC["MCP client"] -->|"stdio JSON-RPC,<br/>scoped token"| MCP["app/mcp_server.py"]
    API --> ANS["Answerer<br/>strict JSON, inline [n] citations"]
    API --> RET
    MCP --> RET["Hybrid retrieval<br/>BM25 + vector, RRF k=60"]
    ANS --> RET
    RET --> ACC["access.py<br/>(only reader of chunks)"]
    ACC -->|"tenant + ACL filter<br/>inside the ranking SQL"| DB[("Postgres (ParadeDB)<br/>pg_search + pgvector")]
    API --> AUD["Audit writer"] -->|"INSERT only,<br/>SHA-256 hash chain"| DB
    ANS -->|chat| LLM["Gemini / Groq / Ollama"]
    RET -->|embed query| LLM
```

- **One enforcement point.** `app/retrieval/access.py` is the only module allowed to read the `chunks` table; an architecture test fails the build otherwise. BM25 and vector search both run inside the same `tenant_id + acl_set_id = ANY(allowed)` filter, before ranking.
- **Grounded answers.** At most 6 passages go to the model with a strict JSON schema. Inline `[n]` markers are validated against the passages actually sent; an answer with no valid citation becomes "not enough evidence". Passage text is delimited and treated as untrusted.
- **Admin changes are immediate and previewed.** Permissions are loaded from the database on every request. The Blast-Radius Simulator shows who gains or loses which documents before an access change is applied.
- **Tamper-evident audit.** A database trigger hash-chains every row per tenant; the app role can only insert and select. Auditors verify the chain in one click.
- **MCP.** A read-only `search_enterprise_brain` tool for MCP clients, authenticated with a token that is never valid as a web session and is checked on every call.

Full design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Scope: [docs/PRD.md](docs/PRD.md).

## Key trade-offs

| Chose | Over | Why |
|---|---|---|
| ParadeDB (BM25 + pgvector in Postgres) | A separate search engine or vector DB | One place to enforce access, no index sync |
| Exact vector scan | HNSW index | Guaranteed filter-before-rank; fast enough at this scale |
| Server-side sessions | JWT | Instant revocation, no stale roles or groups |
| Inline `[n]` markers as the citation source of truth | The model's separate citation list | The two disagreed in practice; markers are what users click |
| Company-wide "restricted chunks" count | A per-question count | A per-question count would let users probe for hidden topics |
| Hand-written stdio JSON-RPC for MCP | The MCP SDK | Four methods do not justify a new dependency tree |
| Cloud models (Gemini default) with Ollama optional | Local models only | Local inference was too slow on the dev laptop; trade-off: passages leave the machine |

## Verified results

Measured, with the run or command recorded in [docs/WORKLOG.md](docs/WORKLOG.md):

- **Leak matrix (CI, every push):** 14 users × 133 probes = 1,862 searches in each of BM25, vector and hybrid mode; **0 leaks**.
- **Test suite (CI):** 473 tests passed (unit + integration on a real ParadeDB service container).
- **Indexing and live answers:** 603 chunks indexed in 366 s; 6 of 6 live security probes passed (see below).

Recall@10 and end-to-end latency are **not measured yet** (T12, T14).

## Live verification

Run on 2026-12-24 on the dev laptop against the local stack (ParadeDB in Docker, API on :8000), with Gemini `gemini-embedding-001` (768 dimensions) and `gemini-3.5-flash-lite`:

- **Indexing** (`uv run python -m app.ingest corpus`): 100 documents → **603 chunks** in **366 s**. Of that, 250 s were back-off waits after 14 HTTP 429 responses from the Gemini free tier; the 100 embedding calls took 103 s in total (p50 1.02 s, p95 1.45 s per document).
- **Live probes** (the 3 Security-page probes sent to `POST /api/query`, as an HR employee and as an employee with no groups): **6 of 6 passed**. The authorized question was answered with 1 citation from a readable document; the cross-tenant and prompt-injection probes abstained (`model_abstained`) with 0 citations. Server-side totals 1.05–5.07 s per question, almost all of it the model call.
- One Gemini call returned HTTP 503 during the first pass; the API answered 503 and wrote an `error` audit row, and the rerun passed.
- Audit chain verified intact afterwards (85 rows for the tenant).

This is a smoke test on one machine, not a benchmark: p50/p95 latency and token counts belong to T14.

## Local setup

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24, Docker.

```bash
cp .env.example .env            # set passwords and GEMINI_API_KEY (or GROQ_API_KEY, or use Ollama)
docker compose up -d db         # ParadeDB on 127.0.0.1:15432
uv sync
uv run python -m app.db.manage setup     # roles, migrations, seed users, document catalog
uv run python -m app.ingest corpus       # chunk + embed the 100-document corpus (idempotent)
uv run uvicorn app.main:app --port 8000  # API

cd web && npm ci
cp .env.example .env.local      # API_ORIGIN, DEMO_USER_PASSWORD (= SEED_USER_PASSWORD)
npm run dev                     # http://localhost:3100, with the demo persona picker
```

MCP server (create a token on the Security page first):

```bash
BRAIN_MCP_TOKEN=... uv run python -m app.mcp_server
```

## Tests

```bash
uv run ruff format --check . && uv run ruff check . && uv run mypy app tests
uv run pytest -m "not ollama and not live"   # needs TEST_DATABASE_URL (a Postgres superuser URL)
uv run pytest -m live                        # opt-in, calls the real Gemini API
cd web && npm run lint && npx tsc --noEmit && npm run build
```

CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs all of the above except `live`, plus the Docker image build, on every push.

## Demo

No hosted demo yet; a short recorded walkthrough will be linked here.
