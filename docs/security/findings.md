# Security findings log

SG-28 Part B triage: every high or critical finding from any scanner is fixed or justified here.
Medium and lower findings are listed when they are accepted rather than fixed.

| ID | Date | Scanner | Severity | Finding | Decision | Status |
| --- | --- | --- | --- | --- | --- | --- |
| F-001 | 2026-12-03 | Next.js advisories (build stop) | medium x7 | Next.js 16.4.2: GHSA-pc58-hwjq-p385, GHSA-rhh4-g77r-r9qj, GHSA-vvgp-ww4w-46vf, GHSA-7qx7-33qx-rqx2, GHSA-mfr8-8qww-v76h, GHSA-vc7v-qv4w-wrv8, GHSA-f3mh-rxg3-f5g2 | Upgraded to 16.4.6 (PR #37) | fixed |
| F-002 | 2026-12-03 | pnpm audit | 1 critical, 2 high, 9 moderate, 2 low | cross-spawn, body-parser, hono, @hono/node-server, minimatch: all reached only through the `shadcn` CLI (a scaffolding tool; the app imports only its CSS); turbo < 2.9.14 | pnpm overrides to patched versions; turbo 2.9.14. `pnpm audit` reports none | fixed |
| F-003 | 2026-12-03 | ZAP rule 10055 (expected) | medium | The enforced CSP has no `script-src`; the full nonce policy is report-only | Accepted until after the Dec 4 presentation (ADR-0013); enforce with `CSP_MODE=enforce` once pages render per request | accepted (time-boxed) |
| F-004 | 2026-12-03 | ZAP rule 90004 (expected) | low | No Cross-Origin-Embedder-Policy or Cross-Origin-Resource-Policy | The app uses no cross-origin isolation features (SharedArrayBuffer); adding COEP would block Turnstile | accepted |
| F-005 | 2026-12-03 | pip-audit | unrated (CVE) | dnspython 2.9.0, opentelemetry-api 1.45.1, tornado 6.6 | Locked to 2.9.2, 1.45.3, 6.6.2 | fixed |
| F-008 | 2026-12-04 | Deploy check | high (availability) | The staging API had not deployed since Nov 23: Render deploys only when every check on the main commit passes, and Dependabot's uv updater fails every run (it cannot fetch the spaCy model wheel from a GitHub release URL), leaving a failed check on main. Main CI on #38 also failed on the New York timezone test bug (F-006), so the #38 API security headers and the #39 upload hardening were not live | uv removed from dependabot.yml (pip-audit still covers Python advisories); F-006 fixed in #39. Verify the API redeploys and serves the headers after this merges | fixed, verify |
| F-007 | 2026-12-03 | Semgrep (first two runs) | ERROR x7 | `subprocess-shell-true` in the vendored webapp-testing skill scripts (`.agents/`, `.claude/`); `run-shell-injection` in ci.yml (two steps interpolated `github.base_ref` into `run:`); `use-defused-xml-parse` in `sg test` JUnit reading | ci.yml now passes context values through `env:`. The skill scripts are dev tooling, never shipped or run in CI: excluded in `.semgrepignore`. The JUnit file is our own test output, and two test-only JWT findings (a forged token the test expects to be rejected; a fake gateway reading an already-verified token) are deliberate: `# nosemgrep` with the reason in the code | fixed / justified |
| F-006 | 2026-12-03 | Manual review | medium | Test helpers used a fixed UTC-4 for New York, so three API test files gave a different "tomorrow" between 23:00 and 24:00 EST | Helpers use `ZoneInfo("America/New_York")`; no expectation changed | fixed |

## How to add a finding

1. Copy the scanner output (rule id, package, version) without secrets or data rows.
2. Fix it, or write why it does not apply and when it will be revisited.
3. Link the PR. High and critical findings block a release until fixed or justified here.
