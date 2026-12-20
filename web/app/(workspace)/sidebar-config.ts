// Shared by the server sidebar and the client shell (constants cannot cross a "use client"
// boundary as plain values).

export const SIDEBAR_COOKIE = "sidebar";

export type NavIcon = "search" | "vault" | "people" | "shield" | "ledger";
export type NavItem = { href: string; label: string; icon: NavIcon };
export type StatusItem = { label: string; value: string; state: "ok" | "down" | "off" };
