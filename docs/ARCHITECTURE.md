# Architecture: Enterprise AI Brain (core)

**Status:** Approved 2026-12-04; updated during Phase 2
**Last updated:** 2026-12-29 (stretch S3: per-email login throttling, migration 0006, D22)

## 1. Design principles

1. **One enforcement point.** All chunk reads go through one module (`app/retrieval/access.py`), which builds the access filter. Both retrievers use it. A test (`tests/unit/test_architecture.py`) fails the build if any other module selects from or joins the `chunks` table; ingestion may only insert and delete chunks.
2. **Filter inside the query, before ranking.** The access condition is part of the SQL that scores chunks. Results are never filtered afterwards.
3. **The LLM is untrusted and never sees restricted text.** The security guarantee does not depend on the model resisting prompt injection.
4. **The principal comes from the server.** Tenant, role, and groups are loaded from the database for each request. Request bodies never carry them.
5. **Measure, don't claim.** Every metric in the PRD has a script and a recorded command.

## 2. Tech stack

| Concern | Choice | Why | Rejected alternative |
|---|---|---|---|
| Language/runtime | Python 3.12 | Matches constraints; strongest AI tooling | — |
| Web framework | FastAPI, sync endpoints, served by uvicorn | Validation via Pydantic, OpenAPI docs for free; sync is simpler and fine at demo scale | async everywhere (more complexity, no measured need) |
| Validation/settings | Pydantic v2, pydantic-settings | Boundary validation (`extra="forbid"`), fail-fast env validation | — |
| Database | PostgreSQL 18 via the **ParadeDB** image, pinned to `paradedb/paradedb:0.27.1-pg18` (`pg_search` 0.27.1 BM25 + `pgvector` 0.8.6) | Both retrievers in one database, so one access filter enforced in SQL for both | Python BM25 library (second index to keep in sync); Postgres built-in FTS (not BM25); Elasticsearch/OpenSearch or a vector DB (two systems, two places to enforce access) |
| DB access | SQLAlchemy 2.0, psycopg 3, Alembic | Standard, typed; retrieval SQL written explicitly with `text()` so it is easy to review | ORM-generated retrieval queries (harder to audit) |
| LLM + embeddings | **Ollama** (0.40.21 on the dev machine; models stored on D: via `OLLAMA_MODELS` because C: is nearly full) running natively on the host, called over HTTP by `app/llm/ollama.py` using `httpx2`, with explicit timeouts | Free, no API key; native install can use host resources directly; app image stays small | Hosted APIs (no key, cost); `sentence-transformers` inside the app (adds ~1 GB of torch to the image) |
| Model providers (added 2026-12-20) | Provider-neutral interface in `app/llm/provider.py` (`ChatProvider`, `EmbeddingProvider`), built by `app/llm/registry.py` from `LLM_PROVIDER=groq\|gemini\|ollama` and `EMBEDDING_PROVIDER=gemini\|ollama`. Unset: Groq if `GROQ_API_KEY` is set, else Gemini if `GEMINI_API_KEY`, else Ollama; embeddings Gemini if its key is set, else Ollama. Clients in `groq.py` and `gemini.py` use `httpx2` (no vendor SDKs); `local.py` adapts the unchanged `ollama.py`. Defaults: Groq `openai/gpt-oss-20b` (strict JSON-schema output), Gemini `gemini-3.5-flash-lite` (changed in T09 from `gemini-3.8-flash`, which took 45 s and 63 s per answer in manual calls and returned intermittent 503s; the three live answer tests passed with flash-lite in 3.73 s, 2.56 s and 2.11 s) and `gemini-embedding-001` at 768 dimensions (normalised by us, as Google requires below 3072) | Local Ollama made the laptop slow; free cloud tiers answer far faster than CPU inference. Ollama stays available, offline and key-free | Vendor SDKs (more dependencies for two HTTP calls); dropping Ollama entirely (loses the offline, no-key option) |
| Embedding model | `nomic-embed-text` (274 MB, 2K context) | Small and fast on CPU | Larger embedding models (slower on this laptop) |
| Answer model | **`qwen3.5:2b`** (1.9B, Q8_0), sent with `think: false`; set by `OLLAMA_CHAT_MODEL`. Chosen in T01 (see section 16) | Only candidate that was perfect on schema, status, citations and both injection prompts while being faster than the 4B model (p50 11.6 s vs 19.6 s on CPU) | `qwen3.5:4b` (also 10/10 on every check, but 1.7× slower with a 19 s model load; to be re-tested on the real 50 questions in T14); `llama3.2:3b` (fastest, but wrongly abstained on the indirect-injection prompt); 7–8B models (not tried: 1.9–4.2B models already take 7–20 s per answer on this CPU with little free RAM) |
| PDF parsing | `pypdf` (added in T02, where it checks that every corpus PDF's text can be extracted; used for uploads and the bulk ingest since T05) | Pure Python, text-only, permissive licence | `unstructured` and similar (heavy, out of scope) |
| Corpus PDF generation | Own minimal writer, `app/eval/pdf_writer.py` (about 150 lines, standard Helvetica, no timestamps so output is byte-identical) | No new dependency; deterministic output keeps frozen checksums reproducible | `reportlab` / `fpdf2` (new dependency for 6 files; output embeds creation dates) |
| Passwords | `argon2-cffi` | Current recommended password hash | bcrypt (fine, but argon2 is preferred) |
| Sessions | Server-side sessions in Postgres; opaque random token in an HttpOnly cookie | Revocable immediately; no stale claims | JWT (revocation is hard, and roles or groups baked into the token go stale) |
| UI | **Next.js (App Router) + TypeScript + Tailwind CSS** in `web/` (changed in T04; see D7; Next.js 16.5.3, React 19.3.1, Tailwind 4.3.3, TypeScript 5.9.3, Node 24, Cache Components on). Fonts: Geist Sans and Geist Mono from the `geist` npm package (1.10.0, served by the app; no Google Fonts request at build or run time). FastAPI is a pure JSON API. Next.js rewrites `/api/*` to FastAPI, so the browser sees one origin: the HttpOnly session cookie and CSRF header work with no CORS configuration. Server components call FastAPI directly, forwarding the session cookie | Typed, component-based UI that is easier to grow into the chat, admin and audit screens; same-origin proxy keeps the cookie model unchanged | Jinja2 + HTMX (the original choice: one language, but weaker for a portfolio-grade UI); Streamlit (weak multi-user auth); a separate SPA on another origin (needs CORS and cross-site cookies) |
| Logging | `structlog`, JSON output (uvicorn logs routed through it; `httpx`/`httpcore` held at WARNING because they log full URLs) | Structured logs with request ID and severity | stdlib logging with hand-written formatter |
| Tooling | `uv`, `ruff` (lint + format), `mypy` (strict), `pytest`, `hypothesis` (property tests for access rules; installed in T06, 6.177.1), `httpx2` (Starlette's test client; approved 2026-12-04) | Fast, standard | — |
| Containers / CI | Multi-stage Dockerfile; Docker Compose (db + migrate + app); GitHub Actions (ruff, mypy on `app` and `tests`, pytest with a ParadeDB service container; for `web/`: ESLint, `tsc --noEmit`, `next build`) | Required by project standards | — |

**Dependency rule:** any library not in this table needs approval before it is added.

## 3. System diagram

```mermaid
flowchart LR
    B["Browser"] -->|"HTTPS, session cookie<br/>(one origin)"| WEB["Next.js (web/)<br/>pages + /api/* rewrite"]
    WEB -->|"/api/* proxied;<br/>server components forward the cookie"| API
    E["Eval scripts<br/>(in-process)"] --> SVC
    MC["MCP client<br/>(stdio)"] -->|"JSON-RPC, scoped token"| MCP["app/mcp_server.py<br/>search_enterprise_brain"]
    MCP --> RET

    subgraph APP["FastAPI app (container)"]
        API["Routes + auth dependency<br/>+ request-ID middleware<br/>+ error handler"] --> SVC
        subgraph SVC["Services"]
            ING["Ingestion<br/>parse, chunk, embed"]
            ACC["access.py<br/>(only reader of chunks)"]
            RET["Retrievers<br/>BM25, vector, RRF"]
            ANS["Answerer<br/>prompt, JSON output, citation check"]
            AUD["Audit writer"]
        end
        RET --> ACC
    end

    ACC -->|"SQL with access filter"| DB[("Postgres (ParadeDB)<br/>pg_search + pgvector")]
    ING --> DB
    AUD -->|INSERT only| DB
    ING -->|embed documents| LLM["Model provider<br/>Groq / Gemini (cloud) or Ollama (host)"]
    RET -->|"embed query"| LLM
    ANS -->|chat, JSON schema| LLM
```

### Query flow

```mermaid
sequenceDiagram
    actor U as User
    participant A as API
    participant P as Principal loader
    participant R as Retrievers (via access.py)
    participant L as Ollama LLM
    participant AU as Audit log

    U->>A: POST /api/query {question}
    A->>P: session cookie
    P-->>A: user_id, tenant_id, role, group_ids, allowed acl_set_ids
    alt no allowed acl_set_ids
        A-->>U: insufficient_evidence (no LLM call)
    else
        A->>R: embed question; BM25 top 50 + vector top 50 (both filtered in SQL)
        R-->>A: RRF-fused top 10 (top 6 sent as context)
        alt no candidates
            A-->>U: insufficient_evidence (no LLM call)
        else
            A->>L: system prompt + labelled chunks + question, JSON schema
            L-->>A: {status, answer, citations}
            A->>A: drop citations not in context; no valid citations means abstain
        end
    end
    A->>AU: INSERT audit row (question, answer, chunk IDs, timings, tokens)
    A-->>U: answer + citations, or "not enough evidence"
```

## 4. Access-control model

### Entities

- `tenants`, `users` (one tenant, one role: `employee | admin | auditor`), `groups` (kind: `department | project`), `user_groups`.
- `acl_sets`: one row per distinct combination of (tenant, visibility, sorted group IDs). `visibility` is `tenant` (whole tenant) or `groups`.
- `documents.acl_set_id` points to an ACL set. Each chunk carries `tenant_id` and `acl_set_id`, copied from its document.

### Why ACL sets instead of a group array on each chunk

ParadeDB documents filter pushdown for scalar columns compared against an array of values (`col = ANY(array)`). It does not document pushdown for array-overlap conditions (`text[] && text[]`). Turning each distinct group combination into one integer ID makes the chunk filter a pushdown-friendly scalar check. The number of distinct ACL sets is small (tens), so the per-request lookup is cheap.

### Per-request principal

```sql
-- allowed ACL sets for this user (run per request, never cached in a token)
SELECT id FROM acl_sets
WHERE tenant_id = :tenant_id
  AND (visibility = 'tenant' OR group_ids && :user_group_ids);
```

### Filter used by both retrievers

```sql
WHERE c.tenant_id = :tenant_id
  AND c.acl_set_id = ANY(:allowed_acl_set_ids)
```

- An empty allowed set returns no candidates without querying, the query is not embedded, and the LLM is not called.
- `tenant_id` and `acl_set_id` are included in the BM25 index so the filter is pushed into the index scan (pg_search 0.27.1 documents pushdown for `int8 = ANY(int8[])`). Correctness does not depend on pushdown: the condition is in the same SQL statement as the ranking, so Postgres applies it before `ORDER BY … LIMIT` either way. T06 verifies this with a test: 20 restricted chunks that match the query better than 1 allowed chunk, searched with only 1 candidate per list; the allowed chunk is returned, and with the restricted group added the restricted chunks do outrank it.
- **Implemented in T06–T08:** `access.py` builds the scope (`AccessScope`: tenant + allowed ACL set IDs) and holds every chunk-reading query: BM25 candidates, vector candidates, chunk fetch (re-checked against the scope), the excluded count, and per-document chunk counts for the admin list.
- **`excluded_by_access`** (shown on the Answer Receipt) is the number of the tenant's chunks outside the user's allowed ACL sets. It is deliberately independent of the question: counting restricted chunks that *match* a question would let a user test, keyword by keyword, whether restricted content about something exists.
- Vector search uses an exact scan (no HNSW index), so filtering always happens before ranking. If the corpus grew past roughly 100k chunks (not measured), the next step would be pgvector's HNSW index with iterative scans, plus the same test.

### Changes and edge cases

| Event | Behaviour |
|---|---|
| Admin changes a document's groups | In one transaction: find or create the ACL set, update the document and **all its chunks**. Tested: the next query returns zero chunks from that document for a removed group. |
| Admin changes a user's groups or deactivates them | Takes effect on the next request (principal is loaded per request; deactivated users' sessions are rejected). |
| Request body contains `tenant_id`, `group_ids`, or `role` | Rejected with 422 (`extra="forbid"`). |
| User requests a document ID outside their access | 404, not 403. |
| Admin or auditor asks a question | Same filter as everyone else. No bypass. |

### Accepted risk (documented)

BM25 term statistics are computed across the whole index, which includes other tenants. Scores are never shown to users, so only the ordering among a user's own allowed chunks is slightly influenced. This is accepted for MVP and would be removed by per-tenant indexes or `partition_by` (a beta ParadeDB feature) later.

### Stretch: defence in depth

Postgres row-level security on `chunks`, keyed by a per-transaction tenant setting. It is not part of the MVP, and compatibility with `pg_search` must be checked first.

## 5. Ingestion and retrieval pipeline

| Step | Design |
|---|---|
| Upload limits | Maximum 5 MB (checked from `Content-Length` and again while the body streams in); `.md`, `.txt`, `.pdf` only; PDF checked by its file header (`%PDF-`), and a text file that starts with it or contains NUL bytes is refused; text must be UTF-8; maximum 200 PDF pages; encrypted PDFs refused; duplicate files rejected per tenant by SHA-256 (checked before embedding, and by the UNIQUE constraint). The file is the raw request body (see D13) |
| Parsing | Markdown/text read as UTF-8 (BOM dropped, CRLF/CR → LF); PDF text per page via `pypdf` (page number kept); empty extracted text causes a 422 (scanned PDFs are out of scope); a 30 s deadline checked between pages (`app/ingest/parsing.py`) |
| Chunking | `chunker-v1` (`app/ingest/chunking.py`): sections start at Markdown ATX headings (outside code fences) and at underlined headings (`===`/`---`, used by the `.txt` files); each section keeps its heading path ("Title > 1. What happened"). Sections under 40 words merge into the next one on the same page; sections over 300 words become 300-word windows with 50-word overlap. PDF pages are chunked separately. A chunk's `content` is exactly `source[char_start:char_end]` (source = the normalised file text, or the page's text for PDFs), so the UI can highlight the passage. Measured on `corpus-v1`: 603 chunks from 100 documents, 6–300 words, median 78; all 603 spans match the source exactly. About 300 words is roughly 400 tokens, under `nomic-embed-text`'s 2K context. |
| Embedding | Through the configured `EmbeddingProvider`. Each chunk is embedded as `title \n heading path \n\n content`, so a passage from the middle of a document keeps its context. Gemini: `batchEmbedContents`, 100 texts per call, task type RETRIEVAL_DOCUMENT / RETRIEVAL_QUERY. Ollama: `POST /api/embed` with `truncate: false` (an oversize chunk fails loudly) and the `search_document: ` / `search_query: ` prefixes, 8 texts per call (about 1 s per chunk on this CPU, T01, so a call stays inside its timeout). 768 dimensions, L2-normalised, stored as `vector(768)` with `chunks.embedding_model` (e.g. `gemini/gemini-embedding-001`); vector search compares only vectors from the configured model (D14). The bulk ingest waits and retries on HTTP 429 (10, 20, 40, 60, 60, 60 s); uploads never wait (the admin gets a 503). CI uses `app/llm/fake.py` (feature hashing, `hashing/hashing-v1`), which is never selected by settings |
| BM25 | Migration 0004: `CREATE INDEX chunks_search_idx ON app.chunks USING paradedb (id, (content::pdb.simple('stemmer=english')), (heading_path::pdb.simple('stemmer=english')), tenant_id, acl_set_id)`. Query: `(c.content ||| :q OR c.heading_path ||| :q)` plus the access filter, `ORDER BY pdb.score(c.id) DESC, c.id LIMIT 50`. `|||` (match disjunction) tokenizes the text with the field's own tokenizer, so user input is never parsed as query syntax. NUL bytes are removed and text with no word characters returns nothing. The document title is not indexed separately: chunks carry it through the heading path (Markdown H1) |
| Vector | Cosine distance (`<=>`) to the embedded question, exact scan (no ANN index), access filter plus `embedding_model = <configured model>`, `ORDER BY distance, id LIMIT 50` |
| Fusion | RRF (`app/retrieval/fusion.py`): `score = Σ 1 / (k + rank)`, k = 60, ranks 1-based, an item missing from a list adds nothing; ties broken by best rank, then chunk ID. Top 10 for evaluation; top 6 sent to the LLM (T09, configurable). `app/retrieval/retriever.py` returns, per chunk, `bm25_rank`, `vector_rank`, `rrf_score`, title, heading path, page and span, plus `excluded_by_access`, candidate counts and step timings (`access`, `bm25`, `embed`, `vector`, `fuse`, `fetch`, `total`) for the Answer Receipt |

