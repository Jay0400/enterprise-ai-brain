// Shapes returned by the FastAPI JSON API (see docs/ARCHITECTURE.md section 8).

export type Role = "employee" | "admin" | "auditor";

export type Me = {
  user_id: number;
  email: string;
  name: string;
  role: Role;
  tenant: { slug: string; name: string };
  groups: { slug: string; name: string; kind: "department" | "project" }[];
  csrf_token: string;
  session_expires_at: string;
};

export type DocumentItem = {
  id: string;
  title: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  updated_at: string;
  access: { visibility: "tenant" | "groups"; groups: { slug: string; name: string }[] };
};

// GET /api/admin/documents adds how the document is indexed for search.
export type AdminDocumentItem = DocumentItem & { chunk_count: number; ingested_at: string | null };

export type GroupItem = { slug: string; name: string; kind: "department" | "project" };

// GET /api/admin/groups (T10): with how many people and documents each group covers.
export type AdminGroup = GroupItem & { id: number; members: number; documents: number };

// GET /api/admin/users (T10).
export type AdminUser = {
  id: number;
  email: string;
  name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
  groups: { slug: string; name: string }[];
};

// POST /api/admin/acl/preview and the result of every access change (T10): the blast radius.
export type DocRef = { id: string; title: string; chunks: number };
export type UserImpact = { id: number; name: string; email: string; documents: DocRef[]; chunks: number };
export type Impact = {
  users_gaining: UserImpact[];
  users_losing: UserImpact[];
  documents_unlocked: DocRef[];
  documents_revoked: DocRef[];
  chunks_unlocked: number;
  chunks_revoked: number;
  unchanged: boolean;
};

// Cursor-paginated lists: pass next_cursor back as ?cursor= until it is null.
export type Paged = { next_cursor: string | null };

export type UploadResult = {
  document_id: string;
  title: string;
  chunk_count: number;
  embedding_model: string;
};

export type AuditQuery = {
  question: string | null;
  status: "answered" | "insufficient_evidence" | "searched" | "error" | null;
  answer: string | null;
  retrieved_chunks: number;
  cited_chunk_ids: number[];
  cited_documents: { id: string; title: string | null }[]; // title null: document deleted since
  model: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  timings_ms: Partial<Record<TimingStep, number>>;
};

export type AuditEvent = {
  id: number;
  chain_seq: number;
  row_hash: string; // hex SHA-256
  occurred_at: string;
  event_type: string;
  request_id: string | null;
  user: { id: number; name: string; email: string } | null;
  details: Record<string, unknown>;
  query: AuditQuery | null; // set for "query" events
};

// GET /api/audit/verify: the tenant's hash chain recomputed at checked_at.
export type ChainReport = {
  verified: boolean;
  rows: number;
  head_hash: string | null;
  first_bad_seq: number | null;
  problem: string | null;
  checked_at: string;
};

export type Health = {
  status: "ok" | "unavailable";
  db: "ok" | "unavailable";
  ollama: "ok" | "unavailable" | "not_used";
  llm_provider: string;
  embedding_provider: string;
};

// POST /api/query (T09): a cited answer, or an abstention, plus what the receipt shows.
export type Citation = {
  n: number; // the [n] used in the answer text
  chunk_id: number;
  document_id: string;
  title: string;
  heading_path: string;
  page: number | null;
  char_start: number; // the passage is source[char_start:char_end]
  char_end: number;
  text: string;
  highlights: [number, number][]; // source offsets of the question's words
  bm25_rank: number | null;
  vector_rank: number | null;
  rrf_score: number | null;
};

export type AbstainReason = "no_access" | "no_candidates" | "model_abstained" | "no_valid_citations" | "invalid_output";

export type TimingStep = "access" | "bm25" | "embed" | "vector" | "fuse" | "fetch" | "retrieve" | "llm" | "total";

export type QueryResponse = {
  status: "answered" | "insufficient_evidence";
  answer: string | null;
  citations: Citation[];
  abstain_reason: AbstainReason | null;
  request_id: string | null;
  audit_id: number;
  model: string | null; // "provider/model"; null when the model was not called
  retrieved: number; // chunks after fusion (top 10)
  passages: number; // chunks the model saw
  // Company-wide chunks the access filter removes before ranking, for every question this
  // user asks (deliberately not per question: a per-question count would leak existence).
  excluded_by_access: number;
  rrf_k: number;
  // Measured per step; keys are absent for steps that did not run (e.g. no LLM call).
  timings_ms: Partial<Record<TimingStep, number>>;
};

export type ApiError = {
  error: { code: string; message: string; request_id: string | null };
};

// Demo personas, built from the frozen corpus manifest (development / demo mode only).
export type Persona = {
  email: string;
  name: string;
  role: Role;
  note: string;
  groups: { slug: string; name: string }[];
  readable: number;
  // One entry per tenant document, tenant-wide documents first: true when readable.
  strip: boolean[];
};

export type PersonaTenant = {
  slug: string;
  name: string;
  documents: number;
  groups: number;
  personas: Persona[];
};

// GET/POST /api/auth/mcp-token: a token for the stdio MCP server (app/mcp_server.py). The token
// itself is returned once, by POST, and only its hash is stored.
export type McpTokenStatus = { active: boolean; expires_at: string | null; command: string; token_env: string };
export type McpToken = { token: string; expires_at: string; command: string; token_env: string };
