import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";

import type { Me } from "./types";

// Must match the cookie name set by FastAPI (app/auth/sessions.py).
const SESSION_COOKIE = "brain_session";
const API_ORIGIN = (process.env.API_ORIGIN ?? "http://localhost:8000").replace(/\/+$/, "");
const TIMEOUT_MS = 5_000;

/**
 * The signed-in user, or null. Calls FastAPI directly (server to server), forwarding only the
 * session cookie. Not cached across requests: access changes must show on the next request.
 * `cache` only de-duplicates calls within one render (layout + page).
 */
export const getMe = cache(async (): Promise<Me | null> => {
  const session = (await cookies()).get(SESSION_COOKIE);
  if (!session) return null;

  const response = await fetch(`${API_ORIGIN}/api/me`, {
    headers: { cookie: `${SESSION_COOKIE}=${session.value}`, accept: "application/json" },
    cache: "no-store",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (response.status === 401) return null;
  if (!response.ok) {
    throw new Error(`The API returned ${response.status} for /api/me.`);
  }
  return (await response.json()) as Me;
});

/** The signed-in user; redirects to /login when there is no valid session. */
export async function requireMe(): Promise<Me> {
  const me = await getMe();
  if (!me) redirect("/login");
  return me;
}
