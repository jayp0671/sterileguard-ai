/**
 * Microsoft (Entra ID, Supabase provider "azure") and Google sign-in (SG-32 Part C).
 *
 * Which buttons appear is set by NEXT_PUBLIC_OAUTH_PROVIDERS ("azure,google"): a provider
 * shows only after Jay has registered the app and turned it on in Supabase
 * (ops/runbooks/oauth.md), so a half-configured provider never shows a broken button.
 */

export const OAUTH_PROVIDERS = ["azure", "google"] as const;
export type OAuthProvider = (typeof OAUTH_PROVIDERS)[number];

export function enabledProviders(raw: string | undefined): OAuthProvider[] {
  const wanted = new Set(
    (raw ?? "")
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean),
  );
  return OAUTH_PROVIDERS.filter((p) => wanted.has(p));
}

/** Microsoft needs the email scope to return an address Supabase can match to the invite. */
export function providerScopes(provider: OAuthProvider): string | undefined {
  return provider === "azure" ? "email openid profile" : undefined;
}

/** The callback URL, carrying where to go after the TOTP step. */
export function callbackUrl(siteOrigin: string, next: string): string {
  const url = new URL("/auth/callback", siteOrigin);
  url.searchParams.set("next", next);
  return url.toString();
}

export type OAuthReason = "uninvited" | "oauth";

/**
 * Turn a provider or Supabase error into the sign-in page's reason. An account Supabase does
 * not know (sign-ups are off) is reported as not invited; anything else is a generic failure.
 */
export function oauthOutcome(e: { error: string | null; description: string | null }): OAuthReason {
  const text = `${e.error ?? ""} ${e.description ?? ""}`.toLowerCase();
  if (text.includes("signup") || text.includes("sign up") || text.includes("signups not allowed")) {
    return "uninvited";
  }
  return "oauth";
}
