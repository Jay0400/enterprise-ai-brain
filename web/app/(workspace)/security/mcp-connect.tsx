"use client";

import { useState } from "react";

import { utc } from "@/components/ui";
import { send } from "@/lib/client-api";
import type { McpToken, McpTokenStatus } from "@/lib/types";

/**
 * Issues a token for the stdio MCP server (POST /api/auth/mcp-token). The token is shown once:
 * only its hash is stored. A new token replaces the old one; "Revoke" ends it at once.
 */
export function McpConnect({ csrfToken, initial }: { csrfToken: string; initial: McpTokenStatus }) {
  const [status, setStatus] = useState(initial);
  const [issued, setIssued] = useState<McpToken | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function create() {
    setBusy(true);
    setError(null);
    const result = await send<McpToken>("POST", "/api/auth/mcp-token", csrfToken);
    if (result.ok) {
      setIssued(result.data);
      setStatus({ ...status, active: true, expires_at: result.data.expires_at });
    } else {
      setError(result.message);
    }
    setBusy(false);
  }

  async function revoke() {
    setBusy(true);
    setError(null);
    const result = await send<null>("DELETE", "/api/auth/mcp-token", csrfToken);
    if (result.ok) {
      setIssued(null);
      setStatus({ ...status, active: false, expires_at: null });
    } else {
      setError(result.message);
    }
    setBusy(false);
  }

  const config = issued
    ? JSON.stringify(
        {
          mcpServers: {
            "enterprise-brain": {
              command: "uv",
              args: ["--directory", "<path to the enterprise-ai-brain repository>", "run", "python", "-m", "app.mcp_server"],
              env: { [issued.token_env]: issued.token },
            },
          },
        },
        null,
        2,
      )
    : null;

  return (
    <div className="rounded-lg border border-hairline text-[13px]">
      <div className="flex flex-wrap items-center gap-3 border-b border-hairline px-4 py-3">
        <span className="flex items-center gap-2">
          <span
            className={`size-1.5 rounded-full ${status.active ? "bg-accent" : "bg-closed"}`}
            aria-hidden="true"
          />
          {status.active && status.expires_at
            ? `Your MCP token is active until ${utc(status.expires_at)}`
            : "You have no active MCP token"}
        </span>
        <span className="ml-auto flex gap-2">
          <button
            type="button"
            onClick={create}
            disabled={busy}
            className="h-8 rounded-md bg-accent px-3.5 font-medium text-white hover:bg-accent/90 disabled:opacity-40"
          >
            {status.active ? "Replace token" : "Create token"}
          </button>
          {status.active && (
            <button
              type="button"
              onClick={revoke}
              disabled={busy}
              className="h-8 rounded-md border border-hairline px-3.5 hover:bg-wash disabled:opacity-40"
            >
              Revoke
            </button>
          )}
        </span>
      </div>
      {error && <p className="border-b border-hairline px-4 py-2 text-alert">{error}</p>}
      {issued && config ? (
        <div className="space-y-2 px-4 py-3">
          <p className="font-medium">Copy it now: this token is shown only once.</p>
          <pre className="overflow-x-auto rounded-md bg-side px-3 py-2.5 font-mono text-[12px] leading-5">{config}</pre>
          <p className="text-muted">
            Or from a terminal in the repository:{" "}
            <code className="font-mono text-[12px] text-ink">
              {issued.token_env}=â€¦ {issued.command}
            </code>
          </p>
        </div>
      ) : (
        <ul className="space-y-1.5 px-4 py-3 leading-5 text-muted">
          <li>
            One read-only tool, <code className="font-mono text-[12px] text-ink">search_enterprise_brain</code>,
            over stdio. It searches as you: the same access filter, inside the ranking SQL.
          </li>
          <li>
            The token works only for the MCP server (never as a web session), is checked on every call, and is
            replaced or revoked here. Every search is written to the audit ledger.
          </li>
          <li>
            Run it with <code className="font-mono text-[12px] text-ink">{status.command}</code> and the token in{" "}
            <code className="font-mono text-[12px] text-ink">{status.token_env}</code>.
          </li>
        </ul>
      )}
    </div>
  );
}
