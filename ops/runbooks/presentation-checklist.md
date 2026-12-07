# Presentation and manual-steps checklist (Sprint 6 close, Dec 4 2026)

Agent-written checklist for Jay. Nothing here needs code; every row needs a person, a key or an account.

## Before the presentation (Dec 10; moved from Dec 4, then Dec 16), in order

Have everything ready by the end of Dec 8: code freezes on Dec 9 (ADR-0020).


1. **Wake staging 10 minutes before you present** (Render sleeps after 15 idle minutes):
   open https://sterileguard-api.onrender.com/ready until it says `"status": "ready"`, then
   https://sterileguard-ai.vercel.app/sign-in.
2. **Reset the demo data** (removes E2E imports and scenario leftovers):
   ```powershell
   uv run sg demo reset-demo --env staging
   ```
3. **Sign in once on the demo laptop** (your supervisor account, TOTP ready) and click through
   Forecast, Plan, Scenarios, Log a shift, History. If a page errors, use the backup recording.
4. **Language switch for the demo:** footer picker on /sign-in, or account menu > Language.
   Spanish is a machine-translated draft: say so if you show it.
5. **Backup recording:** have the narrated video from the midterm (SG-18) plus a new screen
   recording of the flow above open in a tab, in case staging or Wi-Fi fails.
6. **Talking points that must stay true:** decision support only; "Model estimate, not a
   guarantee"; HIPAA-style safeguards, academic prototype (never "HIPAA compliant"); trained on
   simulated data, real days pending (SG-29).
7. Do **not** merge Dependabot PRs (#41, #43-#47) or the CSP enforce switch before the demo.

## Manual steps waiting for Jay (no agent can do these)

| # | Step | Where | Unblocks |
| --- | --- | --- | --- |
| 1 | `DEMO_EMAIL_BASE` in .env, `uv run sg demo seed-demo --env staging`, `uv run sg demo e2e-secrets --apply`, then run e2e.yml and e2e-flake.yml | ops/runbooks/demo.md | Role journeys, signed-in axe and Lighthouse (SG-26, SG-28) |
| 2 | `NIM_API_KEY` in .env and Render, `uv run sg agents ping`, `uv run sg agents record` | ops/runbooks/nim.md | AI briefings, `sg i18n translate` (SG-23, SG-27) |
| 3 | GitHub secret `INTERNAL_TOKEN_STAGING` = Render's generated `INTERNAL_TOKEN` | Render > Environment, GitHub > Settings > Secrets | Nightly forecasts and cleanup (SG-30) |
| 4 | Render env `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Render > Environment | Alert emails (SG-30) |
| 5 | `age-keygen`, GitHub variable `BACKUP_AGE_RECIPIENT`; keep the private key offline; run the restore drill | ops/runbooks/restore.md | Encrypted backups (SG-30) |
| 6 | GitHub variable `SUPABASE_URL_STAGING`, secret `SUPABASE_SERVICE_ROLE_KEY_STAGING` | GitHub > Settings | Retrain registration (SG-30) |
| 7 | A person reviews the 11 legal drafts and the Spanish `es.json` | apps/web/src/content/legal/en, apps/web/src/messages/es.json | Release (SG-25, SG-27) |
| 8 | Review ADRs 0010-0015 (proposed) | docs/adr | Hard rule 7 |
| 9 | Decide SG-29 real data with Leo (team stayed on mock data) | ClickUp SG-29 | Thresholds, sim-to-real |
| 10 | After Dec 10: set `CSP_MODE=enforce` only after the nonce work (ADR-0013); review Dependabot majors | Vercel env, GitHub PRs | SG-28 |
