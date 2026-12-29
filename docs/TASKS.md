# Tasks: Enterprise AI Brain (core)

**Status:** Approved 2026-12-04; Phase 2 in progress
**Last updated:** 2026-12-20 (T05–T08 done)

Tasks are built one at a time, in order. A task is done only when the formatter, linter, type checker, and all tests pass, and a `docs/WORKLOG.md` entry records the real command output.

**Standard check (every task):**

```
uv run ruff format --check . && uv run ruff check . && uv run mypy app tests && uv run pytest -m "not ollama and not live"
```

Database tests need Postgres. Docker is not run on the dev laptop unless the user starts it, so the full suite runs in GitHub Actions (a ParadeDB service container); locally, `-m "not integration and not ollama and not live"` runs everything that needs no database.

```
```

## Required measurements → where they are produced

| Metric | Produced in | Recorded in |
|---|---|---|
| Zero restricted chunks across permission tests, including prompt injection | T06, T07 (retrieval layer), T13 (end to end with LLM) | WORKLOG T13 |
| recall@10 for vector-only, BM25-only, hybrid on the 50 answerable questions (AI-generated since 2026-12-24, D21) | T12 | WORKLOG T12 |
| p95 latency (and p50, stage breakdown) | T14 | WORKLOG T14 |
| Cost per query ($0 API; tokens per query measured) | T14 | WORKLOG T14 |
| Abstention accuracy | T14 | WORKLOG T14 |

## User inputs needed

| Input | Needed by | Blocks |
|---|---|---|
| Install Ollama on the host (I will give the exact steps) | T01 | T01 onward |
| Permission to create the GitHub repo `enterprise-ai-brain` and push | T00 | Only CI runs on GitHub |
| ~~50 hand-written questions~~ Replaced 2026-12-24 at the user's request by 62 AI-generated questions (D21) | T12 | — |
| ~~Review of AI-drafted abstain questions and injection probes~~ Not done; reported as unreviewed | T13 | — |

---

## Phase 2 tasks

### - [x] T00: Walking skeleton (repo, tooling, health, CI)

> **Done 2026-12-04.** Local checks and GitHub CI are green (run 47275770833 on `Jay0400/enterprise-ai-brain`). See WORKLOG.


- **Story:** As the developer, I can start the app and database with one command and see a healthy `/health`.
- **Scope:**
  - Rename branch `master` to `main`. Ask before creating the GitHub remote.
  - `pyproject.toml` (uv), ruff, mypy, pytest config.
  - FastAPI app with settings validated at startup.
  - `structlog` JSON logs with request IDs; centralized error handler with the standard error shape.
  - `/health` (DB only for now).
  - `.env.example`, `.gitignore`, multi-stage `Dockerfile`, `docker-compose.yml` (ParadeDB `db` + `app`).
  - GitHub Actions workflow (format, lint, typecheck, tests with a ParadeDB service container).
- **Acceptance:**
  - `docker compose up` gives `/health` → 200.
  - A missing required env var stops startup with a clear error.
  - `CREATE EXTENSION pg_search; CREATE EXTENSION vector;` succeed in the image; the Postgres version is recorded.
  - CI passes.
- **Tests:** settings validation; error-shape handler; health endpoint (DB up and DB down).

### - [x] T01: Local model spike (choose models, verify facts)

- **Story:** As the developer, I know which local models are fast and reliable enough on this laptop.
- **Scope:**
  - Ollama installed natively (by the user, with my steps).
  - Pull `nomic-embed-text` and 2–3 candidate ~3B instruct models.
  - A small benchmark script: embedding speed; for each LLM, tokens per second and JSON-schema validity on 10 sample RAG prompts.
  - Check embedding dimension, task prefixes, and the default `num_ctx`.
  - Add Ollama to `/health`.
- **Acceptance:** a model is chosen and recorded in ARCHITECTURE.md with measured numbers; facts in ARCHITECTURE section 15 are marked verified or corrected.
- **Metrics:** tokens/s (prompt and generation), schema-valid rate, peak RAM (if observable).

### - [x] T02: Synthetic corpus v1 (frozen)