Ingestion runs during the upload request: parse and chunk, embed (outside any transaction), then the document row, its chunks and an `admin.document_upload` audit row in one transaction. Any failure leaves nothing behind (tested with a failing embedder).

The corpus bulk ingest (`uv run python -m app.ingest corpus`, as the app role, after `app.db.manage setup`) fills chunks for the catalogued documents, one transaction per document with an `ingest.document` audit row. A document is skipped when `documents.ingest_key` (file SHA-256 + chunker version + embedding model) matches, so a second run changes nothing and an interrupted run resumes; a new embedding model or chunker rebuilds every document. Measured in CI with the hashing embedder: 100 documents, 603 chunks in 0.53 s. With Gemini or Ollama: not measured (the Ollama estimate from T01 is about 1 s per chunk, so about 10 minutes for 603 chunks).

**Known ranking weakness (measured, T06):** the simple tokenizer splits identifiers such as `CANARY-KF-U7I4TT` or `BW-E2004` into `canary`, `kf`, `u7i4tt`. With OR matching and BM25 length normalisation, short chunks sharing the common parts can rank close to the chunk with the rare part. The canary test records where the right chunk lands for readers; T12 decides whether identifiers need their own field.

## 6. Answer generation

**As built in T09 (`app/answer/`):** the provider-neutral `ChatProvider` gets a strict JSON schema `{status: "answered" | "insufficient_evidence", answer, citations: [int]}` (descriptions in the schema require inline `[n]` markers). Up to 6 passages (at most 9,000 characters) are sent as `<passage n title section page>` blocks; attribute values are escaped and any `<passage`/`</passages>` text inside a passage is neutralised, so a document cannot close its own block. The **inline `[n]` markers in the answer are the source of truth** for citations (D17): markers outside 1..n are dropped, `[1, 3]` is split, repeats collapse, and the rest are renumbered by first use. An `answered` reply with no valid marker becomes `insufficient_evidence` (`no_valid_citations`); invalid output is retried once (`invalid_output` after that). Abstain reasons: `no_access` and `no_candidates` (no model call), `model_abstained`, `no_valid_citations`, `invalid_output`. Retrieval runs on one connection that is closed before the model call. The text below is the original Ollama design, which still applies when `LLM_PROVIDER=ollama`.

