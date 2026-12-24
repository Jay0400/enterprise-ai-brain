import { cookies } from "next/headers";

import { apiGet, requireMe } from "@/lib/api";
import { getHealth } from "@/lib/health";
import type { Health, McpTokenStatus, Role } from "@/lib/types";

import { SIDEBAR_COOKIE, type NavItem, type StatusItem } from "./sidebar-config";
import { SidebarShell } from "./sidebar-shell";

// Which roles see which section. The API enforces the same rules; hiding a link is courtesy.
const ALL: readonly Role[] = ["employee", "admin", "auditor"];
const NAV: { item: NavItem; roles: readonly Role[] }[] = [
  { item: { href: "/", label: "Search", icon: "search" }, roles: ALL },
  { item: { href: "/vault", label: "Document Vault", icon: "vault" }, roles: ALL },
  { item: { href: "/people", label: "People & Groups", icon: "people" }, roles: ["admin"] },
  { item: { href: "/security", label: "Security & Canary Proof", icon: "shield" }, roles: ALL },
  { item: { href: "/audit", label: "Audit Ledger", icon: "ledger" }, roles: ["auditor", "admin"] },
];

function statuses(health: Health | null, mcp: McpTokenStatus | null): StatusItem[] {
  if (!health) {
    return [{ label: "API", value: "unreachable", state: "down" }];
  }
  const items: StatusItem[] = [
    { label: "Answers", value: health.llm_provider, state: "ok" },
    { label: "Embeddings", value: health.embedding_provider, state: "ok" },
  ];
  if (health.ollama !== "not_used") {
    items.push({
      label: "Ollama",
      value: health.ollama === "ok" ? "running" : "down",
      state: health.ollama === "ok" ? "ok" : "down",
    });
  }
  items.push(
    mcp?.active
      ? { label: "MCP server", value: "stdio · token active", state: "ok", detail: mcp.command }
      : { label: "MCP server", value: "stdio · no token", state: "off", detail: mcp?.command },
  );
  return items;
}

// The MCP server runs as a separate stdio process on the user's machine, so the web app cannot
// see it running; what it can show truthfully is whether this user has a usable token.
async function mcpStatus(): Promise<McpTokenStatus | null> {
  try {
    return await apiGet<McpTokenStatus>("/api/auth/mcp-token");
  } catch {
    return null;
  }
}

export async function Sidebar() {
  const [me, health, jar, mcp] = await Promise.all([requireMe(), getHealth(), cookies(), mcpStatus()]);
  return (
    <SidebarShell
      initiallyCollapsed={jar.get(SIDEBAR_COOKIE)?.value === "collapsed"}
      items={NAV.filter((n) => n.roles.includes(me.role)).map((n) => n.item)}
      statuses={statuses(health, mcp)}
    />
  );
}
