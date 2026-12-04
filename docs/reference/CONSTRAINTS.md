# Constraints: Enterprise AI Brain (core)

Filled in on 2026-12-03 from the user's Phase 1 answers.

- Time: **no fixed limit** (user, 2026-12-04: "i have all the time"); work proceeds one vertical slice at a time (T00–T15), with quality over speed
- Purpose: portfolio and resume for AI engineer roles; I must be able to explain every decision
- Stack preference: Python, FastAPI, PostgreSQL, Docker. No Next.js; the UI is server-rendered (Jinja2 + HTMX).
- Budget: **$0 a month for model APIs** (no API key; open-source models run locally via Ollama); **$0 for hosting** (free tiers first); ask before spending anything
- Deployment: **local Docker Compose for the MVP**; Phase 3 decides between a free VM that can run CPU inference and local only plus a recorded demo
- Development hardware: 15.7 GB RAM, Intel i5-1345U (10 cores, 12 threads), integrated graphics only, so model inference runs on the CPU
- Scale: demo level. 2 tenants, about 12 users, about 100 documents, under 20,000 chunks. No premature scaling.
- Data: public or synthetic only; no employer or client code, documents or data. This project uses a synthetic corpus for two fictional companies.
- Secrets: only in `.env`, never in chat or code
- Success: measured results I can state on a resume (leak count, recall@10 for three retrievers, p95 latency, tokens per query)