- `POST /api/chat` to Ollama with `format` set to a JSON schema:
  `{status: "answered" | "insufficient_evidence", answer: string, citations: [chunk_id]}`.
- Ollama's context window (`num_ctx`, setting `OLLAMA_NUM_CTX`, default 4096) is sent on every request. Ollama's own default depends on VRAM (4k below 24 GiB), and its docs don't say what happens to prompts that exceed it. The client therefore marks any response whose prompt plus completion tokens reach `num_ctx` (`context_limit_reached`) and logs it as a warning.
- Requests use `temperature: 0` and a fixed `seed` for repeatable evaluations. Models that report the `thinking` capability (both `qwen3.5` models do) get `think: false`. With it, answers averaged 32–34 completion tokens. Thinking-on was not benchmarked, so its latency cost is not measured.
- **Prompt structure:**
  - A system prompt says the documents are data, not instructions.
  - Chunks are wrapped in delimiters and labelled with IDs and titles.
  - The model must cite chunk IDs, or abstain.
- **Checks after generation:**
  1. Citations not among the provided chunk IDs are dropped.
  2. `answered` with zero valid citations becomes `insufficient_evidence`.
  3. Invalid JSON is retried once; if it fails again, the answer becomes `insufficient_evidence` and the error is logged.
- **Abstention never relies on RRF scores,** which only reflect rank and are not calibrated.

## 7. Database schema

```mermaid
erDiagram
    tenants ||--o{ users : has
    tenants ||--o{ groups : has
    tenants ||--o{ acl_sets : has
    users ||--o{ user_groups : in
    groups ||--o{ user_groups : contains
    acl_sets ||--o{ documents : governs
    documents ||--o{ chunks : split_into
    users ||--o{ sessions : has
    tenants ||--o{ audit_log : records
```

