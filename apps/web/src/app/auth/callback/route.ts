import { type NextRequest, NextResponse } from "next/server";
import { oauthOutcome } from "@/lib/auth/oauth";
import { SESSION_STARTED_COOKIE, safeNext } from "@/lib/auth/route-guard";
import { createClient } from "@/lib/supabase/server";

/**
 * Microsoft and Google sign-in land here (SG-32 Part C, ops/runbooks/oauth.md).
 *
 * Still invite-only and still TOTP:
 * - Supabase sign-ups stay off, so an unknown account comes back with an error. If sign-ups were
 *   ever turned on, is_invited() catches it: no membership and no open invite means the session
 *   is ended and the person sees "Your account hasn't been invited."
 * - The session is aal1, so the next stop is the TOTP challenge (or enrolment). Invites are
 *   accepted there, once aal2 is reached (onAal2Reached -> accept_pending_invites()).
 */
export async function GET(request: NextRequest) {
  const url = new URL(request.url);
  const next = safeNext(url.searchParams.get("next"));
  const go = (path: string) => NextResponse.redirect(new URL(path, request.url));

  // The code is never trusted here: Supabase checks it (and the PKCE verifier) in the
  // exchange, and an empty or forged one fails there. A provider error, when present, names
  // the reason (for example sign-ups being off for an uninvited account).
  const supabase = await createClient();
  const { error } = await supabase.auth.exchangeCodeForSession(url.searchParams.get("code") ?? "");
  if (error) {
    const providerError = url.searchParams.get("error");
    const reason = oauthOutcome(
      providerError
        ? { error: providerError, description: url.searchParams.get("error_description") }
        : { error: error.code ?? "exchange", description: error.message },
    );
    return go(`/sign-in?reason=${reason}`);
  }

  const { data: invited } = await supabase.rpc("is_invited");
  if (invited !== true) {
    await supabase.auth.signOut({ scope: "local" });
    return go("/sign-in?reason=uninvited");
  }

  const { data: aal } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
  const target = aal?.nextLevel === "aal2" ? "/mfa/challenge" : "/mfa/enroll";
  const response = go(`${target}?next=${encodeURIComponent(next)}`);
  response.cookies.set(SESSION_STARTED_COOKIE, String(Date.now()), {
    path: "/",
    sameSite: "lax",
    secure: request.nextUrl.protocol === "https:",
  });
  return response;
}
