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

  const code = url.searchParams.get("code");
  if (!code) {
    const reason = oauthOutcome({
      error: url.searchParams.get("error"),
      description: url.searchParams.get("error_description"),
    });
    return go(`/sign-in?reason=${reason}`);
  }

  const supabase = await createClient();
  const { error } = await supabase.auth.exchangeCodeForSession(code);
  if (error)
    return go(
      `/sign-in?reason=${oauthOutcome({ error: error.code ?? "exchange", description: error.message })}`,
    );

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
