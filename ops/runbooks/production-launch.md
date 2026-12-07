# Production launch runbook (SG-34, ADR-0020)

Jay's exact steps to create production, in order, with a check after each and the way back.
Everything here needs Jay's accounts and keys, so the agent only wrote it. Free tiers only:
never add a card or pick a paid plan. About 60 to 90 minutes the first time.

Production = Supabase project `sterileguard-ai-prod` + Render service `sterileguard-api-prod`
+ Vercel project `sterileguard-ai-prod`, all built from the `release` branch, which only moves
to a tagged commit. Staging keeps following `main` and stays the fallback for the Dec 10 demo.

Run every command in the **main checkout** (`C:\Users\JayVe\OneDrive - stevens.edu\sterileguard-ai`),
which has `.env`. The names to fill are in `.env.production.example`; values never go in git.

## 0. Before you start (5 minutes)

0. **Once only (ADR-0021, bug B5):** relabel the demo department's app entries on staging.
   E2E runs and demo clicks logged them as `real`. Trial first (rolled back), then apply:
   ```powershell
   uv run sg db relabel-demo --env staging
   uv run sg db relabel-demo --env staging --apply
   ```
   The trial should list 4 relabelled and 4 deleted shift_actuals, plus 1 relabelled and
   3 deleted shift_plans (the deleted ones duplicate dates the simulated history already has).
   It should also report `source = 'real' rows left: 0`. Keep the printed request tag: it undoes
   the run with `uv run sg db relabel-demo --env staging --restore <tag> --apply`.
   On a new prod project, `seed.sql` already sets `data_source`, so this step is not needed there.
1. Pull main and check the release gate against staging:
   ```powershell
   git checkout main; git pull
   uv run sg release preflight --env staging --version v1.0.0
   uv run sg release smoke --env staging
   ```
   Every row must be `pass` (`warn` is fine). If CI on main is red, stop.
2. Decide two things and write them in the handoff:
   - OAuth in prod: **off for launch** is recommended (it needs app registrations, see
     `ops/runbooks/oauth.md`). Leave `NEXT_PUBLIC_OAUTH_PROVIDERS` unset.
   - Demo data in prod: **yes**, simulated only (ADR-0020). Confirm or reject the ADR.

## 1. Tag the release and create the `release` branch (5 minutes)

```powershell
uv run sg release notes --version v1.0.0 --write
git add CHANGELOG.md; git commit -m "docs(release): changelog for v1.0.0 [SG-34]"; git push
```

Wait for CI on that commit, then:

```powershell
uv run sg release tag --version v1.0.0
git push origin "refs/tags/v1.0.0^{commit}:refs/heads/release"
```

`sg release tag` runs the preflight again, tags, pushes the tag, and creates the GitHub release
with the notes. `release.yml` then smoke-tests staging and attaches the result to the release.

Check: `gh release view v1.0.0` shows the notes; `git ls-remote origin release` equals the tag's commit.

## 2. Supabase prod project (15 minutes)

1. https://supabase.com/dashboard > New project. Organization: the same free one. Name
   `sterileguard-ai-prod`. Region: the same as staging (West US 2, Oregon). Plan: **Free**.
   Generate a strong database password and keep it in your password manager.
2. Project Settings > API: copy the URL, anon key and service-role key into the main `.env`
   as `SUPABASE_URL_PROD`, `SUPABASE_SERVICE_ROLE_KEY_PROD` (and keep the anon key for Vercel
   and Render). Connect > Session pooler: put the URL, password URL-encoded, in `.env` as
   `SUPABASE_DB_URL_PROD`.
3. Authentication settings: apply **every row** of `ops/runbooks/auth-settings.md` (sign-ups
   off, TOTP on, password rules, JWT expiry 900 s, refresh rotation, asymmetric signing keys,
   email templates through `/auth/confirm`, custom SMTP). Site URL and redirect allow list:
   `https://sterileguard-ai-prod.vercel.app` and `https://sterileguard-ai-prod.vercel.app/**`
   (no preview wildcard in prod).
4. Migrate (the plan is `docs/release/migration-plan.md`):
   ```powershell
   uv run sg release preflight --env prod --version v1.0.0
   uv run sg db migrate --env prod
   uv run sg db migrate --env prod --confirm
   uv run sg release preflight --env prod --version v1.0.0
   ```
   The first `migrate` only lists the 19 pending files (0001 to 0019) and stops. Check: the
   last preflight shows 19 applied, pending none, zero `source = 'real'` rows.
5. Demo tenancy (ADR-0020; synthetic organization, facility and Dental Central Sterile):
   ```powershell
   uv run sg db seed --env prod --allow-prod-demo
   ```

Way back: prod holds no data yet, so delete the project (Settings > General > Delete project)
and start this section again.

## 3. API on Render (15 minutes)

1. https://dashboard.render.com > New > Web Service > the `jayp0671/sterileguard-ai` repo.
2. Name `sterileguard-api-prod`. Branch **`release`**. Runtime Docker. Dockerfile path
   `./apps/api/Dockerfile`, Docker build context `.`. Instance type **Free**.
3. Advanced: Health check path `/health`. Auto-Deploy: **On Commit** (the `release` branch
   only moves to a tag that already passed CI).
