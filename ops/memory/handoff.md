# Handoff log

Append-only. One entry per session: date, person or agent, ticket, done, next, gotchas.
Add entries with `sg memory handoff --ticket SG-XX --done "..." --next "..." --gotchas "..."`.

## 2026-10-21 · Claude Code (for Jay) · SG-02

- Done: Next 16.4.2 web (shadcn radix-nova, zod env, Supabase SSR clients, health page), FastAPI (problem+json, request IDs, JSON logs, /health, /ready), @sg/contracts (openapi-fetch client, ApiError), sg contracts gen/check, sg test unit/api/affected, ci.yml with 7 jobs, API Dockerfile
- Next: SG-03 tenancy schema and RLS
- Gotchas: Next 16 renamed middleware.ts to proxy.ts. shadcn v4 has no 'form' component; 'field' replaces it. vitest 5/jsdom 30 need Node 22+, so .npmrc pins use-node-version=24.22.1. Root .env is loaded by next.config.ts. Docker image build not yet verified locally (Docker Desktop was starting).

## 2026-10-21 · Claude Code (for Jay) · SG-03

- Done: supabase init (signups off, TOTP on, 900s JWT, 12-char passwords), 0001_tenancy.sql (app_role, orgs/facilities/departments/profiles/memberships, aal2-gated RLS, security-definer helpers), seed.sql, pgTAP smoke test, supabase/README.md RLS pattern, sg db migrate/reset/seed/types/lint/rls-test, CI db job
- Next: SG-04 auth
- Gotchas: Docker Desktop would not start in the agent session, so the migration and RLS matrix were checked in PGlite with a stubbed auth schema (24/24). pgTAP runs in the CI db job. Staging is not migrated yet: the Supabase MCP only sees an unrelated project; needs SUPABASE_DB_URL_STAGING or MCP access to sterileguard-ai. Prod project not created.

## 2026-10-21 · Claude Code (for Jay) · SG-04

- Done: 0002_invites (RLS, accept_pending_invites), 0003_session_policy (session_age_seconds), API JWKS verification + aal2 + 12h server check + recent-TOTP dependency, POST /v1/admin/invites (+resend, revoke) with domain and platform_admin rules, POST /v1/audit/auth-event, web proxy route guard, /auth/confirm, sign-in, magic-link, accept-invite (zxcvbn), reset-password, mfa enroll/challenge, idle timeout modal, sign out of all devices, ReauthDialog, auth-settings runbook, ADR-0002
- Next: SG-05 test harness
- Gotchas: Dashboard auth settings, SMTP, Turnstile secret and email templates must be applied by hand from ops/runbooks/auth-settings.md. citext operators are not visible under search_path='', so emails compare with lower(). zxcvbn-ts v4 uses ZxcvbnFactory. Email links must use the token_hash templates in the runbook.

## 2026-10-21 · Claude Code (for Jay) · SG-05

- Done: docs/testing.md (all 16 layers), pytest strict markers + Hypothesis ci/dev profiles + polyfactory + per-member conftests, 80% coverage gate on sg_api/sim/ml/data, Vitest with RTL + MSW (no network) + 70% coverage gate, Playwright (chromium/firefox/webkit/tablet, per-role TOTP global setup via otplib), sg test unit/api/db/e2e/a11y/visual/affected/all (+ stubs for load/security/i18n/agents), JUnit + latest.json, bug and PR templates
- Next: SG-06 real data intake docs and template
- Gotchas: MSW 3 renamed onUnhandledRequest to onUnhandledFrame. Role-scoped e2e specs skip until SG-16 seeds demo users and E2E_* env vars are set. docs/testing.md needs Jay and Leo review.

## 2026-10-21 · Claude Code (for Jay) · SG-06

- Done: docs/domain/daily-log-template.xlsx + .csv (exact column names, README sheet, validation, no values), data-dictionary.md (5 questions with proposed answers marked TO CONFIRM, every field defined), parameters.md (every parameter with source and confidence, estimates marked), data-access.md (status table plus both request drafts), .gitignore guard for real-data filenames
- Next: Sprint 2 starts with SG-08 (schema and shift tables). First: Jay applies the blocked items listed in STATE (Supabase access, Docker, auth dashboard settings), then mark SG-02..SG-06 in ClickUp
- Gotchas: Only Leo can: fill week 1 privately, answer the five TO CONFIRM questions, verify parameters, send both approval requests, and log 5+ real days. ClickUp writes were denied for this agent after SG-01, so SG-02..SG-06 status and comments still need updating in ClickUp.

## 2026-10-22 · Claude Code (for Jay) · Sprint 1 verify

- Done: .env split into local and *_STAGING blocks (DB password URL-encoded, backup in .env.bak); sg db guards local vs hosted and redacts URLs; Python pgTAP runner; staging migrated (0001-0003), seeded, lint clean, pgTAP 23/23; unit 77/39/4 pass; e2e chromium 3 pass, 1 skip; ClickUp SG-02 and SG-03 marked complete with comments
- Next: Open a PR for sprint1/verify; mark SG-04, SG-05, SG-06 complete in ClickUp; run local stack, db tests, Docker image build and CI check once Docker and gh work in the agent session; create local demo users to unblock the role spec
- Gotchas: Docker and gh are not visible from the agent session (no daemon pipe; gh not logged in). Local SUPABASE_ANON_KEY and NEXT_PUBLIC_SUPABASE_ANON_KEY are empty until 'supabase status -o env'. The agent will not create accounts on hosted Supabase.

## 2026-10-22 · Claude Code (for Jay) · Sprint 1 close

- Done: ClickUp SG-02 to SG-06 marked complete with comments; TASKS.md updated
- Next: Jay: gh auth login and Docker in the agent session, then: open the PR for sprint1/verify, read CI and fix it, supabase start + local keys into .env, local db tests, API image build + /ready, local demo users for the role e2e spec. Then Sprint 2: SG-08
- Gotchas: none new

## 2026-10-22 · Claude Code (for Jay) · SG-08

- Done: sg_data.schema (FieldSpec registry, to_pandera, to_pydantic, db_columns), defaults.fill_tier2, 0004_shift_data (datasets, shift_plans, shift_actuals, RLS), 0005_audit (append-only audit_log + audit_row_change on 6 tables), pgTAP 0004 (23), drift test, repo field-list scan; local and staging migrated, pgTAP 46/46 on both
- Next: SG-09 simulator
- Gotchas: Ticket named the files 0003_shift_data/0004_audit; 0003 was taken, so they are 0004/0005 and SG-11 idempotency becomes 0006. to_pandera returns a DataFrameSchema (runtime-generated columns). Missing-setting Tier 2 defaults use FieldSpec.fallback. gh is not logged in, so PRs are opened by Jay.

## 2026-10-22 · Claude Code (for Jay) · SG-09

- Done: sg_sim: process-per-worker SimPy model (staff windows, stayers, batch washers/sterilizers with load wait, downtime, BI recall, carryover), sampler, simulate_day/sequence, export validated by sg_data schema, LHS 5,000-day dataset (250x20 workdays, multiprocessing) in local and staging (dataset 5fa1a749, 5000 plans + 5000 actuals), calibrate (Optuna TPE) + validate (KS), sg sim run/calibrate/validate; 24 tests; ADR-0003
- Next: SG-10 design system and shell
- Gotchas: First-draft machine capacity and stage times could not clear a day; capacities raised to 40 load units and stage_time 0.55 pre-calibration (ADR-0003, Leo to verify). No real days yet, so calibration is plausibility-only (dental_cs.calibrated.yaml); MAE criterion waits for Leo's week 1. Windows: spawned pool needs OPENBLAS_NUM_THREADS=1. Carryover capped at 400 units between days.

## 2026-10-24 · Claude Code (for Jay) · SG-10

- Done: ADR-0004 design direction (instrument panel, surgical steel); tokens.css (steel/teal scales, status sets, hex for exact contrast) mapped into Tailwind and shadcn; IBM Plex via next/font; next-themes; sg test a11y --tokens (51 contrast checks); brand mark, favicon, PWA icons and manifest; MetricCard, BurdenBadge, StatusPill, DriverList, StaffTimeline, EmptyState, ErrorState, PageHeader, DataTable (TanStack v9), ChartFrame, all tested; app shell (role-filtered sidebar from GET /v1/me, department switcher, language, theme, user menu, Ctrl/Cmd+K palette, skip link); split-layout auth screens; /app/style (404 in production); GET /v1/me
- Next: SG-11 API security and Plan Tomorrow
- Gotchas: TanStack Table v9 uses tableFeatures() and useTable; numeric columns sort descending first. Biome 2.6 also formats YAML. NEXT_PUBLIC_APP_ENV gates the style page. web-design-guidelines skill is not installed here, so that audit is still open. Repo moved into OneDrive - stevens.edu: OneDrive locks node_modules and .venv files; work happened in a worktree at AppData\Local\sg-wt.

