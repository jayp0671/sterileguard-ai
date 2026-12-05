import { describe, expect, it } from "vitest";
import {
  buildCsp,
  ENFORCED_CSP,
  makeNonce,
  responseCspHeaders,
  STATIC_SECURITY_HEADERS,
} from "./security-headers";

const base = {
  nonce: "abc123",
  supabaseUrl: "https://proj.supabase.co",
  apiUrl: "https://api.example.org/",
};

function directive(csp: string, name: string): string {
  return (
    csp
      .split(";")
      .map((d) => d.trim())
      .find((d) => d.startsWith(`${name} `)) ?? ""
  );
}

describe("buildCsp", () => {
  it("lets the same-origin service worker and manifest load (SG-32 Part B)", () => {
    const csp = buildCsp(base);
    expect(directive(csp, "worker-src")).toBe("worker-src 'self'");
    expect(directive(csp, "manifest-src")).toBe("manifest-src 'self'");
  });

  it("carries the ticket's directives", () => {
    const csp = buildCsp(base);
    expect(directive(csp, "default-src")).toBe("default-src 'self'");
    expect(directive(csp, "script-src")).toBe(
      "script-src 'self' 'nonce-abc123' 'strict-dynamic' https://challenges.cloudflare.com",
    );
    expect(directive(csp, "connect-src")).toBe(
      "connect-src 'self' https://proj.supabase.co wss://proj.supabase.co https://api.example.org",
    );
    expect(directive(csp, "frame-src")).toBe("frame-src https://challenges.cloudflare.com");
    expect(directive(csp, "img-src")).toBe("img-src 'self' data: blob:");
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("base-uri 'self'");
    expect(csp).toContain("form-action 'self'");
    expect(csp).toContain("font-src 'self'");
  });

  it("adds the analytics host only when allowed", () => {
    expect(buildCsp(base)).not.toContain("posthog");
    const csp = buildCsp({ ...base, analyticsHost: "https://us.i.posthog.com" });
    expect(directive(csp, "script-src")).toContain("https://us.i.posthog.com");
    expect(directive(csp, "connect-src")).toContain("https://us.i.posthog.com");
  });

  it("allows eval and websockets only in dev", () => {
    expect(buildCsp(base)).not.toContain("unsafe-eval");
    const csp = buildCsp({ ...base, dev: true });
    expect(directive(csp, "script-src")).toContain("'unsafe-eval'");
    expect(directive(csp, "connect-src")).toContain("ws:");
  });
});

describe("static headers", () => {
  it("include the ticket's headers", () => {
    const byKey = Object.fromEntries(STATIC_SECURITY_HEADERS.map((h) => [h.key, h.value]));
    expect(byKey["Strict-Transport-Security"]).toBe("max-age=63072000; includeSubDomains");
    expect(byKey["Referrer-Policy"]).toBe("strict-origin-when-cross-origin");
    expect(byKey["Permissions-Policy"]).toBe("camera=(), microphone=(), geolocation=()");
    expect(byKey["X-Content-Type-Options"]).toBe("nosniff");
    // B6: no CSP from next.config on pages: on Vercel it reached the request and hid the nonce.
    expect(byKey["Content-Security-Policy"]).toBeUndefined();
  });

  it("the proxy enforces the safe CSP and reports the full one, or enforces the full one", () => {
    expect(responseCspHeaders("report", "FULL")).toEqual([
      ["Content-Security-Policy", ENFORCED_CSP],
      ["Content-Security-Policy-Report-Only", "FULL"],
    ]);
    expect(responseCspHeaders("enforce", "FULL")).toEqual([["Content-Security-Policy", "FULL"]]);
  });

  it("the enforced CSP never restricts scripts, styles or connections", () => {
    expect(ENFORCED_CSP).not.toMatch(/script-src|style-src|connect-src|default-src/);
  });
});

describe("helpers", () => {
  it("makes a fresh base64 nonce", () => {
    const a = makeNonce();
    expect(a).toMatch(/^[A-Za-z0-9+/]{22}==$/);
    expect(makeNonce()).not.toBe(a);
  });
});
