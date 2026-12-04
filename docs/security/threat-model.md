# Threat model (STRIDE)

SG-28 Part A, plan §4.1 and §14. Academic prototype with HIPAA-style safeguards; no patient data
and no employee identifiers are stored. Status: **done** (mitigation in place and tested),
**partial** (in place but incomplete), **open** (planned). Last reviewed 2026-12-03.

Components follow the plan §4.1 diagram: browser, Next.js web on Vercel, FastAPI on Render
(the plan's Hugging Face Space, ADR-0007), Supabase (Auth, Postgres, Storage), NVIDIA NIM,
GitHub Actions, and the developer tooling.

## 1. Browser and Next.js web (Vercel)

| STRIDE | Threat | Mitigation | Status |
| --- | --- | --- | --- |
| S | Phishing or credential stuffing on sign-in | Invite-only accounts, mandatory TOTP for every role, Turnstile on public forms, Supabase Auth rate limits (SG-04) | done |
| S | Session theft from a shared floor tablet | 15-minute idle sign-out, 12-hour absolute limit, fresh TOTP for sensitive actions (ADR-0002, journey 7) | done |
| T | Script injection (XSS) through rendered text | React output encoding, no `dangerouslySetInnerHTML` on user text, Markdown legal pages are repo content; nonce CSP sent report-only (ADR-0013) | partial |
| T | Clickjacking | `X-Frame-Options: DENY` and `frame-ancestors 'none'` enforced | done |
| R | A user denies changing a plan | Append-only audit log with before/after rows and request id (SG-08, SG-25) | done |
| I | Analytics leaking usage before consent | PostHog loads only after opt-in; GPC counts as opt-out; PostHog host allowed in CSP only after consent; journey 7 checks zero requests | done |
| I | Referrer leaks of internal paths | `Referrer-Policy: strict-origin-when-cross-origin` | done |
| D | Bot floods on public forms | Turnstile, Supabase Auth rate limits | done |
| E | Reaching admin pages without the role | Route guard in the proxy plus API role checks plus RLS (defence in depth) | done |

## 2. FastAPI (Render)

| STRIDE | Threat | Mitigation | Status |
| --- | --- | --- | --- |
| S | Forged access tokens | JWT verified against Supabase JWKS (signature, audience, expiry) on every request (SG-11) | done |
| T | Tampered request bodies | Pydantic validation, problem+json errors, idempotency keys on writes (SG-11) | done |
| T | Malicious uploads (zip bombs, parser exploits) | Extension + magic bytes + 10 MB cap, xlsx zip-bomb guard (50 MB expanded, ratio 100), parsing in a child process killed after 30 s (SG-28) | done |
| R | Agent calls with no trace | `agent_calls` records model, latency and hashes only (SG-23) | done |
| I | PHI in uploads or notes | Presidio PHI guard with custom recognizers blocks flagged cells and notes (SG-21) | done |
| I | Secrets or free text in logs | structlog scrubber redacts note, email, token, password, secret, authorization, cookie and api key fields (SG-28) | done |
| I | Stack traces or SQL in responses | Global handler returns a generic 500 problem+json; details only in logs | done |
| I | Cached authenticated responses | `Cache-Control: no-store` on every request with an Authorization header | done |
| D | Request floods | Per-user rate limits (120/min, 30/min forecasts and scenarios, 10/min agents) with 429 + Retry-After | done |
| D | Free-tier sleep or crash during the demo | Keep-alive workflow every 6 hours; wake before demos | partial |
| E | Role escalation through the API | Queries run with the caller's token so RLS applies; the service role is used only by scheduled jobs and audited admin actions | done |

## 3. Supabase (Auth, Postgres, Storage)

| STRIDE | Threat | Mitigation | Status |
| --- | --- | --- | --- |
| S | Account takeover through password reset | Reset requires the email link and then TOTP; invites expire (SG-04) | done |
| T | Cross-tenant writes | RLS on every table, pgTAP RLS matrix (766 cases on staging) | done |
| R | Audit rows edited or deleted | Audit log is append-only (no update/delete policies) | done |
| I | Cross-tenant reads | RLS matrix plus the tenant-isolation journey (SG-26) | done (journey runs once demo users exist) |
| I | Model artifacts or uploads exposed | Private buckets, signed access only, uploads deleted after commit or failure | done |
| D | Free-tier pause | Keep-alive query every 6 hours | done |
| E | Security-definer functions abused | Only `commit_import` (ADR-0010) is security definer; it checks the steward role and department | done |

## 4. NVIDIA NIM (LLM)

| STRIDE | Threat | Mitigation | Status |
| --- | --- | --- | --- |
| T | Prompt injection through imported headers or notes | Mapping agent sees only unflagged headers and numeric/date samples; suggestions are never applied automatically (SG-23) | done |
| T | Hallucinated numbers in briefings | Guardrail: every number must come from the input, 600-character cap, no URLs or identifiers, template fallback (ADR-0011) | done |
| I | Data sent to a third party | Only aggregates and counts; PHI guard runs first | done |
| D | Rate limits or outages | Token bucket 30/min, retries with backoff, circuit breaker, template fallback | done |

## 5. GitHub Actions and developer tooling

| STRIDE | Threat | Mitigation | Status |
| --- | --- | --- | --- |
| S | Leaked secrets in commits | gitleaks pre-commit hook and full-history scan in CI (security.yml) | done |
| T | Vulnerable or malicious dependencies | Dependabot (grouped weekly), pnpm audit, pip-audit, Trivy on the API image, CodeQL, Semgrep | done |
| I | Secrets or data rows in workflow logs | Secrets only in the GitHub secret store; `::add-mask::` for dynamic values (SG-30) | partial |
| E | Workflow token abuse | `permissions: contents: read` by default; write scopes only per job | done |

## Residual risks

- Full nonce CSP not enforced yet (ADR-0013). Enforce after the Dec 4 presentation.
- Free-tier providers sign no Business Associate Agreements: the app must never hold PHI (plan §14.1).
- Role journeys and the tenant-isolation journey have not run in CI yet (no shared demo users).