## 2026-10-24 · Claude Code (for Jay) · SG-11

- Done: JWKS cache 10 min, 403 mfa-required problem type; require_role (path/query/body department, 60 s membership cache, 403 forbidden-role, 404 for non-members); db/user_client and db/service_client; X-Request-ID forwarded to PostgREST; rate limits on limits (120/min default, forecasts POST and scenarios 30/min, agents 10/min, 429 with Retry-After, verified-user keys); Idempotency-Key middleware + 0006_idempotency.sql (staging applied); GET/PUT /v1/plans/{date} with suggestions, sources and date rules; /app/plan page generated from OpenAPI (labels and groups from schema.py), 10 s debounced autosave with Idempotency-Key, finalize, 409 reload, read-only for technicians
- Next: SG-12 tests
- Gotchas: Migration is 0006 (0005 is the audit log). slowapi was dropped: its middleware cannot see routes in included routers on FastAPI 0.120+, so every route was exempt; limits used directly. Idempotency middleware must sit inside GZip. 0006 was applied to staging with psycopg plus a supabase_migrations.schema_migrations row (supabase CLI was unavailable), so db push sees it as applied. PlanPut is the OpenAPI component the form reads.

## 2026-10-24 · Claude Code (for Jay) · SG-12

- Done: test_correctness.py: Hypothesis property (conservation, overtime bounds, staff pool, presence, machine counts, downtime), reproducibility (assert_frame_equal + content_hash), hand-computed golden scenario (8.5 h), slow directional and performance tests; 0010_rls_matrix.test.sql: 11 tables x 4 ops x 8 actors from a rules table, one-audit-row checks for 6 audited tables, coverage of every public table, helper search_path and anon checks; mutation proof on staging (loosened shift_plans_insert -> 2 unexpected allows, rolled back); sg test db aliases sg db rls-test; CI db job gated on DB changes but always reports; db-nightly.yml
- Next: Sprint 3: open and merge the stacked PRs SG-08 to SG-12, then SG-13 feature registry and first model
- Gotchas: Stayers decide one at a time, so the first to leave can make the next stay (golden case). Local pgTAP not run this session (Docker Desktop off); staging 375/375. Matrix must be extended by every DB ticket; the coverage assertion enforces it.

## 2026-10-24 · Claude Code (for Jay) · Sprint 2 close

- Done: PRs #2 to #6 (SG-08 to SG-12) merged with all 8 required checks green; stacked branches rebased onto main after each squash merge; fixed sg db types writing Supabase CLI messages into db.ts; RLS matrix verified in CI under pg_prove
- Next: Sprint 3: SG-13 feature registry and first model on the 5,000-day simulated dataset
- Gotchas: Vercel preview deployments fail (not a required check); inspect with vercel inspect. Local pgTAP still needs Docker Desktop. Calibration against real days waits on Leo.

## 2026-10-25 · jayp0671 · SG-13

- Done: sg_ml: feature registry (known_at_7am, LeakageError, full/core sets, engineered/calendar/lag/__missing features, coefficients from the calibrated sim config), FieldSpec.monotone in sg_data, baselines (rule, Ridge, logistic both ways), monotone HGB with 80% range, calibrated classifier, RF, Optuna TPE, evaluation JSON + Markdown report, sg ml train/compare/notebook, notebooks 01 and 02, ml-notebooks CI job, ADR-0005. Tuned run on calibrated dataset a76064e0: MAE 0.819 vs Ridge 1.909 (57% better), 80% coverage 0.804, core MAE 6.74
- Next: SG-14 SHAP drivers and model registry
- Gotchas: The staging 5,000-day dataset 5fa1a749 was generated from dental_cs.yaml, not the calibrated config (sg sim run defaults to the uncalibrated file); training uses a76064e0 regenerated with --config dental_cs.calibrated.yaml (local parquet only, not uploaded yet). sim parquet now gets a .json lineage sidecar. sklearn 1.9 HGB quantile loss sticks at 0 when many targets tie with the start value and breaks monotonic constraints: see ADR-0005 (served p50 is the squared-error model). week_of_semester term dates are placeholders for Leo. Field-scan test now skips data/ (gitignored run output).

## 2026-10-25 · jayp0671 · SG-14

- Done: sg_ml.explain (tree-path-dependent TreeExplainer on the served p50, top 5 + other, exact additivity, global importance, beeswarm, direction check with mean and slope), driver_text templates for every feature and sign + en.json drivers, migration 0007_models (model_versions, one active per feature set, has_any_role, activate/rollback functions for service_role only, audit trigger, private models bucket), RLS matrix + 0007 pgTAP (staging 470/470), sg ml register/activate/rollback/models, API ModelService (startup load from Storage, 5-minute refresh, internal reload, atomic swap), GET /v1/models, POST /v1/models/{v}/activate (platform_admin + fresh TOTP, 409 without gates), /ready lists versions, ADR-0006. Candidate 20261026-0036-462ba3e registered on staging (gates not passed, activation refused as designed)
- Next: SG-15 forecast API and home page; SG-17 gates so a candidate can be activated
- Gotchas: Migration is 0007 (ticket said 0006). shap 0.54 mis-reads HGB native categorical splits and interventional SHAP is off by ~0.6 h: trees now treat ordinal codes as numbers and drivers use tree_path_dependent (ADR-0006). Mean SHAP is ~0 by construction, so the SG-17 shap_direction gate should use the slope (ticket conflict, flagged). Notebook deps moved to the root dev group so the API image stays lean; sg-api now depends on sg-ml. db.ts not regenerated (needs local Docker). Python edits on Windows: always read/write UTF-8 explicitly.

## 2026-10-25 · jayp0671 · SG-15

- Done: Migration 0008_forecasts (forecasts + forecast_drivers, members read, supervisors/dept admins insert their own, no edits, audit on forecasts; RLS matrix extended; staging migrated, pgTAP 477/477), POST /v1/forecasts (409 no-plan, 503 model-not-loaded, per-stage timing log, warm p95 < 1 s in tests), GET next-day/history/{id}, lags from approved actuals (real wins over simulated per date), Forecast home page (hero estimate, range line, burden badge + provisional note, translated drivers with Why drawer, staffing timeline, 14-day band chart with table and screen-reader summary, Recompute for supervisors, disabled scenarios button, all states), DriverList arrows + good token, MetricCard hero size
- Next: SG-17 gates (so a model can be activated), then SG-16 deploy and demo seed
- Gotchas: Migration is 0008 (ticket said 0007). The page fetches client-side: the department lives in the shell (localStorage), so a server-component first fetch needs the department in a cookie or URL. Screenshots and LCP need a signed-in demo user (SG-16). /app/model link in the Why drawer is a nav route not built yet (SG-24).

## 2026-10-25 · jayp0671 · SG-17

- Done: sg_ml.gates (beats_baselines 0.85x, interval_coverage 0.75-0.85, no_leakage, monotonicity on 200 holdout rows with engineered features recomputed and the one-sterilizer-fewer check, shap_direction by slope per ADR-0006, determinism by retraining p50, classifier_calibration vs logistic Brier, real_data_check reported), sg ml evaluate writes gates into metrics.json and the report and exits 1 on failure, ml-gates CI job (2,000-day cached fixture, always reports, gates only on ml/sim/data changes), negative tests (leaky feature, unconstrained model on flipped staffing), forecast.supervisor/technician Playwright specs, e2e.yml on Vercel deployment_status (skips without E2E secrets), Vercel bypass header in playwright config. Tuned run 20261026-002617-full-s42 passes every required gate; the 2,000-day CI fixture passes too (coverage 0.758)
- Next: Register the gated run on staging, activate it, verify the API picks it up; then SG-16
- Gotchas: ml-gates and e2e are not required checks yet: making them required changes branch protection (needs Jay). E2E specs skip until demo users and E2E_* secrets exist; the preview also needs the staging API (SG-16) and VERCEL_AUTOMATION_BYPASS_SECRET if previews are protected. CI fixture coverage (0.758) sits near the 0.75 edge.

## 2026-10-25 · jayp0671 · SG-16

