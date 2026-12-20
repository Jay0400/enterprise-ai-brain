// Browser-side calls to the FastAPI JSON API through the Next.js /api rewrite. The session
// cookie travels automatically; state-changing requests carry the CSRF token from /api/me.

import type { ApiError } from "./types";

export type Result<T> = { ok: true; status: number; data: T } | { ok: false; status: number; message: string };

export async function send<T>(
  method: "GET" | "POST" | "PATCH" | "DELETE",
  path: string,
  csrfToken: string,
  body?: unknown,
  timeoutMs = 30_000,
): Promise<Result<T>> {
  try {
    const response = await fetch(path, {
      method,
      headers: {
        "X-CSRF-Token": csrfToken,
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (response.ok) {
      const data = response.status === 204 ? (null as T) : ((await response.json()) as T);
      return { ok: true, status: response.status, data };
    }
    const error = (await response.json().catch(() => null)) as ApiError | null;
    return { ok: false, status: response.status, message: error?.error.message ?? `The API returned ${response.status}.` };
  } catch {
    return { ok: false, status: 0, message: "The API could not be reached." };
  }
}
