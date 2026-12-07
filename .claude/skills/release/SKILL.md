---
name: release
description: Release and smoke-test procedure for SterileGuard AI (web on Vercel, API on Render, Supabase migrations; staging follows main, prod follows the release branch). Use when cutting a release, deploying, rolling back, or checking an environment.
---

# Release (SG-34, ADR-0020)

Staging = Vercel `sterileguard-ai` + Render `sterileguard-api`, deployed from `main`.
Prod = Vercel `sterileguard-ai-prod` + Render `sterileguard-api-prod`, deployed from the
`release` branch, which only moves to a tagged commit. Creating prod is Jay's
(`ops/runbooks/production-launch.md`); agents never enter keys or create accounts.

## Commands

| Command | What it does |
| --- | --- |
| `sg release preflight --env staging\|prod --version vX.Y.Z` | Tag format and free, HEAD == origin/main, clean tree, ci.yml green on main, `.env` names present (names only), migrations applied vs repo, zero `source = 'real'` rows (read-only session) |
| `sg release smoke --env staging\|prod [--browser]` | Read-only HTTP checks: pages, auth redirect, security headers, sw.js and manifest, robots and security.txt, API /health and /ready, 401 without a token, CORS, secret scan of every response (kinds only) |
| `sg release plan [--check]` | Regenerates the ordered migration table in `docs/release/migration-plan.md` (a test fails when stale) |
| `sg release notes --version vX [--write]` | Notes grouped by ticket from commit subjects; `--write` prepends CHANGELOG.md |
| `sg release tag --version vX` | Preflight, then tag, push the tag, create the GitHub release (a person runs it) |
| `sg release rollback --env prod [--to vX]` | Checks the tag and prints the rollback steps (Vercel promote, Render rollback, `release` branch, model) |

Every command takes `--dry-run` and `--json`; reports go to `ops/reports/release/`.

## Procedure

1. `sg release preflight` and `sg release smoke --env staging` all pass.
2. Migrations: `sg db migrate --env staging`, `sg db rls-test --env staging`; prod:
   `sg db migrate --env prod` (lists) then `--confirm`.
3. `sg release notes --write`, commit, CI green, `sg release tag --version vX`.
4. Prod: `git push origin "refs/tags/vX^{commit}:refs/heads/release"`. `release.yml` smoke-tests
   staging (and prod when the `WEB_URL_PROD`/`API_URL_PROD` variables exist) on every v* tag.
5. Before a demo: wake the API (`/ready`), `sg demo reset-demo --env <env>`.
6. Rollback: `sg release rollback --env prod`; never edit or revert a merged migration, write a
   forward fix.
7. Freeze Dec 9 to Dec 11 (`freeze.yml`, demo Dec 10): only `release-fix` PRs merge.
8. Update ENVIRONMENTS.md, `sg memory handoff`, `sg memory sync`.
