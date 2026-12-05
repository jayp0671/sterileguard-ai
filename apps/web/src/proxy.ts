import { createServerClient } from "@supabase/ssr";
import { type NextRequest, NextResponse } from "next/server";
import { decide, SESSION_STARTED_COOKIE } from "@/lib/auth/route-guard";
import { CONSENT_VERSION, parseConsent } from "@/lib/consent";
import { env } from "@/lib/env";
import { buildCsp, type CspMode, makeNonce, responseCspHeaders } from "@/lib/security-headers";

const POSTHOG_KEY = process.env.NEXT_PUBLIC_POSTHOG_KEY ?? "";
const POSTHOG_HOST = process.env.NEXT_PUBLIC_POSTHOG_HOST ?? "https://us.i.posthog.com";
// ADR-0013: report-only until the full policy is checked signed-in on staging.
// Enforced since Dec 5 (ADR-0013 update). CSP_MODE=report on Vercel is the rollback switch.
const CSP_MODE: CspMode = process.env.CSP_MODE === "report" ? "report" : "enforce";

function cspFor(request: NextRequest, nonce: string): string {
  const consent = parseConsent(request.headers.get("cookie") ?? "");
  const analyticsOn = Boolean(
    POSTHOG_KEY && consent?.analytics && consent.version === CONSENT_VERSION,
  );
  return buildCsp({
    nonce,
    supabaseUrl: env.supabaseUrl,
    apiUrl: env.apiUrl,
    analyticsHost: analyticsOn ? POSTHOG_HOST : null,
    dev: process.env.NODE_ENV === "development",
  });
}

/**
 * Next.js 16 proxy (formerly middleware): refresh Supabase session cookies on every request,
 * then apply the route guard (no session -> sign-in; aal1 -> MFA; 12-hour absolute limit).
 */
export async function proxy(request: NextRequest): Promise<NextResponse> {
  // SG-28: per-request nonce. Next.js reads it from the request CSP header and puts it on its
  // own scripts; the response carries the policy (report-only or enforced, ADR-0013).
  const nonce = makeNonce();
  const csp = cspFor(request, nonce);
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("content-security-policy", csp);
  // Next reads the nonce from either header (request headers only; nothing is enforced here).
  requestHeaders.set("content-security-policy-report-only", csp);
  const withCsp = (res: NextResponse): NextResponse => {
    for (const [name, value] of responseCspHeaders(CSP_MODE, csp)) res.headers.set(name, value);
    return res;
  };
  let response = NextResponse.next({ request: { headers: requestHeaders } });
  const supabase = createServerClient(env.supabaseUrl, env.supabaseKey, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll(cookiesToSet) {
        for (const { name, value } of cookiesToSet) request.cookies.set(name, value);
        response = NextResponse.next({ request: { headers: requestHeaders } });
        for (const { name, value, options } of cookiesToSet) {
          response.cookies.set(name, value, options);
        }
      },
    },
  });

  // getUser() revalidates the token with Supabase Auth; never trust getSession() on the server.
  const {
    data: { user },
  } = await supabase.auth.getUser();
  let aal: "aal1" | "aal2" | null = null;
  let nextLevel: "aal1" | "aal2" | null = null;
  if (user) {
    const { data } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
    aal = (data?.currentLevel as "aal1" | "aal2" | null) ?? "aal1";
    nextLevel = (data?.nextLevel as "aal1" | "aal2" | null) ?? "aal1";
  }

  const started = Number(request.cookies.get(SESSION_STARTED_COOKIE)?.value ?? "");
  const decision = decide(request.nextUrl.pathname, request.nextUrl.search, {
    hasSession: Boolean(user),
    aal,
    nextLevel,
    sessionStartedAt: Number.isFinite(started) && started > 0 ? started : null,
  });

  if (decision.type === "allow") return withCsp(response);

  if (decision.signOut) await supabase.auth.signOut({ scope: "local" });
  const redirect = NextResponse.redirect(new URL(decision.to, request.url));
  for (const cookie of response.cookies.getAll()) redirect.cookies.set(cookie);
  if (decision.signOut) redirect.cookies.delete(SESSION_STARTED_COOKIE);
  return withCsp(redirect);
}

export const config = {
  matcher: [
    "/((?!_next/static|_next/image|favicon.ico|sw.js|manifest.webmanifest|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)",
  ],
};
