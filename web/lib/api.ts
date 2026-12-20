import "server-only";

import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { cache } from "react";

import type { Me } from "./types";

// Must match the cookie name set by FastAPI (app/auth/sessions.py).
export const SESSION_COOKIE = "brain_session";
export const API_ORIGIN = (process.env.API_ORIGIN ?? "http://localhost:8000").replace(/\/+$/, "");
const TIMEOUT_MS = 5_000;

async function sessionHeader(): Promise<string | null> {
  const session = (await cookies()).get(SESSION_COOKIE);
  return session ? `${SESSION_COOKIE}=${session.value}` : null;
}

/**
 * GET a FastAPI endpoint as the signed-in user (server to server, forwarding only the session
 * cookie). 401 → /login; 403 or 404 → not-found page. Never cached across requests.
 */
export async function apiGet<T>(path: string): Promise<T> {
  const cookie = await sessionHeader();
  if (!cookie) redirect("/login");
  const response = await fetch(`${API_ORIGIN}${path}`, {
    headers: { cookie, accept: "application/json" },
    cache: "no-store",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (response.status === 401) redirect("/login");
  if (response.status === 403 || response.status === 404) notFound();
  if (!response.ok) throw new Error(`The API returned ${response.status} for ${path}.`);
  return (await response.json()) as T;
}

/** The signed-in user, or null. De-duplicated within one render (layout + page). */
export const getMe = cache(async (): Promise<Me | null> => {
  const cookie = await sessionHeader();
  if (!cookie) return null;
  const response = await fetch(`${API_ORIGIN}/api/me`, {
    headers: { cookie, accept: "application/json" },
    cache: "no-store",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (response.status === 401) return null;
  if (!response.ok) throw new Error(`The API returned ${response.status} for /api/me.`);
  return (await response.json()) as Me;
});

/** The signed-in user; redirects to /login when there is no valid session. */
export async function requireMe(): Promise<Me> {
  const me = await getMe();
  if (!me) redirect("/login");
  return me;
}