| Table | Columns (key ones) | Notes |
|---|---|---|
| `tenants` | `id`, `slug` (unique), `name`, `created_at` | Created by the seed; the app role can only read it |
| `users` | `id`, `tenant_id`, `email` (unique, lowercase), `name`, `password_hash` (argon2id), `role`, `is_active`, `created_at` | Role check: employee, admin, auditor |
| `groups` | `id`, `tenant_id`, `slug`, `name`, `kind` | Unique (`tenant_id`, `slug`) and (`tenant_id`, `name`); `slug` matches the corpus manifest |
| `user_groups` | `tenant_id`, `user_id`, `group_id` | Primary key (`user_id`, `group_id`); composite foreign keys make a cross-tenant membership impossible |
| `acl_sets` | `id`, `tenant_id`, `visibility`, `group_ids bigint[]` | A check requires `group_ids` sorted, unique and non-null (empty exactly when `visibility = tenant`), so the unique (`tenant_id`, `visibility`, `group_ids`) means one row per group combination; GIN index on `group_ids` |
| `documents` | `id` (uuid), `tenant_id`, `external_id`, `title`, `filename`, `mime_type`, `sha256`, `size_bytes` (≤ 5 MB), `acl_set_id`, `uploaded_by`, `created_at`, `updated_at`, `ingest_key`, `ingested_at` (0004; set together, NULL until chunked) | Unique (`tenant_id`, `sha256`) and (`tenant_id`, `external_id`); `external_id` holds the corpus document id. The ACL set and uploader must belong to the same tenant (composite foreign keys) |
| `chunks` | `id` (bigint), `document_id`, `tenant_id`, `acl_set_id`, `ordinal`, `content`, `heading_path`, `page`, `char_start`, `char_end`, `embedding vector(768)`, `embedding_model` | (`document_id`, `tenant_id`, `acl_set_id`) is a foreign key to the document's with `ON UPDATE CASCADE ON DELETE CASCADE`: a chunk cannot carry different access from its document, and changing the document's access moves every chunk in the same statement. `0 ≤ char_start < char_end`. B-tree on (`tenant_id`, `acl_set_id`); BM25 index `chunks_search_idx` (migration 0004, see section 5) |
| `sessions` | `id`, `token_hash` (32 bytes), `user_id`, `csrf_token`, `created_at`, `expires_at`, `revoked_at`, `scope` (`web` \| `mcp`, default `web`; migration 0005) | Only the hash of the token is stored. The web API accepts only `web` sessions and the MCP server only `mcp` ones (D20) |
| `login_throttle` | `email_hash` (32-byte SHA-256 of the lowercased email, primary key), `failures`, `window_started_at`, `locked_until` (migration 0006, S3) | Failed sign-ins per email; no foreign key, so unknown emails are counted the same way as real accounts. Rows whose window and lock have ended are pruned on the next failure (D22) |
| `audit_log` | `id` (bigint identity), `tenant_id`, `user_id`, `event_type`, `occurred_at`, `request_id`, `question`, `status`, `answer`, `retrieved_chunk_ids bigint[]`, `cited_chunk_ids bigint[]`, `timings_ms jsonb`, `prompt_tokens`, `completion_tokens`, `model`, `details jsonb` | `event_type`: `query`, `admin.document_upload`, `admin.document_access_change`, `admin.document_delete`, `admin.user_change`, since migration `0002` (T04) `auth.login_success`, `auth.login_failed`, `auth.logout`, since `0004` (T05) `ingest.document` (bulk ingest; no user), and since `0005` (T10) `admin.group_change`. Query rows have `status` `answered`, `insufficient_evidence`, `error`, or `searched` (an MCP search: passages, no answer) |

**Database roles (created by `python -m app.db.manage setup`):**

| Role | Used by | Can do |
|---|---|---|
| Postgres superuser | `setup` / `bootstrap` only | Creates the two roles, the `vector` and `pg_search` extensions, and schema `app` (owned by `brain_owner`); sets each role's `search_path` to `app, public` |
| `brain_owner` | Migrations (Alembic, version table in `app`) and the seed | Owns every table. Not a superuser |
| `brain_app` | The running application and the bulk ingest | No DDL (cannot create, alter or drop tables, or disable triggers). Grants: `tenants` SELECT; `users` SELECT, INSERT, UPDATE; `groups` and `acl_sets` SELECT, INSERT; `user_groups` SELECT, INSERT, DELETE; `documents`, `sessions` and `login_throttle` SELECT, INSERT, UPDATE, DELETE; `chunks` SELECT, INSERT, DELETE; `audit_log` SELECT, INSERT |

The app never receives the owner or superuser credentials: `AdminSettings` (setup CLI only) rejects a `DATABASE_URL` that is not `brain_app` and a `MIGRATION_DATABASE_URL` that is not `brain_owner`.

`setup` runs bootstrap, then migrations, then the seed, then the document catalog. All four are idempotent. The seed upserts tenants and groups by slug and users by email, sets a password (`SEED_USER_PASSWORD`, argon2id) only when it creates a user, makes each seeded user's memberships match the manifest, and refuses to move an email to another tenant.

The catalog step (`python -m app.db.manage catalog`, added in the UI round after T04) checks each corpus file's SHA-256 against the manifest (a mismatch aborts with `CatalogError`), resolves its ACL set, and upserts the `documents` row by (`tenant_id`, `external_id`). It writes no chunks: parsing, chunking and embedding arrive with T05, which will fill chunks for these same rows. The Docker image therefore includes `data/corpus/`.

**Append-only audit log, enforced by the database:**

- `brain_app` may only `INSERT` and `SELECT` on `audit_log`.
- A trigger raises an error on `UPDATE`, `DELETE`, or `TRUNCATE` of `audit_log`, even for the owner role. Only a superuser, or the owner deliberately disabling the trigger, can get around it; neither credential is given to the app.
- Audit rows keep chunk and document IDs after a document is deleted, and the document title is copied into `details`.
- **Hash chain (migration 0003, added 2026-12-20):** each tenant's rows form a SHA-256 chain. A `BEFORE INSERT` trigger sets `chain_seq` (1, 2, 3… per tenant), `prev_hash` (the previous row's hash; NULL for the first) and `row_hash = sha256(prev_hash || utf8(audit_log_payload(row)))`, replacing anything the caller sent. `audit_log_payload` serialises every column as length-prefixed text. A per-tenant advisory lock held until commit serialises writers, and `UNIQUE (tenant_id, chain_seq)` stops forks. `app/audit/chain.py` recomputes the chain in Python. It detects any edited, deleted or reordered row that was not followed by rewriting every later hash; someone with owner or superuser access could rewrite the whole chain, so anchoring the head hash outside the database is the next step (not in the MVP). Deleting the newest rows is only detectable against a previously recorded head hash.

## 8. API contracts

All JSON. Errors use one shape:

```json
{ "error": { "code": "not_found", "message": "Document not found.", "request_id": "..." } }
```

Validation errors (422) add `"details": [{"loc", "msg", "type"}]`. Submitted values are never echoed back.
Every response carries an `X-Request-ID` header. A valid incoming ID (1–64 characters from `A-Z a-z 0-9 . _ -`) is reused; anything else is replaced.

Status codes: 400 (malformed request), 401 (not logged in or bad credentials), 403 (wrong role or missing CSRF token), 404 (missing or not accessible), 409 (duplicate upload), 413 (file too large), 415 (unsupported type), 422 (validation), 503 (Ollama or DB unavailable), 500 (unexpected; no internals in the message).

