import "server-only";

import { readFile } from "node:fs/promises";
import path from "node:path";

import type { DemoTenant, Role } from "./types";

type ManifestUser = { email: string; name: string; role: Role; groups: string[] };
type Manifest = {
  tenants: { slug: string; name: string; users: ManifestUser[] }[];
};

const ROLE_ORDER: Record<Role, number> = { admin: 0, auditor: 1, employee: 2 };

/**
 * Seeded demo accounts for the login page, read from the frozen corpus manifest.
 *
 * Development only (`npm run dev`): in a production build NODE_ENV is "production", so this
 * returns null before touching the file system or DEMO_USER_PASSWORD.
 */
export async function loadDemoAccounts(): Promise<{
  tenants: DemoTenant[];
  password: string | null;
} | null> {
  if (process.env.NODE_ENV !== "development") return null;

  const manifestPath = path.join(process.cwd(), "..", "data", "corpus", "manifest.json");
  let manifest: Manifest;
  try {
    manifest = JSON.parse(await readFile(manifestPath, "utf8")) as Manifest;
  } catch {
    return null; // no corpus checked out next to web/: just hide the drawer
  }

  const tenants = manifest.tenants.map((tenant) => ({
    slug: tenant.slug,
    name: tenant.name,
    accounts: tenant.users
      .map(({ email, name, role, groups }) => ({ email, name, role, groups }))
      .sort((a, b) => ROLE_ORDER[a.role] - ROLE_ORDER[b.role] || a.name.localeCompare(b.name)),
  }));
  return { tenants, password: process.env.DEMO_USER_PASSWORD || null };
}
