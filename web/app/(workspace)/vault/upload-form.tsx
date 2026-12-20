"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import type { ApiError, GroupItem, UploadResult } from "@/lib/types";

const MAX_BYTES = 5 * 1024 * 1024; // the API enforces the same limit (413)

type Status =
  | { kind: "idle" }
  | { kind: "uploading" }
  | { kind: "done"; result: UploadResult }
  | { kind: "error"; message: string };

/**
 * Admin upload: the file goes to POST /api/admin/documents as the raw request body, with its
 * name and access settings as query parameters. The API parses, chunks and embeds it, and
 * stores the document, its chunks and an audit row in one transaction.
 */
export function UploadForm({
  csrfToken,
  tenantName,
  groups,
}: {
  csrfToken: string;
  tenantName: string;
  groups: GroupItem[];
}) {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [visibility, setVisibility] = useState<"tenant" | "groups">("tenant");
  const [chosen, setChosen] = useState<string[]>([]);
  const [status, setStatus] = useState<Status>({ kind: "idle" });

  const tooBig = file !== null && file.size > MAX_BYTES;
  const needsGroups = visibility === "groups" && chosen.length === 0;
  const canSubmit = file !== null && !tooBig && !needsGroups && status.kind !== "uploading";

  function toggle(slug: string) {
    setChosen((current) => (current.includes(slug) ? current.filter((s) => s !== slug) : [...current, slug]));
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!file || !canSubmit) return;
    setStatus({ kind: "uploading" });
    const params = new URLSearchParams({ filename: file.name, visibility });
    if (title.trim()) params.set("title", title.trim());
    if (visibility === "groups") chosen.forEach((slug) => params.append("group", slug));
    try {
      const response = await fetch(`/api/admin/documents?${params}`, {
        method: "POST",
        headers: { "X-CSRF-Token": csrfToken, "Content-Type": "application/octet-stream" },
        body: file,
        signal: AbortSignal.timeout(120_000),
      });
      if (response.status === 201) {
        setStatus({ kind: "done", result: (await response.json()) as UploadResult });
        setFile(null);
        setTitle("");
        router.refresh();
        return;
      }
      const body = (await response.json().catch(() => null)) as ApiError | null;
      setStatus({ kind: "error", message: body?.error.message ?? `Upload failed (${response.status}).` });
    } catch {
      setStatus({ kind: "error", message: "Upload failed: the server did not respond in time." });
    }
  }

  const departments = groups.filter((g) => g.kind === "department");
  const projects = groups.filter((g) => g.kind === "project");

  return (
    <form onSubmit={submit} className="mb-8 rounded-xl border border-hairline bg-canvas p-5" aria-labelledby="upload-title">
      <div className="flex items-baseline justify-between gap-4">
        <h2 id="upload-title" className="text-[15px] font-semibold text-ink">
          Add a document
        </h2>
        <p className="text-[12px] text-faint">.md, .txt or .pdf · up to 5 MB · parsed, chunked and embedded on upload</p>
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <label className="block text-[13px]">
          <span className="mb-1.5 block font-medium text-ink">File</span>
          <input
            type="file"
            accept=".md,.markdown,.txt,.pdf"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              setStatus({ kind: "idle" });
            }}
            className="block w-full text-[13px] text-muted file:mr-3 file:rounded-md file:border file:border-hairline file:bg-side file:px-3 file:py-1.5 file:text-[13px] file:text-ink"
          />
          {tooBig && <span className="mt-1 block text-[12px] text-alert">This file is larger than 5 MB.</span>}
        </label>
        <label className="block text-[13px]">
          <span className="mb-1.5 block font-medium text-ink">
            Title <span className="font-normal text-faint">(optional; defaults to the first heading)</span>
          </span>
          <input
            type="text"
            value={title}
            maxLength={200}
            onChange={(e) => setTitle(e.target.value)}
            className="h-9 w-full rounded-md border border-hairline px-3 text-[13px] text-ink outline-none focus:border-accent"
          />
        </label>
      </div>

      <fieldset className="mt-5 text-[13px]">
        <legend className="mb-2 font-medium text-ink">Who can read it</legend>
        <div className="flex flex-wrap gap-5">
          <label className="flex items-center gap-2">
            <input type="radio" name="visibility" checked={visibility === "tenant"} onChange={() => setVisibility("tenant")} />
            Everyone at {tenantName}
          </label>
          <label className="flex items-center gap-2">
            <input type="radio" name="visibility" checked={visibility === "groups"} onChange={() => setVisibility("groups")} />
            Only members of these groups
          </label>
        </div>
        {visibility === "groups" && (
          <div className="mt-3 grid gap-3 rounded-lg bg-side p-3 md:grid-cols-2">
            {[
              { label: "Departments", items: departments },
              { label: "Projects", items: projects },
            ].map((column) => (
              <div key={column.label}>
                <p className="mb-1.5 text-[11px] font-medium tracking-wide text-faint uppercase">{column.label}</p>
                <div className="flex flex-wrap gap-x-4 gap-y-1.5">
                  {column.items.map((g) => (
                    <label key={g.slug} className="flex items-center gap-1.5">
                      <input type="checkbox" checked={chosen.includes(g.slug)} onChange={() => toggle(g.slug)} />
                      {g.name}
                    </label>
                  ))}
                </div>
              </div>
            ))}
            {needsGroups && <p className="text-[12px] text-alert md:col-span-2">Choose at least one group.</p>}
          </div>
        )}
      </fieldset>

      <div className="mt-5 flex items-center gap-4">
        <button
          type="submit"
          disabled={!canSubmit}
          className="h-9 rounded-md bg-accent px-4 text-[13px] font-medium text-white disabled:opacity-40"
        >
          {status.kind === "uploading" ? "Uploading and indexing…" : "Upload and index"}
        </button>
        <p role="status" aria-live="polite" className="text-[13px]">
          {status.kind === "done" && (
            <span className="text-ink">
              Added “{status.result.title}”: {status.result.chunk_count} chunks indexed with{" "}
              <span className="font-mono text-[12px]">{status.result.embedding_model}</span>.
            </span>
          )}
          {status.kind === "error" && <span className="text-alert">{status.message}</span>}
        </p>
      </div>
    </form>
  );
}
