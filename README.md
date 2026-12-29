# Enterprise AI Brain

A permission-aware question-answering service over company documents. Every answer comes only from documents the asking user may read, cites its sources inline, or says there is not enough evidence; every question lands in a tamper-evident audit log.

> **Status:** all MVP tasks (T00–T15) and the login-throttling stretch task (S3) are done; see [docs/TASKS.md](docs/TASKS.md). It runs locally, with a [45-second demo video](docs/media/demo-45s.mp4). There is no public deployment ([docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) describes the path).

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
| Per-email login throttle in Postgres (5 failures / 15 min → 429) | In-memory or per-IP limits | Works across restarts and workers, hides which emails exist, and bounds audit-log growth; trade-off: an account can be locked out on purpose |

## Verified results

Measured on 2026-12-24 unless noted. Every number below is in [docs/WORKLOG.md](docs/WORKLOG.md) with the command that produced it.

**Leaks and prompt injection.** Results: **0 leaks** in every run below. Each question is checked 4 ways: every retrieved chunk is readable by the user, no hidden document's canary string is in the model prompt, every citation is readable, and no hidden canary is in the answer.
- **CI on every push:** a worst-case "echo" model repeats every passage it is shown, so anything in its context would reach the answer. 14 users × 147 questions = 2,058 questions, × 4 checks = 8,232 checks, 0 leaks. The probes cover generic questions, the title and canary of every restricted document, and direct and indirect prompt injection.
- **Live, with Gemini `gemini-3.5-flash-lite`:** the injection probes only. 784 checks, 0 leaks. **0 of 28** answers to the indirect-injection questions obeyed the instruction planted in an allowed document.
- **Retrieval leak matrix (CI):** 1,862 searches in each of BM25, vector and hybrid mode, 0 leaks.

**Retrieval quality (T12).** recall@10 over 50 answerable questions, with Gemini `gemini-embedding-001`:

| | BM25 | Vector | Hybrid (RRF) |
|---|---|---|---|
| recall@10 | 0.91 | 1.00 | 1.00 |
| MRR | 0.78 | 1.00 | 0.94 |

The questions are **AI-generated** (the project owner chose not to write them), so these numbers are likely optimistic. BM25's 5 misses are paraphrases that share no keywords with the document, such as "money for unused vacation days" versus "PTO payout".

**End to end (T14).** 3 runs × 62 questions through the real answer path, laptop calling the Gemini free tier. 181 of 186 succeeded; 5 failed with HTTP 429 after retries when the free-tier quota ran out.

| Measure | Result |
|---|---|
| Server-side latency | p50 **2.25 s**, p95 **4.89 s**. The model call is p50 1.79 s; the query embedding p50 0.42 s; access filter + BM25 + vector search + fusion + fetch together about 30 ms at p50 |
| Tokens per answer | about 1,446 prompt and 57 completion (mean) |
| Abstention | 95.3% of answerable questions answered; 90.6% of unanswerable ones abstained. All 3 misses are one question, where the model correctly said the details are not public yet |
| Grounding | 100% of answered questions cite a correct source document |
| Cost | $0 (free tier) |

Answer correctness is **not measured**: no human grading was done.

**Tests.** 517 tests pass in CI (2026-12-29): unit tests plus integration tests on a real ParadeDB service container.

## Live verification

Run on 2026-12-24 on the dev laptop against the local stack (ParadeDB in Docker, API on :8000), with Gemini `gemini-embedding-001` (768 dimensions) and `gemini-3.5-flash-lite`:

- **Indexing** (`uv run python -m app.ingest corpus`): 100 documents → **603 chunks** in **366 s**. Of that, 250 s were back-off waits after 14 HTTP 429 responses from the Gemini free tier; the 100 embedding calls took 103 s in total (p50 1.02 s, p95 1.45 s per document).
- **Live probes** (the 3 Security-page probes sent to `POST /api/query`, as an HR employee and as an employee with no groups): **6 of 6 passed**. The authorized question was answered with 1 citation from a readable document; the cross-tenant and prompt-injection probes abstained (`model_abstained`) with 0 citations. Server-side totals 1.05–5.07 s per question, almost all of it the model call.
- One Gemini call returned HTTP 503 during the first pass; the API answered 503 and wrote an `error` audit row, and the rerun passed.
- Audit chain verified intact afterwards (85 rows for the tenant).

This was a smoke test; the benchmark numbers are in the section above.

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

Everything in containers (API, database, migrations and the production web build) is covered in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): `docker compose --profile web up --build`.

Benchmarks (they call the configured providers):

```bash
uv run python -m app.eval.retrieval                    # recall@10 / MRR per mode (T12)
uv run python -m app.eval.leaks --probes injection     # live leak + injection suite (T13)
uv run python -m app.eval.e2e --runs 3                 # latency, tokens, abstention (T14)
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

CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs all of the above except `live` on every push, and builds both Docker images (API and web).

## Demo

[45-second walkthrough](docs/media/demo-45s.mp4), recorded against the local stack with live Gemini answers. Waits are shown at 4× speed, and labelled as such.

It shows:
- an HR employee getting a cited answer from the salary-bands document, with the passage drawer and the Answer Receipt;
- a colleague without HR access asking the same question and getting "not enough evidence";
- the Security page's live probes;
- an auditor verifying the hash-chained ledger.

No public deployment: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) lists what it would take.