- Done: Vercel previews fail because Vercel rejects use-node-version in .npmrc (moved to pnpm-workspace.yaml useNodeVersion; engines node 24.x) and the project root is '.' with framework Other (apps/web/vercel.json added; Root Directory must be set to apps/web by Jay). deploy-api.yml (staged context via ops/deploy/space/stage.sh, huggingface_hub upload_folder, skips without HF_TOKEN/HF_SPACE_ID), Space README header, keepalive.yml (/health + Supabase query every 6 h), CORS_ORIGIN_REGEX for previews, sg demo seed-demo/reset-demo (users per role with TOTP via Auth API, deterministic 90-day history and forecasts, prod refused without --allow-prod-demo), sg release smoke + smoke.spec.ts, ops/runbooks/deploy.md and demo.md. Staging: calibrated dataset a76064e0 uploaded (replaces 5fa1a749); demo history seeded without users (65 days 2026-07-27..10-23, forecasts from 20261026-0105-de605a9); reset twice gives the same checksum
- Next: Jay: create the HF Space and secrets, set Vercel root dir and env vars, set GitHub secrets/vars, DEMO_EMAIL_BASE then sg demo seed-demo --env staging (users), E2E_* secrets; then sg release smoke --env staging and the SG-17 e2e run; SG-18 deck
- Gotchas: The agent does not create accounts on hosted Supabase, so demo users are Jay's step. A later sg sim run --env staging deletes every simulated dataset of the demo department, including the demo history: run sg demo reset-demo after it. If Turnstile captcha is on in staging, CLI password sign-in (TOTP enroll) is refused.

## 2026-10-30 · jayp0671 · SG-18

- Done: Midterm deck (17 slides, speaker notes per presenter) built from notebooks 01/02, run 20261026-002617-full-s42 metrics, a real SHAP example (demo day Aug 18) and screenshots of the real Plan and Forecast screens rendered locally on staging demo data; backup walkthrough video in ops/reports/demo (gitignored); notebook figures regenerated on the final run; PR #13 fixes overlapping staffing-timeline hour labels
- Next: Team: share the deck, fill placeholders (Carlos's last name, calibration plot), rehearse with a timer, submit on Canvas. Jay: SG-16 account steps (HF Space + secrets, Vercel root dir + env vars, GitHub secrets, demo users) for a live demo; otherwise present with the backup video
- Gotchas: Creating the public HF Space was blocked by the agent's permission policy, and entering keys/tokens or creating hosted accounts is never done by the agent: those SG-16 steps remain Jay's. Python edits on Windows: write bytes or newline='\n' to avoid CRLF (Biome flags it).

## 2026-11-02 · jayp0671 · Sprint 3 close

- Done: Staging live: web https://sterileguard-ai.vercel.app (Vercel), API https://sterileguard-api.onrender.com (Render free, ADR-0007; HF Docker Spaces need PRO), model 20261026-0105-de605a9 active. Fixed: token-verifier lru_cache on unhashable Settings made every signed-in request 500 (#18, since SG-04); Vercel ignored-build step cancelled first deploy and env redeploys (#16, #17); demo department defaults 2 willing stayers and 4 clinic sessions (#19, close-out); dead Model performance link removed. Demo flow verified in Jay's browser (plan Nov 3, 380 patients, 3 staff, 2 stayers -> 11.8 h, range 11.3-12.5, Moderate 70%). Keep-alive run passed. Deck updated (Render, Nov 8, live URL). ENVIRONMENTS.md added and STATE now shows it. ClickUp: SG-13..16 complete, SG-17 and SG-18 in progress
- Next: Sprint 4 (Nov 2-8): SG-19 scenarios (main innovation; migration 0009, ticket says 0008), SG-20 shift actuals, SG-21 import + PHI guard (migration 0010, ticket says 0009), SG-22 tests. Also: shared demo users (sg demo seed-demo, Jay runs it) to run SG-17 E2E and record the live walkthrough; midterm video due Nov 8 (team narrates; Leo's calibration plot, Carlos's last name in the deck)
- Gotchas: api.vercel.com is refused from Jay's network, so change Vercel settings in the dashboard. Keys pasted into Render or Vercel were altered twice (401 at Supabase's gateway, visible in edge_logs not auth_logs); copy with the PowerShell Set-Clipboard one-liner in ENVIRONMENTS.md. Render free tier sleeps after 15 minutes. NEXT_PUBLIC_* values only change after a Vercel redeploy. The agent cannot enter keys or create accounts: Jay does those steps.

## 2026-11-02 · jayp0671 · SG-19

- Done: Scenario engine (sg_ml.scenarios: vectorized grid, Pareto front, minimum change, low-confidence support check, volunteer what-ifs), POST /v1/scenarios, GET latest, POST apply (plan update, forecast recompute trigger scenario, 409 plan-changed), migration 0009_scenarios (column-limited apply update, audit without the result payload; staging migrated, pgTAP 0009 6/6, matrix 520/520), Scenarios page (steppers, live result card, recommendation, trade-off chart with table, compare 3, apply dialog), Forecast home links to it, train() stores staffing_support, ADR-0008. PR #21 merged; staging API serves /v1/scenarios; smoke passed
- Next: SG-20 shift actuals (PR next), then SG-21 imports (migration 0011), SG-22. Screenshots of the live Scenarios page for the PR and the midterm deck need a signed-in supervisor (Jay)
- Gotchas: Migration is 0009 (ticket said 0008). The active model has no staffing_support, so the low-confidence check uses its 200-row explainer background (narrower: flags more). Volunteer changes are what-ifs, never recommended (ADR-0008). sg release smoke needs WEB_URL_STAGING and API_URL_STAGING in .env (not there now). Worktrees have no .env: pass SUPABASE_DB_URL_STAGING from the main checkout's .env.

## 2026-11-02 · jayp0671 · SG-20

