# PRD: Enterprise AI Brain (core)

**Status:** Draft for approval (Phase 1)
**Last updated:** 2026-12-03

## 1. Problem

Employees need answers from company documents. A normal RAG chatbot searches every document, so it can quote a salary sheet to someone who should never see it. The access check has to happen *before* any document text reaches the search ranking or the language model, not after.

This project builds a question-answering service where:

- every answer comes only from documents the asking user is allowed to see;
- every answer cites its sources, or says there is not enough evidence;
- every question is recorded in an audit log that nobody can edit.

The main deliverable is a **measured** result: zero restricted chunks leaked across a defined test matrix, and a recall comparison of BM25, vector, and hybrid retrieval.

## 2. Users (per tenant)

| Role | Can do | Cannot do |
|---|---|---|
| **Employee** | Ask questions; see answers and citations from documents their groups allow | Manage anything; see the audit log |
| **Admin** | Manage users, groups, and documents (upload, change access, delete); ask questions | Read documents outside their own groups in chat (no admin bypass); see the audit log |
| **Auditor** | Read the full audit log for their tenant; ask questions | Manage users or documents; read documents outside their own groups in chat |

Every user belongs to exactly one tenant. No user or screen crosses tenants.

## 3. Access policy

- **Groups** decide what a user can read. Departments (HR, Finance, ...) and projects (Project Atlas, ...) are both groups.
- **Roles** decide what a user can *do*, not what they can read.
- A document is either **tenant-wide** (every user in the tenant can read it) or **restricted to groups** (users in at least one of those groups can read it).
- Rules only allow access. There are no deny rules, per-user grants, or permissions inherited from folders.
- Changing a document's groups or a user's groups takes effect on the next question.
- Asking for a document you cannot see returns "not found", so its existence is not revealed.
- **Auditor visibility (policy decision):** auditors see full audit records in their own tenant: who asked, the question, the answer, and the cited document titles. An answer can quote a document the auditor is not grouped for. This is deliberate: an auditor is a trusted compliance role.

## 4. MVP scope (in)

1. Login with email and password. The user's tenant, role, and groups come from the database.
2. Admins upload `.md`, `.txt`, and text-based `.pdf` files and choose who can read each one. The system parses, chunks, embeds, and indexes the document, and copies the access metadata onto every chunk.
3. The access filter runs inside both the BM25 and the vector search query, before ranking. Restricted chunks are never candidates.
4. Hybrid retrieval merges both result lists with Reciprocal Rank Fusion (RRF).
5. Answers come from a local open-source LLM. The answer cites chunk IDs; citations not in the provided context are rejected. If there is not enough evidence, the system says so.
6. An append-only audit log of every question and every admin change, enforced by the database.
7. Three server-rendered pages: chat, admin (users, groups, documents), and audit log.
8. A synthetic corpus for two fictional tenants, plus evaluation scripts for the required metrics.

## 5. Explicitly out of scope

**From the original brief:** reranking, semantic citation verification, agentic retrieval, graph search, code search, healthcare data.

**Cut during Phase 1:**

- Multi-turn conversation memory. Each question is answered on its own; the chat page only shows this session's history.
- Streaming responses.
- SSO/OAuth, self-signup, password reset, and MFA. Users are seeded or created by an admin.
- Deny rules, per-user document grants, folder hierarchies, and document versioning.
- OCR, scanned PDFs, tables, images, `.docx`, `.pptx`.
- Background ingestion queues (Celery, Redis). Ingestion runs during the upload request, with a size cap.
- Hosted LLM APIs (no API key available). The design keeps the LLM behind an interface so one can be added later.
- A cross-tenant super-admin UI. Tenants are created by a seed script.
- An approximate-nearest-neighbour (HNSW) vector index. It isn't needed at demo scale and would weaken the filter-before-ranking guarantee.
- Postgres row-level security as a second safety layer. This is a stretch goal, once compatibility with the BM25 extension is checked.
- Login rate limiting or lockout. This is a stretch goal.

## 6. Success metrics (all measured, recorded in `docs/WORKLOG.md`)

| Metric | Definition | Target |
|---|---|---|
| **Restricted-chunk leaks** | Count of chunks the asker may not read that appear in BM25 results, vector results, fused results, LLM context, citations, or (by canary string) the answer text. Measured across every test user × probe query, including prompt-injection probes. Reported as "0 leaks across N checks". | 0 |
| **recall@10** (vector, BM25, hybrid) | Per question: share of the gold source documents that appear among the documents of the top-10 retrieved chunks, as the question's `asked_as` user. Averaged over the 50 answerable questions (AI-generated at the user's request since 2026-12-24; see ARCHITECTURE D21). | Report as measured; no target |
| **Abstention accuracy** | On about 10 "should abstain" questions, the share answered "not enough evidence". On answerable questions, the share wrongly abstained. | Report as measured |
| **p50 / p95 latency** | Server-side time from request to response, split into embed, retrieve, and generate stages. The 50-question set is run 3 times (n=150). Hardware is recorded alongside. | Report as measured |
| **Cost per query** | API cost is $0, because models run locally. Tokens per query (prompt and completion) are recorded from Ollama's response counts. | Report as measured |

Note on sample size: with 50 questions, each question moves recall@10 by 2 percentage points. Differences under about 5–10 points between methods should not be claimed as real.

## 7. Constraints and assumptions

- **Budget:** $0. Open-source models run locally through Ollama, and no paid services are used.
- **Development hardware:** 15.7 GB RAM, Intel i5-1345U (10 cores, 12 threads), integrated graphics only. All inference runs on the CPU, so answer generation will take seconds rather than milliseconds.
- **Scale:** demo level. 2 tenants, about 12 users, about 100 documents, fewer than 20,000 chunks.
- **Data:** synthetic only, with fictional companies and people.
- **Time budget:** no fixed limit (confirmed 2026-12-04).

## 8. Risks

| Risk | Mitigation |
|---|---|
| CPU inference is slow, so p95 latency may be tens of seconds | Choose a ~3B model by benchmark (T01); report retrieval latency separately from generation latency |
| Small models may break the JSON output format or follow injected instructions | Use Ollama's JSON-schema output with one retry, then abstain. The security guarantee does not depend on the model, because it never receives restricted text. |
| The BM25 extension may not push the access filter into its top-k search, which would lose recall (not leak) | Use scalar access columns (a documented pushdown pattern); a dedicated filter-before-rank test (T06) |
| Synthetic corpus and questions can favour one retriever | Planned: the user writes questions after the corpus is frozen. **Changed 2026-12-24:** the user chose AI-generated questions, so this mitigation no longer applies; results are labelled as measured on an AI-generated set and treated as optimistic. The corpus still includes keyword-heavy and paraphrase cases |
| No free host can run a local LLM well | MVP is local (Docker Compose); hosting is decided in Phase 3 |

## 9. Open questions

1. ~~Hours per week and target number of weeks.~~ Resolved 2026-12-04: no fixed limit.
2. Phase 3 demo approach: a free VM that can run Ollama on the CPU, or local only plus a recorded demo video.
