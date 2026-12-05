/**
 * Security headers (SG-28 Part A, plan §14.3).
 *
 * Two layers, so a CSP mistake cannot break the live demo (ADR-0013):
 * - STATIC_SECURITY_HEADERS (next.config.ts) are enforced on every route. The proxy adds an
 *   enforced CSP that only holds directives that cannot block the app's own scripts or calls
 *   (responseCspHeaders). It is not in next.config: on Vercel a config CSP also reached the
 *   request, and Next took it (no script-src, so no nonce) over the proxy's policy (B6).
 * - buildCsp() is the full nonce policy from the ticket. The proxy sends it as
 *   Content-Security-Policy-Report-Only until it has been checked signed-in on staging, then
 *   flips it to enforced by setting CSP_MODE to "enforce".
 */

export const TURNSTILE_ORIGIN = "https://challenges.cloudflare.com";

/** Enforced today: cannot block scripts, styles or API calls. */
export const ENFORCED_CSP = [
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
].join("; ");

export const STATIC_SECURITY_HEADERS: { key: string; value: string }[] = [
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
];

/** Paths the proxy never sees (static files, worker, manifest) keep the enforced CSP here. */
export const PROXY_EXCLUDED_SOURCES = [
  "/_next/static/:path*",
  "/_next/image",
  "/favicon.ico",
  "/sw.js",
  "/manifest.webmanifest",
];

/**
 * CSP response headers the proxy sets on every page and redirect.
 *
 * B6: on Vercel a header the proxy sets on the response also replaces the request header of the
 * same name, and Next reads the nonce from the request's content-security-policy. Report mode
 * therefore sends only the Report-Only policy (X-Frame-Options still blocks framing), so Next
 * sees the full policy and nonces its scripts; enforce mode sends the full policy, which matches.
 */
export function responseCspHeaders(mode: CspMode, policy: string): [string, string][] {
  return [
    [
      mode === "enforce" ? "Content-Security-Policy" : "Content-Security-Policy-Report-Only",
      policy,
    ],
  ];
}

export type CspInput = {
  nonce: string;
  supabaseUrl: string;
  apiUrl: string;
  /** PostHog host, only when a key is configured and the visitor opted in to analytics. */
  analyticsHost?: string | null;
  /** next dev needs eval for React refresh and a websocket for HMR. */
  dev?: boolean;
};

function origin(url: string): string {
  try {
    return new URL(url).origin;
  } catch {
    return url;
  }
}

function wsOrigin(url: string): string {
  return origin(url).replace(/^http/, "ws");
}

/** The full policy from SG-28 Part A. */
export function buildCsp(input: CspInput): string {
  const supabase = origin(input.supabaseUrl);
  const analytics = input.analyticsHost ? origin(input.analyticsHost) : null;
  const script = [
    "'self'",
    `'nonce-${input.nonce}'`,
    "'strict-dynamic'",
    TURNSTILE_ORIGIN,
    ...(analytics ? [analytics] : []),
    ...(input.dev ? ["'unsafe-eval'"] : []),
  ];
  const connect = [
    "'self'",
    supabase,
    wsOrigin(supabase),
    origin(input.apiUrl),
    ...(analytics ? [analytics] : []),
    ...(input.dev ? ["ws:"] : []),
  ];
  return [
    "default-src 'self'",
    `script-src ${script.join(" ")}`,
    `connect-src ${connect.join(" ")}`,
    `frame-src ${TURNSTILE_ORIGIN}`,
    // SG-32 Part B: the service worker is a same-origin script ("strict-dynamic" would block it).
    "worker-src 'self'",
    "manifest-src 'self'",
    "img-src 'self' data: blob:",
    // Tailwind ships a stylesheet, but Radix and next-themes set inline style attributes.
    "style-src 'self' 'unsafe-inline'",
    "font-src 'self'",
    "object-src 'none'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
  ].join("; ");
}

/** "report" sends the full policy as Report-Only; "enforce" replaces the enforced CSP. */
export type CspMode = "report" | "enforce";

export function makeNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s);
}
