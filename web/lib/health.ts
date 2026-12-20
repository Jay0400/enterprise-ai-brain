import "server-only";

import { API_ORIGIN } from "./api";
import type { Health } from "./types";

/** The API's /health body (both 200 and 503 carry it), or null when the API is unreachable. */
export async function getHealth(): Promise<Health | null> {
  try {
    const response = await fetch(`${API_ORIGIN}/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3_000),
    });
    if (response.status !== 200 && response.status !== 503) return null;
    return (await response.json()) as Health;
  } catch {
    return null;
  }
}
