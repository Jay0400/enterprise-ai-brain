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

export type ApiError = {
  error: { code: string; message: string; request_id: string | null };
};

export type DemoAccount = {
  email: string;
  name: string;
  role: Role;
  groups: string[];
};

export type DemoTenant = {
  slug: string;
  name: string;
  accounts: DemoAccount[];
};