4. Environment: every name in the Render block of `.env.production.example`. `ENV=prod`,
   `CORS_ORIGINS=https://sterileguard-ai-prod.vercel.app`, `MODEL_BUCKET=models`,
   `SITE_URL=https://sterileguard-ai-prod.vercel.app`, `INTERNAL_TOKEN` with Render's Generate
   button. Leave `CORS_ORIGIN_REGEX` empty. Copy keys with the clipboard command in
   `ops/memory/ENVIRONMENTS.md` (a mangled paste gives 401s).
5. Create. The first build takes 5 to 10 minutes. Put the URL in `.env` as `API_URL_PROD`.

Check: `https://sterileguard-api-prod.onrender.com/health` answers `{"status":"ok"}`. `/ready`
answers `not ready` (no model yet) until section 5.

Way back: Events > an earlier deploy > Rollback, or delete the service.

## 4. Web on Vercel (10 minutes)

1. https://vercel.com/new > import `jayp0671/sterileguard-ai` again as a **second project**
   named `sterileguard-ai-prod` (Hobby). Root Directory `apps/web`. Framework Next.js.
2. Settings > Git > Production Branch: **`release`**. Settings > Environment Variables
   (Production): every name in the Vercel block of `.env.production.example`, with
   `NEXT_PUBLIC_APP_ENV=production`, `NEXT_PUBLIC_API_URL=https://sterileguard-api-prod.onrender.com`,
   `NEXT_PUBLIC_SITE_URL=https://sterileguard-ai-prod.vercel.app`. Leave `CSP_MODE` and
   `NEXT_PUBLIC_OAUTH_PROVIDERS` unset.
3. Deployments > Redeploy the latest `release` build (env vars are built in). Put the URL in
   `.env` as `WEB_URL_PROD`.

Check: `https://sterileguard-ai-prod.vercel.app/sign-in` loads, and the language list has no
pseudo-locale (it is hidden when `NEXT_PUBLIC_APP_ENV=production`).

Way back: Deployments > an earlier deployment > Promote to Production.

## 5. Accounts, model and demo data (20 minutes)

1. **Your account first (platform admin).** Supabase prod > Authentication > Users > Add user >
   Create new user (your email, a strong password, Auto Confirm on). Then SQL Editor:
   ```sql
   insert into public.memberships (user_id, department_id, role)
   select id, '00000000-0000-4000-8000-000000000003', 'platform_admin'
   from auth.users where email = '<your email>';
   ```
   Sign in at the prod web URL and enroll TOTP when asked.
2. **Teammates.** Admin > Users and invites > Invite (Leo and Carlos, the role each needs). They accept
   the email, set a password and enroll TOTP. No names go anywhere else.
3. **Final model.** Register the active staging model's run as a prod candidate:
   ```powershell
   uv run sg ml register --run 20261026-002617-full-s42 --env prod --confirm
   ```
   (The run folder is under `data/runs/` in the main checkout. If it is gone, train again with
   `uv run sg ml train --tune --seed 42` and evaluate it first.) Then in the prod app: Model
   performance > the candidate > Activate (fresh TOTP). Check: `/ready` says `ready` with that
   version. Within 5 minutes the API picks it up.
4. **Demo users and history** (simulated, ADR-0020). `DEMO_EMAIL_BASE` must already be in `.env`.
   ```powershell
   uv run sg demo seed-demo --env prod --allow-prod-demo
   ```
   Logins land in `ops/secrets/demo-totp.prod.json` (gitignored, separate from staging's file).

## 6. Smoke and announce (5 minutes)

```powershell
uv run sg release smoke --env prod --browser
gh variable set WEB_URL_PROD --body https://sterileguard-ai-prod.vercel.app
gh variable set API_URL_PROD --body https://sterileguard-api-prod.onrender.com
gh workflow run release.yml -f env=prod
```

Then sign in as the demo supervisor and click Forecast, Plan, Scenarios, Log a shift, History.
Record the result in `ops/memory/handoff.md` and update `ops/memory/ENVIRONMENTS.md`
(Production line). Set ClickUp SG-34 to complete only when prod smoke is green.

Optional: keep prod from pausing (free Supabase projects pause after a week idle):
`gh secret set SUPABASE_DB_URL_PROD` (paste the pooler URL). `keepalive.yml` then pings prod too.

## Rollback (any time after launch)

```powershell
uv run sg release rollback --env prod --to v1.0.0-rc.1
```

It checks the tag and prints the steps: promote the earlier Vercel deployment, roll back the
Render deploy, force the `release` branch back to the tag, roll back the model from Model
performance if needed. The database is never rolled back: write a forward-fix migration
(docs/release/migration-plan.md). Then `uv run sg release smoke --env prod`.

## Demo-safety freeze (ADR-0020)

- Dec 9 00:00 to Dec 11 00:00 New York (demo Dec 10): `freeze.yml` fails code PRs without the
  `release-fix` label. Docs-only PRs pass until Dec 10. Nothing merges on Dec 10.
- Do not move `release`, change env vars, or activate another model between Dec 9 and the
  presentation unless a P0 bug forces it; if it does, use the rollback above.
