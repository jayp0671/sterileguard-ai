# OWASP ASVS 4.0.3 Level 2 checklist

SG-28 Part A. The review checklist for SterileGuard AI (plan §14.3). It groups the Level 2
requirements by chapter, with a status per row: **met**, **partial**, or **N/A**, and evidence
(code, tests, ADRs). Academic prototype: this is a self-assessment, not an audit.
Last reviewed 2026-12-03.

| Chapter / requirement | Status | Evidence |
| --- | --- | --- |
| **V1 Architecture** | | |
| 1.1 Secure SDLC, threat model per change | met | `docs/security/threat-model.md`, ADRs in `docs/adr/`, PR template |
| 1.2 Authentication architecture: one verified token path | met | `apps/api/src/sg_api/core/auth.py` (JWKS), `apps/web/src/proxy.ts` |
| 1.4 Access control enforced server side, defence in depth | met | API roles (`core/roles.py`) plus RLS on every table, pgTAP matrix |
| 1.5 Input and output architecture | met | Pydantic, zod, problem+json (`core/errors.py`) |
| 1.6 Cryptographic architecture: keys outside code | met | Secrets in GitHub, Vercel, Render stores only; gitleaks |
| 1.8 Data classification: no PHI, aggregates only | met | Plan §14.1, PHI guard (`packages/data/src/sg_data/phi.py`) |
| 1.14 Configuration: segregated environments | partial | Staging only; production not created (SG-34) |
| **V2 Authentication** | | |
| 2.1 Password security (length, breached check) | met | Supabase Auth settings, `ops/runbooks/auth-settings.md` |
| 2.2 Anti-automation and MFA | met | Turnstile, Supabase rate limits, mandatory TOTP (SG-04) |
| 2.5 Credential recovery does not bypass MFA | met | Reset then TOTP; admin factor reset is audited (SG-25) |
| 2.8 One-time verifier (TOTP) | met | Supabase MFA; fresh TOTP for sensitive actions (ADR-0002) |
| **V3 Session management** | | |
| 3.2 Session binding, new token at sign-in | met | Supabase session cookies refreshed in the proxy |
| 3.3 Logout and timeout | met | 15-minute idle, 12-hour absolute (journey 7) |
| 3.4 Cookie attributes (Secure, HttpOnly, SameSite) | met | `@supabase/ssr` defaults; HSTS |
| 3.5 Token-based sessions verified server side | met | `getUser()` in the proxy, JWKS in the API |
| **V4 Access control** | | |
| 4.1 Least privilege, deny by default | met | RLS default deny; role checks per route |
| 4.2 Operation-level checks (IDOR) | met | Department id checked on every query; RLS matrix |
| 4.3 Admin interfaces need MFA and re-auth | met | Admin routes need fresh TOTP; last-admin guard (SG-25) |
| **V5 Validation, sanitization, encoding** | | |
| 5.1 Input validation by allow list | met | Pydantic models, enums, zod forms |
| 5.2 Sanitization of free text | met | PHI guard on notes; React encoding |
| 5.3 Output encoding, injection prevention | met | PostgREST parameters (no SQL strings), React |
| 5.5 Deserialization | met | JSON only; files parsed in a child process (SG-28) |
| **V6 Cryptography** | | |
| 6.2 Approved algorithms only | met | Provider TLS and storage encryption; no custom crypto |
| 6.4 Secret management | met | Host secret stores; `.env` gitignored |
| **V7 Errors and logging** | | |
| 7.1 No sensitive data in logs | met | structlog scrubber (`core/logging.py`), counts only |
| 7.2 Security events logged | met | Audit log, admin_actions, sign-in events |
| 7.4 Generic error messages | met | 500 handler returns a generic problem+json |
| **V8 Data protection** | | |
| 8.1 No sensitive data cached | met | `Cache-Control: no-store` on authenticated API responses |
| 8.2 Client-side data minimal | met | Drafts in localStorage hold plan numbers only, no identifiers |
| 8.3 Sensitive private data: minimum necessary | met | No patient data, no employee names (hard rule 1) |
| **V9 Communications** | | |
| 9.1 TLS everywhere, HSTS | met | Vercel and Render TLS; HSTS on web and API |
| **V10 Malicious code** | | |
| 10.3 Dependency integrity | met | Lockfiles, Dependabot, audits, CodeQL, Semgrep, Trivy |
| **V11 Business logic** | | |
| 11.1 Sequential steps, limits, anti-automation | met | Plan finalize flow, idempotency keys, rate limits |
| **V12 Files and resources** | | |
| 12.1 File size and decompression limits | met | 10 MB cap; zip-bomb guard 50 MB / ratio 100 (SG-28) |
| 12.2 File type by content, not name | met | Magic bytes plus extension (`services/imports.py`) |
| 12.4 Files stored outside web root, private | met | Private Supabase bucket; deleted after use |
| **V13 API** | | |
| 13.1 Generic web service security | met | JWT on every route; CORS allow list without credentials |
| 13.2 RESTful: method and content-type checks | met | 405 with Allow header; JSON bodies validated (SG-22 fuzzing) |
| **V14 Configuration** | | |
| 14.2 Dependency checks | met | `.github/workflows/security.yml`, `.github/dependabot.yml` |
| 14.4 HTTP security headers | partial | All headers enforced; the full nonce CSP is report-only (ADR-0013) |
| 14.5 HTTP request header validation (Host, origin) | met | Vercel and Render routing; CORS allow list |
| **Not applicable** | | |
| V2.9 Cryptographic software and devices | N/A | No hardware tokens |
| V6.3 Random values for custom crypto | N/A | No custom crypto; nonces from `crypto.getRandomValues` |