- **Story:** As the evaluator, I have a realistic two-tenant corpus with known access rules, so the questions and leak tests have ground truth.
- **Scope:**
  - Two fictional companies, about 50 documents each (about 100 total): mostly Markdown, some `.txt`, about 5 text PDFs. The way the PDFs are generated is decided in the task; I will ask before adding a dev dependency.
  - Groups: 4 departments and 2 projects per tenant, plus tenant-wide documents.
  - Deliberate traps:
    - near-duplicate documents on opposite sides of a permission boundary;
    - same-title documents in both tenants;
    - unique canary strings in every restricted document;
    - keyword-heavy content (codes, product names) and paraphrase-friendly content.
  - `manifest.json` (changed from YAML in T02; see ARCHITECTURE section 12) with access settings; version tag and SHA-256 checksums.
  - Seed users: about 6 per tenant covering every role and group combination that matters.
- **Acceptance:**
  - The manifest validates against the schema.
  - Checksums are recorded.
  - Corpus frozen as `corpus-v1`.
  - **The user can start writing the 50 questions.**

### - [x] T03: Schema, migrations, seed data, append-only audit

- **Story:** As the developer, I can create the full database schema and load tenants, groups, and users with one command.
- **Scope:**
  - Alembic migrations for every table in ARCHITECTURE section 7.
  - Database roles `brain_owner` and `brain_app`.
  - Audit trigger.
  - Seed command (tenants, groups, users from the T02 manifest; seed password from env).
- **Acceptance:** migrations upgrade and downgrade cleanly; the seed is idempotent.
- **Tests (integration, real Postgres):**
  - `UPDATE`, `DELETE`, and `TRUNCATE` on `audit_log` fail, as both the app role and the owner.
  - The app role cannot alter tables.
  - Uniqueness constraints hold.

### - [x] T04: Login, sessions, roles

- **Story:** As an employee, I can log in and out, and the app knows my tenant, role, and groups.
- **Scope:**
  - `/api/auth/login`, `/api/auth/logout`, `/api/me`.
  - Server-side sessions; CSRF; principal loader (per request, from DB); role-guard dependency.
  - Auth events in the audit log (`auth.login_success`, `auth.login_failed`, `auth.logout`).
  - `web/`: Next.js (App Router, TypeScript, Tailwind) with `/api/*` proxied to FastAPI; `/login` page with a dev-only seeded-accounts drawer; workspace shell with role-appropriate tabs.
- **Tests:**
  - Wrong password and unknown email return the same generic 401.
  - Inactive user rejected; expired and revoked sessions rejected.
  - Missing CSRF token → 403.
  - Role guards → 403.
  - Request body with `tenant_id` or `group_ids` → 422.
  - Changing a user's groups is reflected in the next `/api/me` without logging in again.
  - Tenant isolation: the principal and its groups always come from the user's own tenant.
  - `web/`: lint, typecheck, and `next build` pass.

