"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { API_ORIGIN, SESSION_COOKIE } from "@/lib/api";
import { demoPassword, loadPersonas } from "@/lib/demo-accounts";

export type DemoSignInResult = { error: string } | undefined;

/**
 * One-click sign-in as a seeded person (demo mode only).
 *
 * The demo password is read and used on the server only. This calls the real login endpoint
 * (same checks, same audit row) and hands the browser the session cookie FastAPI issued.
 * Server Actions are POST-only and Next.js rejects cross-origin calls to them.
 */
export async function signInAsPersona(email: string): Promise<DemoSignInResult> {
  const password = demoPassword();
  const tenants = await loadPersonas();
  if (!password || !tenants) {
    return { error: "One-click sign-in is not configured. Use the email form below." };
  }
  const known = tenants.some((t) => t.personas.some((p) => p.email === email));
  if (!known) return { error: "That is not one of the demo accounts." };

  let response: Response;
  try {
    response = await fetch(`${API_ORIGIN}/api/auth/login`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ email, password }),
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
  } catch {
    return { error: "Cannot reach the API. Check that it is running." };
  }
  if (response.status === 429) {
    return { error: "Too many failed sign-in attempts for this account. Try again later." };
  }
  if (response.status !== 204) {
    return { error: "Sign-in failed. Was the database seeded with DEMO_USER_PASSWORD?" };
  }

  const header = response.headers
    .getSetCookie()
    .find((c) => c.startsWith(`${SESSION_COOKIE}=`));
  if (!header) return { error: "The API did not return a session." };

  const [pair, ...attributes] = header.split(";").map((part) => part.trim());
  const value = pair.slice(SESSION_COOKIE.length + 1);
  const attr = (name: string) =>
    attributes.find((a) => a.toLowerCase().startsWith(name.toLowerCase()));
  const maxAge = Number(attr("max-age=")?.split("=")[1] ?? 28_800);

  (await cookies()).set(SESSION_COOKIE, value, {
    httpOnly: true,
    sameSite: "lax",
    secure: Boolean(attr("secure")),
    path: "/",
    maxAge,
  });
  redirect("/");
}
