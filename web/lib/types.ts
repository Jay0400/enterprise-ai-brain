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

export type AuditEvent = {
  id: number;
  occurred_at: string;
  event_type: string;
  user: { id: number; name: string; email: string } | null;
  details: Record<string, unknown>;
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
