/** Stands in for Supabase Auth in the tests, which never reach the project. */
import type { Handler } from "./api";

export const PASSWORD = "a-test-password";

export const DANA: Handler = {
  handler_id: "HND-01",
  name: "Dana Whitfield",
  role: "Senior Claims Handler",
  can_approve_over_limit: true,
};

export const MARCUS: Handler = {
  handler_id: "HND-02",
  name: "Marcus Oyelaran",
  role: "Claims Handler",
  can_approve_over_limit: false,
};

export function emailOf(handler: Handler): string {
  return `${handler.name.toLowerCase().replace(" ", ".")}@undercover.example`;
}

function session(email: string) {
  return {
    access_token: `token-of-${email}`,
    token_type: "bearer",
    expires_in: 3600,
    expires_at: Math.floor(Date.now() / 1000) + 3600,
    refresh_token: "a-refresh-token",
    user: { id: "a-user", email, aud: "authenticated" },
  };
}

/** The answer to a call to Supabase Auth, or null for any other call. */
export function authAnswer(url: string, init?: RequestInit): Response | null {
  if (!url.startsWith(import.meta.env.VITE_SUPABASE_URL)) return null;
  if (url.includes("/auth/v1/logout")) return new Response(null);
  const sent = JSON.parse(init?.body as string) as {
    email: string;
    password: string;
  };
  if (sent.password === PASSWORD) return Response.json(session(sent.email));
  const refusal = { error_code: "invalid_credentials", msg: "Invalid" };
  return Response.json(refusal, { status: 400 });
}