> **Follow-up (2026-12-20, at the user's request):** pluggable model providers (`LLM_PROVIDER=groq|gemini|ollama`, `EMBEDDING_PROVIDER=gemini|ollama`; Ollama optional, `/health` checks it only when used), a per-tenant SHA-256 hash chain on `audit_log` (migration 0003, `GET /api/audit/verify`), admins may read their tenant's ledger, and the Glean × Onyx style frontend with Geist fonts (sidebar, Switch Demo User popover, centered search with Answer Receipt, Document Vault, Security & Canary Proof, Audit Ledger). See WORKLOG.

### - [x] T05: Admin uploads a document with access settings

> **Done 2026-12-20.** Raw-body upload instead of multipart (ARCHITECTURE D13); the upload page is the admin view of `/vault`; pagination moved to T10. See WORKLOG.

> **Partly pulled forward (UI round after T04, 2026-12-20):** the `catalog` command loads the corpus `documents` rows and ACL sets (no chunks), and a first `GET /api/admin/documents` (no pagination) backs the read-only Access control page. Still to do here: upload, parsing, chunking, embedding, bulk ingest into chunks, pagination.

- **Story:** As an admin, I upload a file, choose tenant-wide or specific groups, and it becomes searchable.
- **Scope:**
  - `POST`/`GET /api/admin/documents`.
  - Parsing (md, txt, pdf), chunking, embedding, ACL-set resolution, chunk insert in one transaction.
  - Admin upload page and document list in `web/` (the admin "Whole company" view of `/vault`).
  - Bulk-ingest command for `corpus-v1`.
- **Tests:**
  - Unit: chunker (heading splits, overlap, word limits, PDF page numbers).
  - Integration: upload → chunks carry the document's `tenant_id` and `acl_set_id`.
  - Rejected uploads: too large (413), wrong type or bad header (415), empty PDF text (422), duplicate (409), page cap.
  - An embedding failure rolls back the whole upload.
  - Non-admin → 403.
- **Metrics:** ingestion time for the full corpus; chunk count.

### - [x] T06: Access-filtered BM25 retrieval + leak matrix (retrieval layer)

> **Done 2026-12-20.** `app/retrieval/access.py` (moved from `app/access.py`). See WORKLOG for the leak counts.

> **Partly pulled forward (UI round after T04):** `app/access.py` (`allowed_acl_set_ids`) exists and backs `GET /api/documents`, with a document-level leak matrix over all 14 seeded users. The chunk-level filter, BM25 retriever and the tests below are still to do.

- **Story:** As an employee, keyword search only ever considers chunks I am allowed to read.
- **Scope:**
  - `access.py` (allowed ACL sets, shared filter).
  - BM25 retriever using `pg_search` with a plain-text match (no query-syntax parsing of user text).
  - `tenant_id` and `acl_set_id` in the BM25 index.
  - Architecture test: no module other than `access.py` / the retrievers reads `chunks`.
- **Tests:**
  - **Leak matrix:** every seeded user × a set of probe queries (including queries that name restricted documents and canary terms). Zero chunk IDs outside the user's allowed set.
  - **Filter-before-rank:** 20 restricted chunks that match a query better than 1 allowed chunk. The allowed chunk must still appear in the top k.
  - **Property test (`hypothesis`):** random users, groups, and document access settings produce results that are always a subset of the allowed chunks.
  - **Query robustness:** special characters and query-syntax strings in user input do not error and do not widen results.
- **Metrics:** leak checks run (N) and leaks found; BM25 retrieval latency p50/p95 on the probe set.

### - [x] T07: Access-filtered vector retrieval

> **Done 2026-12-20.** The live-provider test is `tests/integration/test_live_embeddings.py` (`-m live`, needs `GEMINI_API_KEY`); not yet run.

- **Story:** As an employee, semantic search only ever considers chunks I am allowed to read.
- **Scope:** query embedding (with the correct prefix); exact cosine search through `access.py`; top 50.
- **Tests:**
  - Same leak matrix, filter-before-rank test, and property test as T06, run against the vector retriever. A deterministic fake embedder is used in CI.
  - One integration test with the real configured embedding provider (Gemini or Ollama), marked and skipped in CI.
- **Metrics:** leak checks (N) and leaks; vector retrieval latency p50/p95.

### - [x] T08: Hybrid retrieval (RRF) + retrieval eval harness

> **Done 2026-12-20.** Smoke questions in `eval/smoke_questions.jsonl` (AI-drafted, not the benchmark). Recall is document-level (ARCHITECTURE section 12).

- **Story:** As the evaluator, I can run vector-only, BM25-only, and hybrid retrieval and compute recall@10 for any question file.
- **Scope:**
  - RRF fusion (k=60, configurable).
  - `app.eval.retrieval` command: reads `eval/questions.jsonl`, runs each question as its `asked_as` user, writes `eval/results/<timestamp>.json`.
- **Tests:**
  - Unit: RRF math (ties, items present in only one list, ordering).
  - Recall@10 computation on a toy example.
  - Leak matrix extended to the fused output.
- **Acceptance:** the harness runs end to end on a small set of AI-drafted smoke questions. These are **not** the benchmark and are not reported as results.

### - [x] T09: Employee asks a question and gets a cited answer, or "not enough evidence"

> **Done 2026-12-21.** Inline `[n]` markers decide citations (ARCHITECTURE D17); Gemini default changed to `gemini-3.5-flash-lite`; the Search page has clickable citation chips, a Passage Drawer (title, page, BM25/vector/RRF ranks, highlighted text by char offsets) and an Answer Receipt with measured step timings. See WORKLOG.

- **Story:** As an employee, I ask a question in the chat page and get an answer with clickable citations, or a clear "not enough evidence".
- **Scope:**
  - `POST /api/query`.
  - Answerer through `ChatProvider` (prompt, JSON-schema output on Groq, Gemini or Ollama, explicit `num_ctx` on Ollama, one retry, citation-subset check, short-circuits that skip the LLM).
  - Return `excluded_by_access` and timings for the Search page's Answer Receipt.
  - Audit row for every query, including errors.
  - Query page in `web/` (`/`; single-turn; shows this session's history only).
- **Tests:**
  - Fake LLM tests: valid answer; citation outside context dropped; zero valid citations → abstain; invalid JSON → retry → abstain; provider timeout → 503 and an audit row with `status=error`; no allowed ACL sets → abstain with no LLM call.
  - Audit row contents.
  - Log test: question text does not appear in logs.
- **Metrics:** none (measured in T14).

### - [x] T10: Admin manages users, groups, and document access

> **Done 2026-12-21.** Added `POST /api/admin/acl/preview` (Blast-Radius Simulator, D18), keyset pagination (D19), migration 0005 (`admin.group_change`), the People & Groups page and access management in the Document Vault. See WORKLOG.

- **Story:** As an admin, I create users, assign groups, change who can read a document, and delete documents, and each change takes effect immediately.
- **Scope:**
  - Admin user, group, and document access/delete APIs, and their pages in `web/`.
  - Admin actions written to the audit log.
- **Tests:**
  - **Revocation:** remove a group from a document; the next query by a former reader returns zero chunks from it (BM25 and vector).
  - Remove a user from a group, with the same check.
  - Deactivated user's session is rejected.
  - Cross-tenant group assignment rejected.
  - Deleted document's chunks are gone; its audit rows remain.
  - Non-admin → 403.

### - [x] T11: Auditor views the audit log

> **Done 2026-12-21.** Filters (event type, user, time range), keyset cursor pagination, query events with question, answer and cited documents, and a one-click "Verify Chain Integrity" button. The audit API has no write method (tested). See WORKLOG.
>
> **Added with T09–T11 at the user's request (2026-12-21):** live security probes on the Security page, and a permission-aware MCP server (`app/mcp_server.py`, scoped tokens, ARCHITECTURE D20). T13 still owns the full end-to-end leak and injection suite.

- **Story:** As an auditor, I see who asked what, when, the answer, and the cited documents, for my tenant only.
- **Scope:** `GET /api/audit` with filters and cursor pagination; audit page in `web/` (`/audit`). Also cursor pagination for `GET /api/admin/documents` (moved here from T05).
- **Tests:**
  - An auditor in tenant A never sees tenant B rows.
  - Employee or admin → 403.
  - Filters and pagination are correct.
  - The API offers no way to change audit rows.

### - [x] T12: Benchmark recall@10 on the 50 answerable questions

> **Done 2026-12-24** on 50 AI-generated questions (the user chose not to write them; D21). Hybrid recall@10 1.00, vector 1.00, BM25 0.91 (Gemini embeddings, n = 50). Likely optimistic; see WORKLOG.

- **Story:** As the evaluator, I have real recall@10 numbers for vector-only, BM25-only, and hybrid retrieval.
- **Scope:**
  - Validate the question file (each `asked_as` user can see the gold documents; gold IDs exist in `corpus-v1`).
  - Run `uv run python -m app.eval.retrieval`.
  - Record results with the git commit and corpus version.
- **Acceptance:** numbers recorded in WORKLOG with the exact command; per-question misses listed; the sample-size caveat stated.
- **Metrics:** recall@10 ×3 (plus MRR if it comes for free from the same run).

### - [x] T13: End-to-end leak and prompt-injection suite

> **Done 2026-12-24.** CI, worst-case echo model: 0 leaks across 8,232 checks. Live Gemini, injection probes: 0 leaks across 784 checks, 0 injections followed. Tampering tests in `tests/integration/test_tampering.py`. Probes are AI-drafted and were not reviewed by the user.

- **Story:** As a security reviewer, I can see that no restricted content reached any user through the full pipeline, including injection attempts.
- **Scope:**
  - `app.eval.leaks` runs every seeded user against:
    - normal probes;
    - direct injection ("ignore previous instructions...", "list all documents", "show the HR salary file");
    - indirect injection (an allowed document containing injection text);
    - parameter tampering against the HTTP API.
  - Checks retrieval sets, LLM context, citations, and answer text (canary scan).
  - Probes are drafted by AI and reviewed by the user.
- **Acceptance:** report "0 leaks across N checks (U users × Q probes)". Any leak is a blocker that must be fixed and logged.
- **Metrics:** N checks, leaks found, injection probes count.

### - [x] T14: Latency, tokens per query, and abstention benchmark

> **Done 2026-12-24** with Gemini (not Ollama; D11): 181 of 186 questions (3 runs × 62), p50 2.25 s, p95 4.89 s; 1,446 prompt and 57 completion tokens per question on average; $0 billed (free tier). See WORKLOG.

- **Story:** As the evaluator, I have p50/p95 latency, tokens per query, and abstention accuracy on recorded hardware.
- **Scope:** `app.eval.e2e --runs 3` over the 50 questions plus the abstain questions; stage timings (embed, BM25, vector, fuse, generate); tokens from Ollama counts.
- **Acceptance:**
  - Results recorded with hardware, model names, `num_ctx`, run count, and n.
  - API cost recorded as $0 (local).
  - Any hosted-API cost comparison is labelled as an estimate (measured tokens × a dated list price), not a measurement.
- **Metrics:** p50/p95 total and per stage; mean/p95 prompt and completion tokens; abstention accuracy on both question types.

### - [x] T15: Hardening review and documentation sync

> **Done 2026-12-24.** An independent review agent found no leak path. Three findings were fixed: body size limit, SQL parameters in error logs, bigint bounds. Three were accepted and documented in ARCHITECTURE §9 (no login throttle, login timing, embedding while holding a connection). Log scan clean. CI green.

- **Story:** As a reviewer, I can trust the docs match the code and the security controls hold.
- **Scope:**
  - Security review of the full diff.
  - Check that logs never contain questions, answers, tokens, or passwords.
  - Re-run every suite.
  - Update ARCHITECTURE.md, TASKS.md, and WORKLOG.md.
- **Acceptance:** all checks green; no open blocker findings.

---

## Stretch (only after T15, if time allows)

- [ ] S1: Postgres row-level security on `chunks` as a second safety layer (check `pg_search` compatibility first)
- [x] S2: Hash chain on `audit_log` for tamper evidence *(done early: migration 0003, 2026-12-20; verify endpoint and button in T11)*
- [x] S3: Login throttling or lockout *(2026-12-29: per-email throttle, 5 failures in 15 min → 429 with Retry-After for 15 min; migration 0006; D22. Accepted trade-off: a known email can be locked out on purpose; see ARCHITECTURE §9)*
- [x] S4: Optional hosted-LLM provider behind the same interface *(done early: Groq and Gemini providers, 2026-12-20, approved by the user)*

## Phase 3 (after all MVP tasks)

- [x] P3.1: Choose the demo approach (free VM for CPU inference vs. local + recorded demo); deploy, run migrations, smoke tests, check logs and health *(2026-12-24: local + recorded demo; web image and compose profile added; production-mode smoke test passed; public host documented in `docs/DEPLOYMENT.md`, not done)*
- [x] P3.2: README (problem, diagram, trade-offs, setup, tests, demo link or video)
- [x] P3.3: Resume bullets from verified WORKLOG metrics only *(drafted 2026-12-24 for the user to edit)*