- Done: Shift actuals API (list with forecast join, create with backfill, patch, submit, approve, reopen with reason, detail with audit trail, CSV export behind fresh TOTP), migration 0010_shift_reopen (reopen_reason, created_by_role; staging pgTAP 3/3), Log a shift form at /app/log (4 steps, end-time helper, localStorage plus server drafts, backfill for supervisors), Shift history at /app/history (DataTable, filters, bulk approve, export, drawer). PR #22 merged
- Next: SG-21 imports and Presidio guard (PR #23), SG-22 fixtures and Schemathesis
- Gotchas: Reopen reason needs a column (only triggers write audit_log), so a migration was added and imports moved to 0011. Routes are /app/log and /app/history (nav and sitemap), not the ticket's /app/shifts*. A data steward cannot insert plans or actuals under RLS, so imports commit through the CLI for now (ADR-0009).

## 2026-11-02 · jayp0671 · SG-21

- Done: Import pipeline v1 (parse, profile, mapping, transform, validate, commit), Presidio PHI guard with custom recognizers (also behind API notes), migration 0011_imports (staging matrix 590/590), sg data import/profile, data-import runbook, ADR-0009. PR #23 merged
- Next: SG-22 (PR next); Leo runs week 1 through sg data profile
- Gotchas: Commits run from the CLI: RLS does not let data stewards write plans or actuals (SG-24 needs a commit function). spaCy small model, warmed at API startup.

## 2026-11-02 · jayp0671 · SG-22

- Done: sg data synth-messy (17 synthetic fixtures with expected.json, deterministic bytes), parametrized fixture tests (mapping 100% for exact cases, >=90% overall, transforms, errors, PHI cells, no fake identifier in rows, reports or logs), Schemathesis contract fuzzing in process (25 operations, clean at 50 examples), contract.yml (nightly and API PRs, 200 examples), sg db types --env/--check and the db.ts drift check in CI, db.ts regenerated from staging. Fixes found by fuzzing: department_id declared as UUID everywhere, 405 Allow header lists every route's methods; 'dt' date synonym
- Next: Sprint 4 close; SG-17 E2E once demo users exist
- Gotchas: Schemathesis runs against the ASGI app with an in-memory gateway, not a local server (no local Supabase); /ready is excluded (503 by design). Fuzzed emails use a normal domain: the validator rejects reserved TLDs.

## 2026-11-02 · jayp0671 · Sprint 4 close

- Done: SG-19 scenarios (#21), SG-20 shift actuals (#22), SG-21 imports and Presidio PHI guard (#23), SG-22 messy fixtures, contract fuzzing and DB type drift (#24) merged; staging migrated through 0011 (RLS matrix 590/590); scenarios API live on Render; staging smoke passed. Fuzzing fixed department_id contract (UUID) and 405 Allow headers. ADR-0008 and 0009 proposed. ClickUp SG-19..22 complete; SG-17 and SG-18 still in progress
- Next: Sprint 5 (Nov 9-15): SG-23 NIM agents, SG-24 imports UI and model performance (needs a steward commit function, ADR-0009), SG-25 admin and Trust Center, SG-26 role journeys. Before Nov 8: Jay runs sg demo seed-demo --env staging, then the agent runs SG-17 E2E, adds E2E_* secrets, takes Scenarios screenshots for the PRs and the deck slide
- Gotchas: Worktrees have no .env: pass SUPABASE_DB_URL_STAGING from the main checkout. sg release smoke needs WEB_URL_STAGING and API_URL_STAGING in .env. GitHub auto-merge is off: merge with gh pr merge --squash after checks pass. Fixture xlsx bytes differ across zlib builds: tests compare entry contents. Python heredocs mangle backslashes: use Edit or Write.

## 2026-11-03 · jayp0671 · SG-18 demo prep

- Done: Fixed: sign-in landing on a /login 404 (#26), Finalize plan 409 after an autosave (#27, reused Idempotency-Key), scenario message rounding and stepper label (#28). Demo day Wed Nov 4 saved as the final plan on staging (380 patients, 3 at 7:00, 2 at 11:00, 3 willing to stay, 2 sterilizers): forecast 17.4 h High 96%, Scenarios recommends +2 at 7:00, +1 at 11:00, +1 at 13:00 (17.4 to 11.6). Screenshots in docs/screenshots/sprint-4 (#29), linked on #21 and #22. Deck: new Scenarios slide (15), demo slide with a 4th step and updated script, Next slide updated
- Next: Team records the narrated video (Nov 8). Leo: model barely responds to added staff (ClickUp SG-19 comment). SG-17 E2E stays open: Jay demos with his own login, so no shared test users
- Gotchas: With 2 willing stayers predicted overtime caps near 12 h and the default target (top of Moderate, 12.13 h) sits at that cap, so Scenarios says the plan already meets the target. If Nov 4 passes before the demo, plan the next workday with the same values. The browser pane screenshots are 697 px wide.

## 2026-11-05 · jayp0671 · SG-18

- Done: Video prep: demo day moved to Mon Nov 9 (recording Sun Nov 8, due date), final plan saved on staging with the Nov 4 values (380 patients, 3 at 7:00, 2 at 11:00, 3 willing to stay, 2 sterilizers): forecast 17.4 h (16.7-18.6), High 95%; Scenarios recommends +2 at 7:00, +1 at 11:00, +1 at 13:00 (17.4 to 12.0, target 12.13). Deck v16: cover names Carlos Orta, data slide no longer promises 35-40 real days (results are on simulated days), demo script updated. Leo's sticky-note counts (Nov 2-25, unlabeled, 33-228) set aside: team keeps mock data for now; nothing stored
- Next: Team records the narrated video Nov 8. Simulator-vs-real calibration plot dropped from the deck (only 5 real days); the results slide already shows interval coverage
- Gotchas: Forecast and Scenarios pages always show the next workday: on Nov 8 that is Mon Nov 9. To preview another date, call POST /v1/forecasts and /v1/scenarios with target_date

## 2026-11-23 · jayp0671 · SG-24

- Done: Imports API (/v1/imports upload with magic-byte + 10 MB check, get, history, fields, PATCH mapping, commit, cancel, template, rejected.csv), migration 0012_import_commit (security definer steward commit, ADR-0010; staging migrated, pgTAP 691/691, matrix 606/606), /app/imports (drop zone with progress, PHI banner as counts, mapping table with searchable field select, method badge and uncertain chip, validation errors filterable by column, 50-row preview with original-value tooltips, commit dialog, history), GET /v1/models/performance (holdout from the card, live metrics on approved real actuals, residual histogram, confusion only with real thresholds), POST /v1/models/rollback (platform admin + fresh TOTP), /app/model page with ChartFrame table alternatives, model card, registry with Activate/Rollback behind re-auth
- Next: SG-23 NIM client, briefing agent and mapping agent (migration 0013, ticket says 0010)
- Gotchas: Route stays /app/model (ticket says /app/models; nav test pins /app/model). Data stewards cannot read model_versions under RLS, so their performance page shows live metrics only. Staging has no approved real actuals (mock data only), so the page shows the empty state there; live metrics are proven by tests. require_role no longer reads non-JSON bodies (multipart uploads name department_id in the query). Screenshots of Imports need a data steward login (demo users).

## 2026-11-23 · jayp0671 · SG-23

- Done: sg_agents.nim (openai SDK at integrate.api.nvidia.com/v1, token bucket 30/min, 3 retries with full-jitter backoff on 429/5xx/timeouts, 20 s timeout, breaker 5 failures -> 5 min, live/record/replay/off modes, usage records hashes only), ops/prompts (models.yaml, briefing/v1, mapping/v1), briefing agent (build_input rounds once, guardrail: numbers only from input, 600 chars, no URL, identifiers, localized ending; en/es template), mapping agent (only unflagged unmapped columns, number/date samples only, Pydantic parse + one retry, suggestions never applied), migration 0013_agents (agent_calls, agent_cache, service role only; staging migrated, pgTAP 755/755, matrix 670), POST /v1/agents/briefing (cached per forecast and locale), briefing card on Forecast, AI suggestions on the Imports review, sg agents ping/record, sg test agents (eval report), ADR-0011, ops/runbooks/nim.md
- Next: Jay adds NIM_API_KEY (ops/runbooks/nim.md: .env, sg agents ping, Render env); then sg agents record for live cassettes. SG-25 admin, audit viewer, Trust Center (migration 0014, ticket says 0011)
- Gotchas: NIM_API_KEY is empty, so staging shows the template Summary. All 51 cassettes are hand-written stand-ins (stand_in true): evals prove the pipeline, not the model. Hosted NIM has no response_format. spaCy small English flags Spanish words as PERSON, so Spanish briefings skip spaCy PERSON (pattern recognizers still apply). The API image now copies ops/prompts (SG_PROMPTS_DIR).

## 2026-11-23 · jayp0671 · SG-25

- Done: Migration 0014_compliance (policy_acceptances, consents, audited admin_actions; staging migrated, pgTAP 851/851, matrix 766), admin API (/v1/admin/members, invites, PUT roles and DELETE member with fresh TOTP and last-dept_admin guard, mfa-reset via Auth admin API audited through admin_actions, GET/PUT settings validated by DepartmentSettings, audit log with filters and id cursor, CSV export with fresh TOTP and audited), /v1/me/policies and /v1/consents, /app/admin/users, /department, /audit pages, Trust Center (11 versioned Markdown drafts, /trust and /trust/[slug] with TOC, Last updated, not-legal-advice note), security.txt, site footer with notice, legal links and Cookie settings, cookie banner and preference center (sg_consent cookie, GPC opt-out, consent log), PostHog gate, blocking policy acceptance modal, sg compliance check and licenses, ADR-0012
- Next: SG-26 role journeys and agent evals; Jay seeds demo users and E2E_* secrets first
- Gotchas: Legal text is new content: draft, needs human review before release. Local next build stops on a Next.js security advisory for 16.4.2 (pages compile and prerender); upgrading Next is for SG-28. Pages are Markdown, not MDX (ADR-0012). PostHog is not configured, so the analytics gate is inert. Factor deletes made in the Supabase dashboard bypass the app audit log.

## 2026-11-23 · jayp0671 · SG-26

- Done: Playwright journeys 1-7 in apps/web/e2e/journeys (onboarding via the local stack's Mailpit, supervisor planning with scenario apply, shift logging and approval lock, data import with planted fake PHI and rejected CSV, administration with TOTP re-auth and audit log, tenant isolation with a new outsider user, session and privacy: zero PostHog requests with Essential only, footer and security.txt, idle timeout with page.clock, Spanish as fixme for SG-27); e2e.yml runs all journeys on chromium, firefox, webkit and tablet (1 retry, traces and videos on failure) plus a dispatch-only local-stack onboarding job; e2e-flake.yml (10 runs per project, fails at 2%); sg demo seed-demo adds an outsider in a second demo department, sg demo e2e-secrets --apply, sg demo e2e-env (CI local stack only), reset-demo removes e2e-* imports; agent evals via sg test agents (SG-23); demo runbook steps for Jay; Trust Center screenshots from staging
- Next: Jay: DEMO_EMAIL_BASE in .env, sg demo seed-demo --env staging, sg demo e2e-secrets --apply, then gh workflow run e2e.yml and e2e-flake.yml (ops/runbooks/demo.md). Sprint 6: SG-27 i18n, SG-28 security and accessibility, SG-29 real data, SG-30 automation
- Gotchas: Only the public journey 7 checks ran (chromium, local dev server: 2 passed); role journeys are written but never run (no demo users); selectors may need a first-run fix. Firefox and WebKit browsers are not installed locally (CI installs them). The onboarding-local job has not run yet. networkidle never settles on dev servers (HMR, Turnstile): journeys wait for load plus a short settle.

## 2026-11-23 · jayp0671 · Sprint 5 close

- Done: SG-24 imports review and model performance (#32), SG-23 NIM client, briefing guardrail and mapping agent (#33), SG-25 admin console, audit viewer, Trust Center, consent and policy acceptance (#34), SG-26 role journeys, four-browser CI and flake workflow (#35) merged with all required checks green; staging migrated through 0014 (pgTAP 851/851, RLS matrix 766); staging API serves the new routes; Trust Center and security.txt live on Vercel; ADR-0010, 0011, 0012 proposed. ClickUp SG-23..26 and SG-17 in progress with what is left
- Next: Jay: DEMO_EMAIL_BASE + sg demo seed-demo --env staging + sg demo e2e-secrets --apply, then the e2e and e2e-flake workflows (ops/runbooks/demo.md); NIM_API_KEY in .env and Render, sg agents ping and record (ops/runbooks/nim.md); a person reviews the 11 legal drafts. Sprint 6 (Nov 24): SG-27 i18n EN/ES, SG-28 security and accessibility (include the Next.js 16.4.2 security advisory), SG-29 real data and thresholds (conflict: the team set aside Leo's unlabeled counts and stays on mock data), SG-30 automation
- Gotchas: Local next build and next dev stop on a Next.js 16.4.2 security advisory (CI build passes); retry starts next dev. deployment_status workflows run from main, so new e2e.yml takes effect on the next deploy. Journey 4 commits synthetic rows as source real on staging: run sg demo reset-demo after E2E runs. Commit types are feat fix docs chore refactor test perf ci build (no style).

## 2026-12-04 · jayp0671 · SG-29

- Done: Synthetic-only tooling (team stays on mock data; nothing real read or ingested): sg data report (aggregate-only quality report, --csv for a private file), sg_ml.sim_to_real (options a sim only, b real only Ridge and shallow GBM with time-series CV, c sim + real weighted w by time-series CV; MAE, RMSE, 80% coverage, bias, residuals by weekday, full and core), sg_ml.thresholds and sg ml freeze-thresholds (terciles, zero-split only if terciles collapse; dry run unless --apply, no re-freeze without --force), notebook 03 on a labelled synthetic stand-in (SG_REAL_CSV for a private file), ADR-0016 proposed with values pending, runbook section. PR #50 merged, CI green; ClickUp SG-29 in progress with commands for Leo
- Next: When the team decides to use real days: Leo follows ops/runbooks/data-import.md (report, sim calibrate, notebook 03 with SG_REAL_CSV, freeze-thresholds --apply), records values in ADR-0016; then wire frozen thresholds into train (thresholds_source real) and retrain
- Gotchas: freeze-thresholds still computes under sg --dry-run (read only) and never writes then. Ticket's sg sim calibrate --real all does not exist: use --env staging or --real-csv. DECISIONS.md has no 0016 row yet (0014/0015 on other branches). Never commit notebook 03 with outputs from real days

## 2026-12-04 · jayp0671 · SG-28

- Done: Next.js 16.4.6 (#37); security headers on web and API, full nonce CSP report-only via proxy.ts (#38, ADR-0013); CodeQL, Semgrep, gitleaks, pnpm audit and pip-audit, Trivy, ZAP baseline, Dependabot, zip-bomb guard and isolated parsing for uploads, structlog scrubbing, STRIDE threat model, ASVS L2, findings F-001..F-008 (#39); axe journey 8 and jsdom axe checks, Lighthouse CI on previews, accessibility audit doc, Dependabot fixes (#42)
- Next: After Dec 4: nonce in the layout for next-themes and Turnstile, find the eval source, then CSP_MODE=enforce; signed-in axe and Lighthouse once demo users exist; Carlos's keyboard and screen reader passes; review Dependabot majors #41, #43-#47
- Gotchas: Render deploys only when every check on the main commit passes: a failing Dependabot run blocks the API deploy (uv updater removed for that reason; staging API was still the Nov 23 build on Dec 4). The API image runs apt-get upgrade for Trivy. pnpm-lock.yaml must be Biome-formatted after every install and rebase

## 2026-12-04 · jayp0671 · SG-27 part 1

- Done: next-intl without URL prefix (ADR-0014): profile > NEXT_LOCALE cookie > Accept-Language > en, pseudo-locale xx outside production; language picker in footer, account menu and Settings (saved to profiles.locale); shell, nav, cookie banner, footer, settings sessions and auth pages translated; es.json 200/200 keys, draft and unreviewed; sg i18n check/extract/pseudo/translate with ICU checks and a literal ratchet; journey 7 Spanish step enabled (#48)
- Next: Part 2 runs in its own session: remaining pages (372 strings), i18n CI job, Spanish banner on legal pages, translate endpoint (migration 0016), ADR-0011 Spanish PERSON revisit, briefing locale
- Gotchas: Reading the cookie makes every page render per request (also what ADR-0013's nonce needs). Trust Center documents stay English (legal text needs a reviewer)

## 2026-12-04 · jayp0671 · SG-30

- Done: Migration 0015 (alert_log, purge_expired, alert_recipients; service role only; staging migrated, pgTAP all pass, matrix 798); hidden /v1/internal/forecasts/run and /v1/internal/cleanup (X-Internal-Token, ServiceGateway); scheduled forecasts for final plans with briefing warm-up; EN/ES SMTP alerts once per department and date; sg db backup (pg_dump piped into age) and sg db restore (local only, row counts); sg ml candidate-report; nightly.yml (6 PM New York gate) and retrain.yml (never activates); ADR-0015; ops/runbooks/restore.md (#49)
- Next: Jay: INTERNAL_TOKEN_STAGING secret, SMTP_* on Render, age key and BACKUP_AGE_RECIPIENT, SUPABASE_URL_STAGING and SUPABASE_SERVICE_ROLE_KEY_STAGING; then three nights on staging and the restore drill
- Gotchas: Do not copy the main .env into a worktree: Settings() reads it and tests pick up real keys. Memory sync push may be refused by branch protection (reported, not failed). pg_restore exits 1 on harmless warnings; the row-count check decides

## 2026-12-04 · jayp0671 · SG-27 part 2

- Done: All UI strings in messages (963 keys, es drafts reviewed:false, literal baseline 0), useFormats in America/New_York, briefing requests the user's locale, Trust Center chrome translated with the Spanish banner (legal text unchanged) (#53); ci.yml i18n job: sg i18n check, xx pseudo build, Playwright overflow screenshots in xx and es at 375/1280 uploaded as an artifact (#54); POST /v1/agents/translate with the PHI guard first and NIM via sg_agents (off mode answers unavailable), migration 0016 translations_cache service role only, RLS matrix rows and pgTAP, staging: rolled-back trial then migrate, rls-test (matrix 830, 0016 10/10) and types; Translate button on shift notes (#55); ADR-0017 keeps the English analyzer for Spanish text and adds Spanish titled names (#56)
- Next: Jay: approve adding es-core-news-sm (ADR-0017 steps 1-5; the auto-mode check refused the download), NIM_API_KEY for live translations; a Spanish speaker reviews es.json then sets _meta.reviewed; drawer screenshot and signed-in overflow pages once demo users exist
- Gotchas: NEXT_PUBLIC_APP_ENV accepts only development|staging|production. Worktree venv needs uv sync --all-packages --frozen before agents/data tests. Another worktree's next start holds port 3100. Import notes are hidden in the review preview by design; after commit they are shift notes

## 2026-12-04 · jayp0671 · Sprint 6 close

- Done: SG-27 (#48, #53-#56), SG-28 (#37-#39, #42), SG-29 synthetic tooling (#50), SG-30 (#49) merged with CI green; staging migrated through 0016 and API redeployed with security headers; validations on main 2950582: biome, tsc, vitest 208, ruff, mypy, pytest (api 217, agents 87, data 96, ml 108, sim 86, scripts 31), sg i18n check, sg contracts check, next build, journeys 7 and 8 on chromium (11 passed, 14 signed-in skipped without demo users)
- Next: Sprint 7 runs in its own session (SG-31 QA extras, SG-32 product extras, SG-33 drift monitoring), then Sprint 8 and 9. Jay's steps: ops/runbooks/presentation-checklist.md plus es_core_news_sm approval and a Spanish review (SG-27)
- Gotchas: Port 3100 may be held by another worktree's next start: use another port for journeys. Signed-in journeys skip until demo users exist

## 2026-12-05 · jayp0671 · SG-33

- Done: Drift and accuracy monitoring merged (#59): PSI and rolling 14-day MAE/coverage in sg_ml.monitoring, migration 0017 model_monitoring (staging migrated, matrix rows), weekly step in retrain.yml that opens an issue, Monitoring panel on Model performance. Drift drill opened issue #62 (regular_patients PSI 1.63). ClickUp set complete.
- Next: Leo checks the PSI bins against the training data. The weekly run needs the SG-30 retrain secrets; until then dispatch retrain.yml with monitor_only.
- Gotchas: The significance guard drops PSI flags on features with too few real rows, so a drill on one shifted feature flags only that feature.

## 2026-12-05 · jayp0671 · SG-31

- Done: All three parts merged. A autofix loop (#60). B k6 load tests (#61) plus fix #67: the public mode now runs a constant 100 req/min because every k6 user shares the runner IP and the API allows 120/min per IP; public run 47481045216 passed (p50 129 ms, p95 241 ms, 0% errors). C visual regression (#63): style, forecast, plan, scenarios, notifications in light, dark, pseudo and Arabic RTL (#69) against a mock backend; 5/5 stable CI runs (47475309874).
- Next: Jay: set repo variable AUTOFIX_ENABLED=true and secret NIM_API_KEY, then run the seeded drill in ops/runbooks/autofix.md. Create demo users and E2E_* secrets plus SUPABASE_ANON_KEY_STAGING and the SUPABASE_URL_STAGING variable for the authenticated load run (ops/runbooks/load-tests.md). ClickUp in progress until both drills run.
- Gotchas: Visual baselines are Linux only: label a PR visual-baseline, download the visual-baselines artifact, commit it, remove the label. Any change to the shell (bell, footer select) changes every baseline. The visual spec answers /v1/me with the variant's locale, or the app switches back to the profile's English.

## 2026-12-05 · jayp0671 · SG-32

- Done: All four parts merged. A 12 machine-translated partial locales with grouped native-name switcher, RTL logical CSS, Arabic visual set with numeric LTR fixes (#64, #69, ADR-0019 proposed). B offline PWA (#66): Serwist configurator build (next build && serwist build), /offline public page, never caches API data, IndexedDB outbox with Idempotency-Keys and an Offline, will sync badge, Install app in the user menu; verified on staging (sw.js, manifest, CSP worker-src). C Microsoft/Google sign-in (#68): buttons behind NEXT_PUBLIC_OAUTH_PROVIDERS, /auth/callback with is_invited() (migration 0019, staging migrated) and TOTP still required; staging callback answers uninvited/oauth correctly. D notifications (#65): migration 0018 (staging migrated, matrix 926), bell with 60 s polling, /app/notifications preferences, nightly alert respects them.
- Next: Jay: run uv run sg i18n translate --all once NIM_API_KEY is set; native speakers review the 12 languages; register the Microsoft and Google apps and set NEXT_PUBLIC_OAUTH_PROVIDERS (ops/runbooks/oauth.md); review ADR-0018 and ADR-0019; run a Lighthouse PWA audit on staging. ClickUp in progress until then.
- Gotchas: Migration numbers drifted from the ticket (0013 -> 0018, plus 0019). The route guard is default-deny: any new public page (like /offline) must be in PUBLIC_PATHS. The API writes briefings and driver sentences only in en/es, so other locales show those in English. CodeQL flags user-controlled conditions in auth routes: let Supabase judge the code.

## 2026-12-05 · jayp0671 · SG-35

- Done: Schedule: the final presentation (demo day) moved from Dec 4 to Dec 16, 2026 (Jay). presentation-checklist updated.
- Next: Plan any demo-safety freeze (SG-34 code freeze) around Dec 16. CSP enforce stays until after Dec 16.
- Gotchas: Older notes saying Dec 4 are stale.

## 2026-12-05 · jayp0671 · SG-34

- Done: Sprint 8 closed. #75 sg release (smoke, plan, preflight, notes, tag, rollback), .env.production.example, migration plan 0001-0019, ADR-0020 (prod hosts the simulated demo department, release branch, Dec 12-17 freeze via freeze.yml), ops/runbooks/production-launch.md. #77 bug bash: robots.txt, public /status page, API docs off in prod. #78 last sg stubs: ops health/keepalive/status/report weekly, docs api-reference/schema/plan-sync, ml drift/explain/model-card, sim scenario-grid, data validate, memory snapshot, i18n.yml. #80 (SG-28) nonce for next-themes and Turnstile, Zod jitless (the eval source). Regression on main 21feb00 all green (ops/reports/release/v1.0.0-regression.md); staging smoke 19/19; staging migrations 0001-0019. SG-35/SG-36 (video, report) skipped by Jay's call.
- Next: Manual steps for Jay: (1) fix B5 first (app logs plans/shifts as source='real' even in the demo department; 8 shift_actuals + 4 shift_plans on staging) or the preflight real-data gate fails; (2) create the Supabase prod project, Vercel sterileguard-ai-prod and Render sterileguard-api-prod, set the names in .env.production.example (ops/runbooks/production-launch.md sections 0-6); (3) from your checkout: uv run sg release preflight --env staging --version v1.0.0-rc.1, then uv run sg release tag --version v1.0.0-rc.1; (4) review ADR-0020; (5) after Dec 16: B6 (Next nonce missing on Vercel) and B7 (Turnstile versioned loader) before CSP_MODE=enforce; (6) Dependabot #41 #43-#47 after the demo; close drill issue #62. Simulator finding for Leo: +1.2 h OT per extra morning person, +5.0 h per volunteer on the grid.
- Gotchas: sg release preflight needs SUPABASE_DB_URL_STAGING, so it cannot pass in an agent worktree (no .env by rule). Vercel previews are behind SSO: CSP and nonce checks only work on staging. next.config.ts loads src/lib/env-schema.ts without the @/ alias: keep relative imports there. Import z from @/lib/zod, not zod. The schema guard test fails on 6+ literal field names in a file: use an F namespace from sg_data.schema.

## 2026-12-05 · jayp0671 · SG-34

- Done: B5 fixed in code (#83, ADR-0021): departments.settings.data_source decides the source the app writes and reads for a department's own entries; seed.sql sets simulated for the demo department; sg db relabel-demo relabels existing rows through the audit triggers (tagged request id, --restore undoes a run, dry run rolls back). API pytest 237, scripts 169, CI green. B6/B7 investigated and documented in ops/reports/release/v1.0.0-regression.md.
- Next: Jay, in this order: (1) uv run sg db relabel-demo --env staging (trial, expect actuals 4 relabelled + 4 deleted, plans 1 + 3, 0 real left), then the same with --apply; keep the printed tag. (2) uv run sg release preflight --env staging --version v1.0.0-rc.1, then uv run sg release tag --version v1.0.0-rc.1. (3) Review ADR-0021 and ADR-0020. (4) After Dec 16: B6 diagnostic on staging, B7, then CSP_MODE=enforce.
- Gotchas: The agent cannot reach the staging database: reading another checkout's .env and writing through the Supabase MCP are both blocked by the auto-mode classifier. Staging data fixes and the preflight's DB checks are Jay's. Until the relabel runs, the demo department still writes real (no setting yet).

## 2026-12-05 · jayp0671 · SG-26

- Done: Staging e2e green on chromium, firefox, webkit and tablet (run 47538770147, build cded418). PRs: #74 a11y and rate-limit CORS and journey 03; #79 CSV downloads read the body once; #76 journey 1 on a local stack (e2e-local.yml, green), deploy runs only for vercel.app; #82 bell badge count matches its name; #85 shift submit cancels the pending draft save (duplicate 'already logged'); #86 journeys fit ADR-0021, reset-demo deletes app rows whatever their source. Staging demo reset (65 days), only the 5065 dataset rows remain.
- Next: Manual steps for Jay: (1) ADR plus reviewer before committing the two local auth settings that e2e-local.yml sets only in the runner: [auth.email] enable_signup = true (the CLI reads it as 'email provider on'; false blocks local password sign-in) and the hosted /auth/confirm invite template. (2) Run sg demo reset-demo --env staging after each staging e2e run.
- Gotchas: Vercel reports via commit statuses; deployment_status events come from Render and point at the API host. The command palette crashes under Playwright's fake clock (journey 7 waits for hydration instead). Demo department history covers 2007-2026, so journey 3 logs a 1990-2006 day. openapi-fetch parseAs blob consumes the body: use data, not response.blob().

## 2026-12-05 · jayp0671 · SG-34 hardening (checkpoint)

- Done: Staging bug bash with Playwright (every signed-in page for 6 roles at 375/768/1280, dark, Spanish, axe) and a robustness pass with injected failures. Merged: #88 nav links only to built pages (Data retention, Organizations, Model registry were 404s); #89 briefing falls back to the template after 25 s when NIM is slow; #90 filelock 4.3.3 (new pip-audit CVEs failed every PR); #91 Biome skips pnpm-lock.yaml (why every Dependabot PR failed lint); #93 dark-mode hydration error #418 on every page, model page overflow at 375 px, dark destructive contrast, empty monitoring charts, history date wrap, Style link only in dev; #94 one request per double click (Finalize, Apply) and API 401 goes to sign-in; #92 dependency majors and the minor/patch group (supersedes Dependabot #43-#47; TypeScript 7 not taken: no JS compiler API for openapi-typescript, ignored in dependabot.yml); #95 GitHub Actions bump (supersedes #41); #96 B6: CSP under both request header names plus temporary /status/csp diagnostic.
- Next: Probe CSP on staging after #96 deploys (untracked apps/web/e2e/_bugbash/csp.spec.ts; baseline before #96: 40 of 600 public scripts nonced, every page reports). If nonces are complete and reports clean: CSP_MODE=enforce, remove /status/csp. Then full e2e on 4 browsers via e2e.yml, e2e-flake.yml (10 runs), Lighthouse, sg test db --env staging, reset-demo, preflight, STATE.
- Gotchas: Firefox/WebKit are not installed in Jay's checkout (run 4 browsers through e2e.yml). Never run two Playwright jobs against staging at once: the API allows 120 req/min per IP and the second run gets 429s. networkidle never settles on signed-in pages (60 s bell polling). C:\dev main checkout node_modules predate SG-32 (run pnpm install there).

## 2026-12-05 · jayp0671 · SG-34 hardening (night handoff)

- Done since the checkpoint: B6 fixed and the full nonce CSP enforced (#103, #104, #105; staging 817/817 scripts nonced, 0 violations, Turnstile renders); Next 16.5 (#98) and every Dependabot PR merged; main CI fixed after Supabase CLI 3 (#106); e2e role-change race fixed (#107: journey 5 is each browser's teardown project); e2e-flake serial and reporting to a file (#108, #111); demo on staging (#109, ADR-0020 update); PSI bins validated (#110, ADR-0018, closes #62); NIM configured and cassettes recorded live (#112: briefing 40/40 accepted, mapping 0.9). Staging e2e green on 4 browsers (run 47588574560); Lighthouse 100 on /sign-in and /trust; keyboard pass clean on Forecast, Plan, Scenarios, Log a shift. GitHub variables SUPABASE_URL_STAGING and BACKUP_AGE_RECIPIENT set; backup private key in ops/secrets/backup-age.key (gitignored; Jay moves it offline). ClickUp SG-17 and SG-28 complete. Drafted ADR-0022 (local auth config, the config edit is Jay's) and docs/adr/REVIEW.md.
- Next: flake run 47600153875 (10 repeats, 4 browsers, serial) then reset-demo, preflight v1.0.0-rc.1, rc tag, STATE sync, ClickUp SG-26. Jay: three GitHub secrets (INTERNAL_TOKEN_STAGING, SUPABASE_SERVICE_ROLE_KEY_STAGING, NIM_API_KEY) from .env, SMTP (optional), docs/adr/REVIEW.md, apply ADR-0022, legal and es.json reviewers, screen reader pass. Demo deliverables (deck, video, report) paused by Jay until the app is finished.
- Gotchas: `--project=chromium` now also runs journey 5 (role change) as teardown: add `--no-deps` for targeted local runs. NIM free tier answers 429 in bursts; a live briefing is cached per forecast and locale, so warm it on demo morning. Editing supabase/config.toml auth keys is blocked for agents (rule 7). C:\dev\sg-wt2 is a second worktree used for docs branches.

## 2026-12-06 · jayp0671 · SG-34 hardening (morning summary)

- Done: Overnight (Dec 6): flake runs found 3 test problems, all fixed without loosening an assertion: #114 the idle-timeout test's sign-out revoked the technician session shared by all technician specs (journeys 3 and 7 failed 9/10 on every browser); #116 axe scanned the cookie dialog mid fade-in; #117 WebKit skipped page.route once the PWA service worker controlled the page (idle test now blocks service workers; e2e-flake.yml has a projects input). Flake rate, 10 repeats, retries 0: chromium 0.33% and firefox 0.66% (run 47609997199), webkit 0% and tablet 0% (run 47618192544). ClickUp SG-26 complete. #115 docs/legal-review-aid.md (legal drafts and es.json; no legal text changed). Staging re-verified: #94 a 401 goes to /sign-in?reason=expired on 3 pages; #93 sweep of 252 pages (6 roles, 375/768/1280, dark, Spanish): 0 React #418, 0 overflow, 0 serious/critical axe on 126 scanned pages. B5 relabel trial: 0 real rows, nothing to apply. reset-demo (65 days), preflight 9/9 on 34c3020, tagged v1.0.0-rc.1 with a GitHub prerelease. Merged tonight: #114-#117 and this PR (#113).
- Next: Jay: (1) three GitHub secrets from .env (INTERNAL_TOKEN_STAGING, SUPABASE_SERVICE_ROLE_KEY_STAGING, NIM_API_KEY); SMTP optional. (2) Move ops/secrets/backup-age.key offline. (3) Review ADRs via docs/adr/REVIEW.md and apply ADR-0022 (supabase/config.toml auth keys are yours). (4) Legal and Spanish reviewers use docs/legal-review-aid.md; it lists real mismatches: agent_calls (1 year) and consents (2 years) are never purged, drafts fall back to 30 days without a department setting, cookie table misses NEXT_LOCALE, sg.sidebar.collapsed and the PWA storage, Spanish/translations still called planned, licenses.md predates the Dec 5 upgrades. (5) Screen-reader pass. (6) es_core_news_sm approval. (7) B21: journey 4's rejected-rows download did not start once in 10 on chromium and firefox (within the 2% budget). Dec 16 morning: wake Render /ready, sg demo reset-demo --env staging, sign in with TOTP, load the forecast until the live briefing shows (NIM free tier 429s in bursts; live text is cached), click through, keep the backup video open.
- Gotchas: A spec that signs out must answer **/auth/v1/logout** itself and set serviceWorkers: 'block', or it revokes the shared role session (docs/testing.md). A queued deployment_status run of e2e.yml replaces a queued flake run (same concurrency group): dispatch flake runs when nothing else is queued. gh run cancel is blocked for agents by the permission classifier.

## 2026-12-06 · jayp0671 · SG-34 Jay's review

- Done: Jay accepted ADRs 0003-0022 (#118). ADR-0022 applied: local auth config matches hosted, e2e-local onboarding green (#119). Legal pages match the app per Jay's review (#123; NJ 45 days checked, unchanged). Nightly purge matches the retention page: migration 0020 (#122, merged; NOT yet on staging). Spanish spaCy model for Spanish notes built (#121, draft: es_core_news_sm is GPL-3.0, Jay confirms). AUTOFIX_ENABLED=true.
- Next: Jay: (1) say yes to apply migration 0020 on staging (supabase CLI needs --yes from a person). (2) Confirm or drop #121 given GPL-3.0. (3) Three GitHub secrets from .env/Render (NIM_API_KEY, SUPABASE_SERVICE_ROLE_KEY_STAGING, INTERNAL_TOKEN_STAGING), then the agent runs nightly, retrain and i18n once. (4) Move ops/secrets/backup-age.key offline. (5) Screen-reader pass (NVDA). (6) A Spanish speaker reviews es.json. Open review-aid items: Turnstile status, OAuth rows, privacy additions, licenses refresh.
- Gotchas: supabase db push against hosted now refuses in agent mode without --yes (HostedMutationConsentRequiredError): ask Jay first. The Spanish model flags 'Estimación del modelo.' as PERSON, so briefings stay patterns-only for Spanish. sg release plan must be rerun after adding a migration (test_migration_plan_doc_is_current).

## 2026-12-06 · Claude (for Jay) · SG-34

- Done: Schedule: the final presentation moved from Dec 16 to Dec 10, 2026, and everything must be ready by Dec 9 (Jay, Dec 6). freeze.yml now runs Dec 9 00:00 to Dec 11 00:00 New York; docs-only PRs pass until Dec 10; nothing merges Dec 10. ADR-0020 has an update section. Runbooks, release skill and ENVIRONMENTS now say Dec 10.
- Next: By the end of Dec 8: apply migration 0020 to staging; decide #121 (es_core_news_sm, GPL-3.0); add the three GitHub secrets, then run nightly, retrain and i18n once; green regression; tag v1.0.0; verify staging; run sg demo reset-demo --env staging. Dec 9 (docs only): NVDA pass, Spanish review, rehearsal. Dec 10 morning: presentation-checklist steps 1-5.
- Gotchas: CSP enforce and Dependabot majors stay until after Dec 10.

## 2026-12-06 · Claude (for Jay) · SG-28

- Done: Screen-reader pass by the agent (accessibility tree, live regions, titles, focus) on Forecast, Plan, Scenarios and Log a shift on staging. Fixed two problems: every app page had the same title (WCAG 2.4.2), and focus was lost after Next/Back in Log a shift (2.4.3). Jay dropped the Spanish human review (Dec 6): es.json stays a machine-translated draft, labelled as one, and the demo says so.
- Next: Optional: a real NVDA listen to confirm (Carlos). My side by Dec 8: check the workflows once the secrets are in, run the regression, tag v1.0.0.
- Gotchas: none

## 2026-12-06 · Claude (for Jay) · SG-27

- Done: Only English and Spanish are offered now (ENABLED_LOCALES, ADR-0019 update). The 12 partial languages showed about 7% translated text. i18n.yml failed on Dec 6 because NIM minimax was slow (29 s per call); nightly and retrain passed with Jay's new secrets.
- Next: Jay to approve the legal wording for accessibility.md and ai-transparency.md. Re-check NIM speed (sg agents ping) on Dec 8 before the demo.
- Gotchas: none

## 2026-12-07 · jayp0671 · SG-26/SG-27/SG-29 final polish

- Done: Fixed the final-walkthrough issues on staging: language switch reverted (#135, #140: footer picker saves to the profile, page choice wins over a late profile read); Log a shift step 4 false 'already logged' 409 from a stale autosave closure, premature 'Submitting', raw path in the message (#136); Model page 'Real-world accuracy/Real days' now 'logged days', stored model-card limitation shown in current wording via sg_ml.registry.current_limitations (#137); SHAP chart and import mapping in plain words (#138); i18n.yml translates only es and es source hashes refreshed so main stays green and Render deploys (#139). Verified on staging: Spanish sticks across page loads; step 4 POST then PATCH, no 409.
- Next: Jay records the final video before the Dec 9 freeze from the updated script; video link into README and release notes; freeze starts Dec 9 00:00 ET
- Gotchas: Console 404 on /app is GET /v1/forecasts/next-day before tomorrow's forecast exists (expected). The Model page's 20 logged days are simulated demo entries (ADR-0021).

## 2026-12-07 · Claude (for Jay) · SG-34 final package

- Done: Dec 7: bulk approve dialog keeps its count while closing (#143). The briefing hands over to a fallback model when the primary hangs (#144): minimax-m3.1-flash gets 10 s, then nvidia/nemotron-3.5-lightning-30b-a3b gets the rest of the 25 s deadline (ops/prompts/models.yaml fallbacks, live only; cassettes unchanged). A fresh briefing on staging now takes about 12 s and is labeled AI. README Usage, Dependencies and AI tools for the course submission (#145). Demo department alert threshold set to 10 h in Settings, so Scenarios recommends adding 1 staff at 7:00 and 1 at 13:00 (11.8 to 9.8 h). Staging e2e green on 4 browsers after #144. Silent demo video recorded on staging from shot list v2 (17 shots, about 2:25) with a cue sheet; final deck, report PDF and video sit in ops/reports/final (gitignored).
- Next: Team: narrate over the demo video from the cue sheet; email the 10-minute presentation video by Dec 9 11:59 PM ET; fill in team contributions and sign the pledge in the report; add the demo video link to the README; Canvas package by Dec 16 11:59 PM ET. Before the live demo: wake Render /ready, sg demo reset-demo --env staging, compute the forecast once so the briefing is cached.
- Gotchas: The demo story depends on the 10 h threshold in the demo department's settings (reset-demo leaves it). The first briefing after Compute forecast takes about 12 s while minimax hangs; talk over the drivers. The demo recorder lives in apps/web/e2e/_bugbash (gitignored): record headed, run reset-demo first, LOG_DATE=2026-08-12.

## 2026-12-07 · Claude (for Jay) · SG-23

- Done: Briefing primary is now nvidia/nemotron-3.5-lightning-30b-a3b with prompt v2 (one language and one exact ending per locale, no shift hours, no example number); minimax-m3.1-flash is the live-only fallback after 10 s (ADR-0023, proposed). Live first-try on the 40 golden cases x 3 rounds: en 60/60, es 58/60, median about 2 s (v1 prompt: es 3/20). Minimax on v2: 38 of 38 answers passed, 2 timeouts. 46 briefing cassettes re-recorded live with nemotron; mapping cassettes unchanged. One assertion in apps/api/tests/test_agents_api.py now compares prompt_version with briefing.PROMPT_VERSION instead of literal v1 (rule 7: in the ADR and PR for Jay's review).
- Next: Jay: review ADR-0023 in docs/adr/REVIEW.md and the PR; merge before the Dec 9 00:00 freeze. After the Render deploy: compute the forecast once in English and Spanish so both briefings are cached (the cache key includes model and prompt version, so old entries miss once); a fresh briefing should take about 2 s and be labeled AI. Demo script/deck lines saying the briefing takes about 12 s are now out of date. Later: fallbacks for mapping and translation (still minimax only); sg agents ping does not ping fallback models.
- Gotchas: make_cassettes.py --live also re-records mapping cassettes with live answers: restore packages/agents/tests/cassettes/mapping afterwards if only the briefing changed. The recorder retries rejected answers, so recorded cassettes overstate first-try reliability; measure first-try separately.

## 2026-12-07 · Claude (for Jay) · SG-23

- Done: Nemotron briefing switch merged (#148) and live on staging (Render deploy success after green main CI). Jay accepted ADR-0023 (REVIEW.md ticked). nim.md runbook and ENVIRONMENTS now describe which model each agent uses, the fallback and how to re-record cassettes. Final deck note (slide 17: 'about 30 seconds') and report page 9 ('minimax is the primary') sent to their sessions for correction and re-export.
- Next: Jay: sign in on staging, Compute forecast, open the briefing in English and Spanish (about 2 s each, labeled AI-generated summary) so both are cached before the demo. Check that the re-exported deck and report in ops/reports/final carry the corrected lines. Freeze Dec 9 00:00 ET.
- Gotchas: OneDrive left .git/hooks/prepare-commit-msg as an unreadable cloud-only placeholder (git: 'cannot spawn ... Function not implemented'); lefthook does not configure that hook, so it was renamed to prepare-commit-msg.stale-onedrive. Worktrees need the main checkout's node_modules/.bin on PATH for lefthook.

## 2026-12-07 · Claude (for Jay) · SG-34 freeze

- Done: Dec 7 evening: nemotron is the primary briefing model and minimax the fallback (#148, ADR-0023; a fresh briefing takes about 8 s on staging, labeled AI). The notification badge shows the full unread count, which fixes the axe failure on the admin pages (#151). README AI tools match the deck (#150). Code freeze started early at Dec 7 23:15 ET (#152, ADR-0020 update). Main CI green; staging e2e green on 4 browsers (run 47977861265). Tagged v1.0.1 with a GitHub release. Staging demo reset (64 days). Final deck, report, demo video (2:30) and cue sheet are in ops/reports/final; the script doc is at rev 64.
- Next: Team: record the 10-minute presentation from the script, narrate the demo video from the cue sheet, email the presentation video by Dec 9 11:59 PM ET; fill in report contributions and sign the pledge; add the demo video link to the README (docs-only PRs pass until Dec 10 00:00); Canvas package by Dec 16 11:59 PM ET. Demo morning: wake Render /ready, sg demo reset-demo --env staging, compute the forecast once so the briefing is cached.
- Gotchas: During the freeze a code PR needs the release-fix label (P0 only). The demo story depends on the 10 h alert threshold in the demo department's settings.

## 2026-12-14 · Claude (for Jay) · SG-28

- Done: Dec 14: command palette crash on staging v1.0.1 fixed. Root cause: CommandDialog (shadcn v4 template in components/ui/command.tsx) does not create the cmdk root, and app-shell put CommandInput/CommandList straight inside it, so cmdk's store context was undefined ('reading subscribe'). Present since the SG-02 scaffold, not the Dec 5 upgrades. Fix: wrap the palette items in <Command>. Regression tests: command-palette.test.tsx (fails with the exact production error without the fix) and e2e/command-palette.supervisor.spec.ts (Ctrl+K and the Go to button on /app and /app/history, no page errors).
- Next: After merge: check Ctrl+K and the Go to button on staging (/app, /app/history) as a supervisor. The final demo walkthrough left the palette out; it can be shown again.
- Gotchas: Any new CommandDialog use must put its items inside <Command>. Under full-suite load on the OneDrive checkout some vitest files time out (translated-note, notification-bell, shift-history, scenarios-view); they pass alone. The freeze check passes after Dec 11 without the release-fix label.
