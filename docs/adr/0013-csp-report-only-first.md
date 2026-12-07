# 0013. Security headers now, the full nonce CSP report-only until the app renders per request

- Status: accepted (Jay, 2026-12-06, docs/adr/REVIEW.md); full policy enforced since 2026-12-05 (update below)
- Date: 2026-12-03
- Deciders: Jay (reviewer needed)
- Ticket: SG-28

## Context and problem statement

SG-28 Part A asks for a per-request nonce CSP (`script-src 'self' 'nonce-<n>' 'strict-dynamic' ...`)
set in the Next.js proxy. Next.js puts the nonce on its own scripts only on pages rendered per
request. Most of our public pages (sign-in, Trust Center) and the app shell are prerendered, and
next-themes adds an inline script without a nonce. Checked locally on a production build
(`next start`) with the policy in report-only mode: sign-in logs about 20 violations (every
`/_next/static` chunk, four inline bootstrap scripts, and two `eval` calls from a dependency).
Enforcing the policy as written would blank every page. The final presentation is Dec 4, and the
signed-in pages can't be tested end to end until the shared demo users exist.

## Considered options

1. Enforce the full nonce CSP now and make every page dynamic (`headers()` in the root layout,
   a nonce on next-themes and Turnstile). This is a large change that can't be tested signed-in
   before the demo.
2. Enforce a CSP with `'unsafe-inline'` scripts. This weakens the policy the ticket asks for and
   still needs `eval` checked.
3. Enforce the headers and the CSP directives that cannot block the app's own scripts or calls
   (`frame-ancestors 'none'`, `base-uri 'self'`, `form-action 'self'`, `object-src 'none'`). Send
   the full nonce policy as `Content-Security-Policy-Report-Only` from the proxy, and switch it to
   enforced with `CSP_MODE=enforce` once the pages render per request.

## Decision outcome

Chosen option 3. The demo can't break, clickjacking and base-tag injection are blocked today, and
the full policy is already exercised in every browser, so the switch is a small, tested follow-up.

### Consequences

- Good: HSTS, nosniff, Referrer-Policy, Permissions-Policy, X-Frame-Options and a partial CSP are
  enforced on every route, static files included. The API sends nosniff, HSTS, Referrer-Policy,
  a JSON-only CSP, and `Cache-Control: no-store` on authenticated responses.
- Bad: script injection (XSS) is not yet blocked by CSP. The securityheaders.com grade may stay
  below A until the full policy is enforced (A+ needs an enforced script policy).
- Follow-up (SG-28, after Dec 4): make the root layout read the nonce (`headers().get("x-nonce")`),
  pass it to next-themes and Turnstile, find the `eval` source, check the policy signed-in on a
  Vercel preview with the demo users, then set `CSP_MODE=enforce` in Vercel.

## Update 2026-12-05: full policy enforced

- B6 cause, found with a temporary `/status/csp` diagnostic on staging: on Vercel a CSP header set
  in `next.config` headers, or on the proxy's response, also replaced the request header of the
  same name. Next reads the nonce from the request's `content-security-policy`, got the safe
  policy without `script-src`, and nonced 1 of 20 scripts (local `next start`: 20 of 20).
- Fix (#103, #104): `next.config` sets no CSP on pages (only on files the proxy never sees), and
  the proxy sends a single policy, so request and response carry the same one.
- Evidence before enforcing: staging, Chrome, 30 public loads (`/sign-in` with Turnstile,
  `/trust`, `/status`) and every signed-in page as supervisor: 817 of 817 scripts nonced, 0
  report-only violations. B7 (Turnstile versioned loader) did not reproduce; Cloudflare documents
  that Turnstile propagates the nonce and works with `'strict-dynamic'`.
- Enforced by default in code; `CSP_MODE=report` in the Vercel project is the rollback. This
  happens before the demo freeze (ADR-0020; Dec 12-17 then, Dec 9-11 since Dec 6), at Jay's request to finish everything now.

## Links

- Plan section: §14.3
- `apps/web/src/lib/security-headers.ts`, `apps/web/src/proxy.ts`,
  `apps/api/src/sg_api/core/security_headers.py`
