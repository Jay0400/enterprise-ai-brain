import "server-only";

import { readFile } from "node:fs/promises";
import path from "node:path";

import type { PersonaTenant, Role } from "./types";

type Manifest = {
  tenants: {
    slug: string;
    name: string;
    groups: { slug: string; name: string }[];
    users: { email: string; name: string; role: Role; groups: string[]; note?: string }[];
  }[];
  documents: { id: string; tenant: string; visibility: "tenant" | "groups"; groups: string[] }[];
};

const ROLE_ORDER: Record<Role, number> = { admin: 0, auditor: 1, employee: 2 };

/**
 * Demo mode: on under `npm run dev`, or when DEMO_MODE=true (for a hosted demo). Off otherwise,
 * so a normal production build never shows seeded accounts.
 */
export function demoModeEnabled(): boolean {
  return process.env.NODE_ENV === "development" || process.env.DEMO_MODE === "true";
}

/** Server-only: the seeded users' password. Never sent to the browser. */
export function demoPassword(): string | null {
  return demoModeEnabled() ? process.env.DEMO_USER_PASSWORD || null : null;
}

/**
 * The seeded people of both companies, read from the frozen corpus manifest, with how many of
 * their company's documents each can read. The numbers come from the same rule the API
 * enforces (tenant-wide, or sharing a group), and the API's own tests check that they match.
 */
export async function loadPersonas(): Promise<PersonaTenant[] | null> {
  if (!demoModeEnabled()) return null;

  const manifestPath = path.join(process.cwd(), "..", "data", "corpus", "manifest.json");
  let manifest: Manifest;
  try {
    manifest = JSON.parse(await readFile(manifestPath, "utf8")) as Manifest;
  } catch {
    return null; // corpus not available next to web/: no demo picker
  }

  return manifest.tenants.map((tenant) => {
    const groupNames = new Map(tenant.groups.map((g) => [g.slug, g.name]));
    // Tenant-wide documents first, so every strip starts with the block everyone shares.
    const documents = manifest.documents
      .filter((d) => d.tenant === tenant.slug)
      .sort((a, b) => Number(a.visibility !== "tenant") - Number(b.visibility !== "tenant"));

    const personas = tenant.users
      .map((user) => {
        const strip = documents.map(
          (d) => d.visibility === "tenant" || d.groups.some((g) => user.groups.includes(g)),
        );
        return {
          email: user.email,
          name: user.name,
          role: user.role,
          note: user.note ?? "",
          groups: user.groups.map((slug) => ({ slug, name: groupNames.get(slug) ?? slug })),
          readable: strip.filter(Boolean).length,
          strip,
        };
      })
      .sort((a, b) => ROLE_ORDER[a.role] - ROLE_ORDER[b.role] || a.name.localeCompare(b.name));

    return {
      slug: tenant.slug,
      name: tenant.name,
      documents: documents.length,
      groups: tenant.groups.length,
      personas,
    };
  });
}