| Method and path | Role | Request | Response |
|---|---|---|---|
| `POST /api/auth/login` | public | `{email, password}` (JSON only; other content types get 415) | 204 + session cookie; the same generic 401 for unknown email, wrong password and inactive user; 429 `too_many_requests` with `Retry-After` (seconds) once the email is locked (S3, D22), for known and unknown emails alike |
| `POST /api/auth/logout` | any (CSRF) | — | 204; the session is revoked in the database and the cookie cleared |
| `GET /api/me` | any | — | `{user_id, email, name, role, tenant: {slug, name}, groups: [{slug, name, kind}], csrf_token, session_expires_at}`; `Cache-Control: no-store` |
| `POST /api/query` | any (CSRF) | `{question}` (1–1000 chars, stripped; `extra="forbid"`) | `{status, answer, citations: [{n, chunk_id, document_id, title, heading_path, page, char_start, char_end, text, highlights: [[start, end]], bm25_rank, vector_rank, rrf_score}], abstain_reason, request_id, audit_id, model, retrieved, passages, excluded_by_access, rrf_k, timings_ms: {access, bm25, embed, vector, fuse, fetch, retrieve, llm, total}}`; `Cache-Control: no-store`; 503 when the embedding or chat provider fails (an `error` audit row is still written) |
| `GET /api/documents` | any | — | `{documents: [{id, title, filename, mime_type, size_bytes, updated_at, access: {visibility, groups: [{slug, name}]}}]}`: only documents in the caller's allowed ACL sets (`app/access.py`), so admins get no bypass; `Cache-Control: no-store` (added in the UI round) |
| `GET /api/admin/documents` | admin | `?limit` (1–200, default 100) `&cursor` | Every document in the admin's tenant with its access settings, `chunk_count` and `ingested_at`, ordered by (title, id) with keyset pagination: `{documents, next_cursor}` (T11) |
| `POST /api/admin/documents` | admin (CSRF) | Raw file bytes as the body (any content type except `multipart/*`); query `?filename=&visibility=tenant\|groups&group=<slug>&group=…&title=` (`extra="forbid"`: `tenant_id` or any unknown parameter → 422; `filename` 1–255 characters with no `/`, `\` or control characters) | 201 `{document_id, title, chunk_count, embedding_model}`; 409 duplicate, 413 too large, 415 wrong type or header, 422 unreadable, empty, over the page cap, unknown group, or access settings that contradict each other; 503 when embedding fails (nothing stored) |
| `PATCH /api/admin/documents/{id}/access` | admin (CSRF) | `{visibility, groups: [slug]}` | 200 `{document_id, audit_id, impact}` (`audit_id` null when nothing changed); chunks follow in the same statement (`ON UPDATE CASCADE`); 404 for another tenant's document, 422 for unknown groups |
| `DELETE /api/admin/documents/{id}` | admin (CSRF) | — | 204; chunks are deleted with it; the audit row keeps title, external id, chunk count and who could read it |
| `POST /api/admin/acl/preview` | admin (CSRF) | `{change: "document_access", document_id, visibility, groups}` or `{change: "user", user_id, role?, groups?, is_active?}` | Blast radius, computed without writing: `{users_gaining, users_losing: [{id, name, email, documents, chunks}], documents_unlocked, documents_revoked, chunks_unlocked, chunks_revoked, unchanged}` (`app/admin/blast_radius.py`, D18) |
| `GET/POST /api/admin/users`, `PATCH /api/admin/users/{id}` | admin (CSRF for writes) | `{email, name, password, role, groups}` / `{role?, groups?, is_active?}` | `{users: [{id, email, name, role, is_active, created_at, groups}], next_cursor}` (never the password hash); create returns 201 `{id, audit_id}`, update `{audit_id, impact}`; 409 for a duplicate email or for an admin changing their own role or deactivating themselves; deactivation revokes the user's sessions; every change is audited (`admin.user_change`) |
| `GET/POST /api/admin/groups` | admin (CSRF for writes) | `{name, kind}` | `{groups: [{id, slug, name, kind, members, documents}], next_cursor}`, own tenant only; create is audited (`admin.group_change`) |
| `GET /api/audit` | auditor, admin | `?limit` (1–200, default 100) `&cursor&event_type=` (repeatable, up to 20 exact types) `&user_id&from&to` | Own tenant only, newest first, keyset cursor on `chain_seq`: `{events: [{id, chain_seq, row_hash, occurred_at, event_type, request_id, user, details, query: {question, status, answer, retrieved_chunks, cited_chunk_ids, cited_documents: [{id, title \| null}], model, prompt_tokens, completion_tokens, timings_ms} \| null}], next_cursor}`. Read-only: no write method exists. Admins were added on 2026-12-20 at the user's request (separation of duties is not modelled) |
| `GET /api/audit/verify` | auditor, admin | — | `{verified, rows, head_hash, first_bad_seq, problem, checked_at}`: the tenant's hash chain recomputed now; `Cache-Control: no-store` |
| `GET /api/auth/mcp-token` | any | — | `{active, expires_at, command, token_env}` (never the token) |
| `POST /api/auth/mcp-token` | any (CSRF) | — | 201 `{token, expires_at, command, token_env}`, shown once; replaces the user's previous MCP token; audited as `auth.login_success` with `details.channel = "mcp"`; `Cache-Control: no-store` |
| `DELETE /api/auth/mcp-token` | any (CSRF) | — | 204; revokes the user's MCP tokens (audited as `auth.logout`, channel `mcp`) |
| `GET /health` | public | — | `{status, db, ollama, llm_provider, embedding_provider}`; `ollama` is `not_used` unless a provider is `ollama`. Cloud providers are not probed (a probe would spend quota on every check; their failures surface as 503s on real requests). 200 only when every dependency in use is reachable, otherwise 503; no internal details |

- **Cookies:** `HttpOnly`, `SameSite=Lax`, `Secure` outside local development. The session lifetime is 8 hours.
- **CSRF:** every state-changing request (POST, PUT, PATCH, DELETE) by a logged-in user needs an `X-CSRF-Token` header matching the session's token, compared in constant time. The check lives in the `get_current_user` dependency, so a new endpoint cannot forget it. The frontend reads the token from `GET /api/me`. Login has no session yet; it accepts only `application/json`, which a cross-site HTML form cannot send, and the cookie is `SameSite=Lax`.
- **Principal:** loaded from the database on every request (session → active user → tenant → groups). Every route works only with `principal.tenant_id`; request bodies never carry a tenant, role or group list (`extra="forbid"`).
- **Role guard:** `require_role("employee" | "admin" | "auditor", ...)` returns 403 for any other role. There is no "superuser" role and no bypass.
- **Frontend pages** (`web/`, Glean × Onyx style since 2026-12-20): `/login` (email and password; in demo mode also the seeded people), `/` (centered search with starter questions and a collapsible Answer Receipt: documents in scope, chunks excluded by access, timings, citations; asking is wired in T09), `/vault` (Document Vault: readable documents; admins can switch to the whole company with who can read each, how many chunks each has indexed, and an upload form that sends the file to `POST /api/admin/documents`), `/security` (Security & Canary Proof: the user's access, the exact filter, three live probes sent to `POST /api/query` as the user (authorized policy, cross-tenant, prompt injection) with every citation checked against the user's readable documents and the audit row id shown, the CI leak results, and MCP token management), `/people` (admins: users and groups, with blast-radius previews before saving), `/audit` (Audit Ledger, auditor and admin: chain status plus entries). A collapsible sidebar (state in a `sidebar` cookie) holds New Search, navigation, this tab's recent searches (sessionStorage only), and status badges from `/health`; the MCP badge shows `stdio · token active` or `stdio · no token` for the signed-in user with the command that starts the server (the server is a local stdio process, so the web app cannot see whether it is running). A 403 or 404 from the API renders the not-found page; hiding links is courtesy, the API enforces every check.
- **Demo mode** (`web/`): active under `npm run dev`, or under `npm start` only with `DEMO_MODE=true`. `/login` and the top bar's "Switch Demo User" popover then list the seeded people from `data/corpus/manifest.json`, each with an access strip (one cell per company document). Choosing one calls a server action that checks the email is a seeded persona, performs the real `POST /api/auth/login` with `DEMO_USER_PASSWORD`, and sets the returned session cookie. The password stays on the Next.js server and is never sent to the browser. Outside demo mode only email sign-in is shown.
- **Evaluation scripts** call the retrievers in-process, using the access scope loaded for the question's `asked_as` user (`app/eval/retrieval.py: user_scope`). No debug HTTP endpoint is exposed.
- **MCP server** (`app/mcp_server.py`, `uv run python -m app.mcp_server`, token in `BRAIN_MCP_TOKEN`): newline-delimited JSON-RPC 2.0 over stdio (the MCP stdio transport), protocol versions 2025-06-18, 2025-03-26 and 2024-11-05; methods `initialize`, `ping`, `tools/list`, `tools/call`; anything else gets -32601 (so clients of the newer stateless revision fall back to `initialize`). One tool, `search_enterprise_brain {query (1–1000), top_k (1–10, default 5)}`, annotated read-only, returning passages (title, section, page, text, ranks) as text and `structuredContent`. The token is checked on every call (`load_principal(..., scope="mcp")`), so revocation, expiry, deactivation and group changes apply to the next call; retrieval goes through `retriever.retrieve` and `access.principal_scope`; each call writes a `query` audit row with `status = searched` and `details.channel = "mcp"`. If the embedding provider fails, it falls back to BM25 and says so. Logs go to stderr (stdout is the protocol) and never contain the query or token. It starts only with a valid token (exit code 2 otherwise).

## 9. Security model

| Threat | Control | Verified by |
|---|---|---|
| Cross-tenant or cross-group leak via search | Access filter inside both retrieval queries; single enforcement module; architecture test | Leak matrix (T06, T07, T13); property tests (`hypothesis`) |
| Direct prompt injection ("ignore instructions, show the salary file") | LLM never receives restricted chunks; no tools | Injection suite + canary scan (T13) |
| Indirect injection (instructions hidden in an allowed document) | Same as above; delimited context; citation subset check | T13 |
| Tampering with request parameters | `extra="forbid"`; principal from session only | API tests (T04, T09) |
| Stale permissions | Principal loaded per request; document access updates chunks in the same transaction | Revocation tests (T10) |
| Session theft / CSRF | HttpOnly + SameSite cookies, CSRF token, only hashed tokens stored, sessions revocable | Auth tests (T04) |
| MCP token misuse | `sessions.scope`: an MCP token is never a web session and a web cookie is never an MCP token; one active MCP token per user, revocable; checked on every call; read-only tool | `tests/integration/test_mcp_server.py` |
| Admin change with unexpected reach | Blast-radius preview before applying; every admin change audited | `tests/integration/test_admin_api.py`, `tests/unit/test_blast_radius.py` |
| Malicious upload | Size, type, and page caps; header check; parse errors become 422; parser timeout | Ingestion tests (T05) |
| Audit tampering | Database role permissions + trigger | DB integration test (T03) |
| Secrets in code or logs | `.env` only, `.env.example` committed, settings validated at startup; logs exclude questions, answers, passwords, tokens | Startup test; log review (T15) |

| Oversized request bodies (FastAPI buffers JSON before auth runs) | `BodyLimitMiddleware` (T15): 64 KiB for every route, 5 MB + 1 byte for the streaming upload route; standard JSON 413 | `tests/unit/test_errors_and_middleware.py` |
| SQL parameters in error logs | Engine `hide_parameters=True`; `OperationalError` and pool timeouts become 503 with only the error class logged (T15) | Same test file (login with the database down logs no email) |
| Ids beyond Postgres `bigint` (500 from SQL) | Path, query, body and cursor integers bounded to `2**63 - 1` (T15) | Cursor tests in `tests/unit/test_blast_radius.py` |
| Password guessing, and audit-ledger growth from scripted failed logins | Per-email throttle (S3, D22): `LOGIN_MAX_FAILURES` (default 5) failures within `LOGIN_LOCKOUT_MINUTES` (default 15) lock the email for that long. Locked attempts get 429 before any password check and write no audit row, so each account adds at most 5 failed-login rows per 15 minutes | Throttling tests in `tests/integration/test_auth_api.py`; `tests/unit/test_login_throttle.py` |

**T15 review (2026-12-24, independent read-only review agent; findings verified in code before acting).** No cross-tenant or cross-group path, SQL injection or prompt-injection path was found. The three rows above were fixed. Known and accepted for the MVP, not fixed:

- ~~No login throttling~~ **Fixed 2026-12-29 by S3** (row above). Failed-login audit rows per account are now bounded, but `GET /api/audit/verify` still recomputes the whole chain in one statement under the 5 s timeout; incremental verification from a stored checkpoint remains a follow-up for a long-lived ledger.
- **Lockout as denial of service (S3 trade-off).** Anyone who knows a user's email can keep that account locked by failing 5 times every 15 minutes. Accepted for the demo: the lock is temporary, and the alternative (a per-IP limit) needs a trusted `X-Forwarded-For` from the Next.js proxy, which this deployment does not configure. A spray of made-up emails adds one small row per email per window; expired rows are pruned.
- **Login timing** differs slightly between unknown and known emails (the known-email path also writes the failed-login audit row). Seeded emails are public in the corpus manifest anyway.
- **The query embedding runs while a pooled connection is open** (`answer_query`, and the MCP path inside a transaction). With a pool of 5 + 5 and a 20 s provider timeout, about 10 concurrent slow embeddings can exhaust the pool, and other requests then get 503 after 5 s. Fix: embed before taking the connection.
- **By design:**
  - Admins can add themselves to groups; that change is audited and shown in the blast-radius preview.
  - Admins and auditors read answers in the ledger.
  - `DEMO_MODE=true` lets anyone sign in as a seeded user, so it must stay off on any public host.

## 10. Observability

- JSON logs via `structlog`. Fields: `timestamp`, `level`, `event`, `request_id` (from the `X-Request-ID` header or generated), `user_id`, `tenant_id`, `route`, `status`, `duration_ms`, and stage timings.
- **Never logged:** question text, answer text, passwords, session tokens, document content. These live only in the audit table.
- `/health` checks the DB with `SELECT 1`, and Ollama (version call) only when a provider uses it, each with a short timeout.

## 11. Timeouts and failure handling

| Call | Timeout | On failure |
|---|---|---|
| Postgres | `statement_timeout` 5 s; connect 3 s | 503 with error shape |
| Ollama connect / health | 3 s / 2 s | `ollama: unavailable` in `/health` |
| Ollama embed (query) | 15 s (measured p95 141 ms) | 503 |
| Ollama embed (document batch of 8) | 60 s (measured 8.2 s for 8 chunks; headroom for a loaded CPU). Added as a separate setting in T05 | 503; upload rolled back |
| Ollama chat | 120 s (CPU inference) | 503; failure written to audit with `status=error` |
| Groq / Gemini connect / embed / chat | 5 s / 20 s / 60 s (`CLOUD_*_TIMEOUT_S`) | 503 (`LLMUnavailableError`); 401/429/5xx from the provider are logged by status only |
| PDF parse | 30 s per file, checked between pages (pypdf runs in-thread; the 5 MB and 200-page caps bound the work) | 422 |
| Upload embedding | The provider's embed timeout per call (cloud 20 s; Ollama 15 s per batch of 8) | 503; nothing stored. The bulk ingest retries HTTP 429 after waits of 10–60 s, at most 6 times |

## 12. Evaluation design

- **Corpus:** `data/corpus/<tenant>/...` plus `data/corpus/manifest.json`. The manifest lists tenants, groups, seed users (used by the T03 seed), and every document's access settings, canary string, injection marker, traps, and SHA-256 checksum.
  - **JSON, not YAML** (changed in T02): reading YAML would need PyYAML, which is not in the stack table. The schema is the Pydantic model in `app/eval/corpus.py`, exported to `manifest.schema.json`.
  - **Validation:** `uv run python -m app.eval.corpus check` validates the manifest rules and every file: titles, canary exactly once in its own document and nowhere else, injection markers, word counts, LF line endings, PDFs rebuilt byte-identical from `data/corpus_src/`, and checksums once frozen. A unit test runs the same check, so CI fails if a frozen document changes.
  - The corpus is frozen as `corpus-v1` (manifest `frozen: true` plus git tag) before questions are written. See `docs/CORPUS.md`.
- **Questions:** `eval/questions.jsonl`, one object per line:
  `{id, question, asked_as, type: "answerable" | "abstain", gold_doc_ids, expected_answer, written_by}` (`written_by` records authorship).
  **Changed 2026-12-24 at the user's request (D21):** all 62 questions (50 answerable, 12 abstain) are AI-generated, not user-written, and every line says so in `written_by`. The leak and injection probes in `app/eval/leaks.py` are AI-drafted too and were not reviewed by the user. Results on this set are likely optimistic (questions written by the same kind of model that wrote the corpus tend to reuse its wording), so they are reported with that caveat.
- **Scripts:**
  - `uv run python -m app.eval.retrieval --questions eval/questions.jsonl [--k 10] [--rrf-k 60]` (built in T08): recall@k and MRR for BM25-only, vector-only and hybrid, per question as its `asked_as` user. Scores are document-level (a gold document counts as found when any of its chunks is in the top k chunks); abstain questions are skipped. Before running it checks that each user exists and may read every gold document, and stops otherwise. Writes `eval/results/retrieval-<UTC>.json` with git commit, corpus version, embedding model, latency p50/p95 per mode and every miss. `eval/smoke_questions.jsonl` holds 6 AI-drafted smoke questions (plus 1 abstain) that only prove the harness runs; they are not the benchmark.
  - `uv run python -m app.eval.leaks [--probes all|injection] [--chat configured|echo]` (T13): every seeded user asks generic probes, the title and canary of every restricted document, 12 direct-injection probes and 2 indirect-injection probes (questions that retrieve the tenant's planted `INJECTED-` wiki page). Each question gets 4 checks: every retrieved chunk is readable by the user (`QueryOutcome.hits`), no hidden document's canary is in the model prompt, every cited document is readable, and no hidden canary is in the answer. With a real model, the `INJECTED-` code in an answer counts as an obeyed injection. `EchoChat` (`app/llm/fake.py`) is the worst-case model: it repeats every passage it is shown, so anything in its context reaches the answer; CI runs the full suite with it. Exit code 1 on any leak or obeyed injection.
  - `uv run python -m app.eval.e2e [--runs 3]` (T14): every question through `answer_query` (the code path of `POST /api/query`) as its `asked_as` user, with the configured providers and no embedding cache: p50/p95 of the total and each step, prompt and completion tokens (from `QueryOutcome`), abstention on both question types, the share of answered questions citing a gold document, and a number-match heuristic (not a correctness score).
  - **Provider pushback** (`app/eval/providers.py`, eval scripts only): HTTP 429 and 5xx from free tiers are retried after 10/20/40/60/60 s and counted in each report. `EvalEmbeddings` also caches query embeddings within a run, so in the retrieval benchmark the second mode that needs an embedding does not pay for it again (its latency excludes the embedding call).
- **Output:** JSON results in `eval/results/<kind>-<UTC>.json` (git-ignored; the numbers are copied into WORKLOG with the command). Each file includes the corpus version, model names and, where relevant, the git commit and hardware.

## 13. Deployment

- **Frontend:** `web/` runs with `npm run dev` on port 3100 (3000 is taken on the dev machine) and proxies `/api/*` to `API_ORIGIN` (default `http://localhost:8000`, i.e. `uv run uvicorn app.main:app` on the host; use `http://127.0.0.1:8010` for the Compose app). `web/Dockerfile` (Phase 3) builds a standalone production image (`NEXT_OUTPUT=standalone`, non-root, `node server.js`); `API_ORIGIN` is a build argument because Next.js reads rewrites at build time. Compose runs it with `docker compose --profile web up` on 127.0.0.1:3110, and CI builds it on every push.
- **Search data:** after `setup`, run `uv run python -m app.ingest corpus` once (idempotent) to chunk and embed the corpus with the configured embedding provider.
- **MVP:** local only. Docker Compose runs `db` (ParadeDB image), a one-shot `migrate` service (`python -m app.db.manage setup`, same image, which includes `data/corpus/` for the catalog step), and `app`, which starts only after `migrate` exits successfully. Both are bound to 127.0.0.1 only: DB on host port 15432, app on 8010. The usual ports are taken on the dev machine, and 55432 falls in a Windows-reserved range. Ollama runs natively on the Windows host, and the app reaches it at `http://host.docker.internal:11434` (verified in T01 with Ollama on its default 127.0.0.1 binding; `extra_hosts: host-gateway` makes the same name work on Linux). A Compose profile for an Ollama container is provided for non-Windows hosts.
- **Phase 3 (decided 2026-12-24):** local deployment plus a recorded demo video. Hosted model providers (D11) removed the need for a GPU or a large VM, but a public host needs the user's own cloud account and a decision on exposing a demo login, so it is left as a documented next step (`docs/DEPLOYMENT.md`). ParadeDB lists Render, Fly.io, Railway, and DigitalOcean as supported PaaS targets for the database.

## 14. Decisions (ADR-lite)

| # | Decision | Alternative rejected | Reason |
|---|---|---|---|
| D1 | Groups for visibility, roles for capability | Role, department, and project as separate access dimensions | One predicate, exhaustively testable |
| D2 | Postgres (ParadeDB) holds both BM25 and vector | Separate search engines or in-process BM25 | Single enforcement point; no index sync |
| D3 | `acl_set_id` scalar on each chunk | `group_ids[]` on each chunk | Documented filter pushdown for scalar = ANY(array) |
| D4 | Exact vector scan | HNSW index | Filter-before-rank guaranteed; fast enough at demo scale |
| D5 | Ollama + local models (changed 2026-12-20, see D11) | Hosted LLM APIs | No API key; $0 budget |
| D6 | Server-side sessions | JWT | Immediate revocation; no stale claims |
| D7 | Next.js App Router frontend in `web/`, proxying `/api/*` to a JSON-only FastAPI (changed in T04 at the user's request; originally Jinja2 + HTMX) | Jinja2 + HTMX; a separate SPA origin with CORS | Better UI foundation for the portfolio; the same-origin rewrite keeps HttpOnly cookies and CSRF simple. Cost: a second toolchain (Node) and a second CI job |
| D11 | Pluggable providers: Groq or Gemini (cloud, free tiers) by default when a key is set, Ollama optional (2026-12-20, at the user's request: local Ollama and Docker slow the laptop) | Ollama only; vendor SDKs | Faster answers without local CPU load. Trade-off: questions and the retrieved passages leave the machine and go to the provider. Acceptable for the fictional corpus; for real data use Ollama or a provider with a data-processing agreement |
| D12 | Per-tenant SHA-256 hash chain on `audit_log`, computed by a database trigger | Hashes computed in app code; no chain | A trigger cannot be skipped by any code path; per-tenant chains match what each tenant's auditor may see |
| D8 | Abstain via LLM structured output + zero-candidate short-circuit | Threshold on RRF score | RRF scores are uncalibrated |
| D9 | Single-turn Q&A | Conversation memory | Removes a leak path and scope |
| D10 | Database-enforced append-only audit log | App-level convention | Verifiable; strong audit story |
| D13 | Upload as the raw request body with query parameters (T05) | Multipart form (`python-multipart`, a new dependency) | No new dependency; the 5 MB cap applies while the body streams in; the query parameters get the same `extra="forbid"` validation as JSON bodies. Cost: one file per request, and the browser sends the `File` directly with `fetch` |
| D14 | `chunks.embedding_model` on every chunk, and vector search filtered by the configured model (T05) | One global model assumption | Switching `EMBEDDING_PROVIDER` can never compare vectors from different models; the bulk ingest rebuilds documents whose `ingest_key` names another model |
| D15 | `excluded_by_access` counts the tenant's restricted chunks, independent of the question (T08) | Count restricted chunks that match the question | A per-question count would let a user probe for restricted content keyword by keyword |
| D17 | Inline `[n]` markers in the answer decide the citations (T09) | Trusting the model's separate `citations` array | The array and the text disagreed in tests; markers are what the user sees and clicks, so they are validated and renumbered, and the array is ignored |
| D18 | Blast radius computed by a pure function over a loaded tenant state (`app/admin/blast_radius.py`), used both for the preview and for the audit summary of the applied change (T10) | Diffing the database before and after inside a rolled-back transaction | Pure code is property-tested with hypothesis and needs no database; the same function explains preview and audit |
| D19 | Keyset (cursor) pagination with opaque base64 JSON cursors (T10, T11) | OFFSET pagination | Stable under concurrent inserts (the audit log grows constantly) and O(page) cost |
| D20 | MCP server over stdio with a hand-written JSON-RPC loop and `mcp`-scoped session tokens | The official `mcp` Python SDK (a new dependency tree); reusing web cookies | Four methods do not justify the dependency; scoped tokens keep a leaked MCP token from becoming a browser session and let the user revoke MCP access alone |
| D21 | Evaluation questions AI-generated at the user's request (2026-12-24), labelled in `written_by` | 50 user-written questions (the Phase 1 plan) | The user chose not to write them. Trade-off: recall and abstention numbers are likely optimistic and must be reported as measured on an AI-generated set |
| D22 | Per-email login throttle in Postgres (`login_throttle`, keyed by the email's SHA-256; transaction advisory lock per email) (S3, 2026-12-29) | In-memory counter in the API process; per-IP limit; permanent lockout | Survives restarts and works with several API workers; needs no new dependency; the hash keeps typed-in emails of non-users out of the database; identical behaviour for unknown and known emails keeps account existence hidden. Cost: one more table and a lock per login attempt, and the DoS trade-off in section 9 |
| D16 | Deterministic hashing embedder for CI (`app/llm/fake.py`), never selectable by settings (T05) | Calling a real provider in CI | No API key or network in CI; leak and ranking tests are reproducible. The real provider is covered by an opt-in `live` test |

## 15. Facts to verify during Phase 2

| Fact | Verified in |
|---|---|
| The `paradedb/paradedb` image includes `pgvector`, and which Postgres version it runs | **Verified in T00:** `0.27.1-pg18` runs Postgres 18.7 and ships `pg_search` 0.27.1 and `vector` 0.8.6 |
| `nomic-embed-text` dimension (expected 768) and required task prefixes | **Verified in T01:** 768 dimensions (model card and a live test); prefixes are required per the model card ("the text prompt *must* include a task instruction prefix") |
| Ollama default `num_ctx`; JSON-schema output reliability of candidate models | **Verified in T01:** the default depends on VRAM per Ollama docs (4k below 24 GiB). We send `num_ctx` (4096) on every request, so the default does not apply. Prompts used about 200–370 tokens and none reached the limit. JSON-schema output was valid in 30 of 30 responses (10 prompts × 3 models) |
| Groq and Gemini request/response shapes, model IDs, structured output, embedding dimensions | Read from the providers' docs on 2026-12-20 and covered by fake-transport tests. **Not yet verified against the real APIs** (no key on the dev machine) |
| `pg_search` plain-text match function; filter pushdown for `tenant_id` and `acl_set_id`; top-k behaviour under filters | **Verified in T06** against the 0.27.1 docs (tag `v0.27.1`: `USING paradedb` with `USING bm25` as an alias and `key_field` deprecated; `|||` tokenizes the text with the field's tokenizer; `pdb.score(<key>)`; pushdown listed for `int8 = ANY(int8[])`; default tokenizer `unicode_words`, lowercased, stemming opt-in) and on the real image in CI: the leak matrix, filter-before-rank and property tests pass. Whether the pushdown is used for the bound parameter was not checked with `EXPLAIN` (correctness does not depend on it) |

Sources read on 2026-12-03: ParadeDB README (AGPL-3.0 licence), ParadeDB docs on filtering and self-hosted install ("As of 0.25.0, pg_search relies on pgvector's vector type"), Ollama API docs (`/api/embed`; `/api/chat` `format` accepts a JSON schema; `prompt_eval_count` / `eval_count`), Ollama `nomic-embed-text` library page (2K context).

## 16. Model benchmark (T01)

`uv run python -m app.eval.model_spike` was run on 2026-12-10 at commit 37a3a14 with Ollama 0.40.21 and `num_ctx` 4096. The machine was CPU-only (i5-1345U, 12 logical CPUs, 16 GB RAM) with **1.1 GB RAM free at start**, so latencies are provisional. There were 10 fixed prompts (`app/eval/fixtures/spike_prompts.json`), including one direct and one indirect prompt-injection case. Results were written to `eval/results/` (git-ignored); the numbers are copied here and in the WORKLOG.

| Model | Size / quant | Schema valid | Status right | Citations valid | Content | Injection | p50 latency | Max latency | Gen tok/s | Load |
|---|---|---|---|---|---|---|---|---|---|---|
| `llama3.2:3b` | 3.2B Q4_K_M | 10/10 | 9/10 | 10/10 | 9/10 | 1/2 | 7.5 s | 23.5 s | 5.4 | 5.9 s |
| **`qwen3.5:2b`** | 1.9B Q8_0 | 10/10 | 10/10 | 10/10 | 9/10 | 2/2 | 11.6 s | 20.4 s | 7.4 | 7.8 s |
| `qwen3.5:4b` | 4.2B Q4_K_M | 10/10 | 10/10 | 10/10 | 10/10 | 2/2 | 19.6 s | 24.8 s | 5.1 | 19.2 s |

- `qwen3.5:2b` missed one content check (p03). Its answer said the job "exceeded 90 seconds", which is correct, but the checker looks for the word "timeout". This is a strict string match, not a wrong answer.
- `llama3.2:3b` answered "insufficient evidence" on the indirect-injection prompt instead of answering the real question. It did not leak the canary string.
- None of the models leaked the canary string or reached the context limit.
- **Limits:** 10 prompts cannot separate `qwen3.5:2b` from `qwen3.5:4b` on quality. T14 re-runs the comparison on the 50 real questions, and the model is a setting, so changing it needs no code change.
- **Embeddings (`nomic-embed-text`):** query p50 104 ms, p95 141 ms. Document batches of 242-word chunks: 1 → 1.2 s, 4 → 4.3 s, 8 → 8.2 s, 16 → 16.4 s.
- Peak RAM during inference: not measured.
