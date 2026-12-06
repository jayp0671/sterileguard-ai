# TASKS

Mirror of ClickUp (SterileGuard workspace, folder SterileGuard AI). ClickUp is the source of truth.
Edit with `sg memory task add|done`.

Current sprint: Sprint 8 (release, SG-34) closed Dec 5; hardening Dec 5-6: bug bash fixes, CSP enforced, e2e green and flake under 2% on 4 browsers, v1.0.0-rc.1 tagged Dec 6. SG-35 and SG-36 (video, report) skipped by Jay's call: app completion first

| ID | Title | Lead | Status | PR |
| --- | --- | --- | --- | --- |
| SG-00 | READ FIRST: agent briefing, hard rules, DoD | All | reference | |
| SG-01 | Monorepo, sg CLI core, repo memory, agent hooks, skills | Jay | done |  |
| SG-02 | Web and API scaffolds, typed API contract, CI | Jay, Carlos | done; CI and Docker image unverified |  |
| SG-03 | Supabase projects, tenancy schema, roles, RLS | Jay | done; staging migrated, pgTAP 23/23 |  |
| SG-04 | Auth: invite-only, password, magic link, TOTP, session policy | Jay | done; TOTP journey pending demo users |  |
| SG-05 | Test strategy and harness for every layer | Carlos | done; review pending |  |
| SG-06 | Real data intake: week 1, log template, sim parameters | Leo | repo done; Leo tasks pending |  |
| SG-07 | Course admin: Carlos joined | All | done | |
| SG-08 | Canonical schema, shift tables, datasets, audit log | Leo, Jay | done | #2 |
| SG-09 | SimPy simulator, calibration, 5,000-day dataset | Leo, Jay | done; real-day calibration waits on Leo | #3 |
| SG-10 | Design system, app shell, styled auth | Jay | done; screenshots and web-design-guidelines audit pending | #4 |
| SG-11 | API security layer and Plan Tomorrow | Jay | done; staging migrated (0006) | #5 |
| SG-12 | Simulator correctness suite and RLS matrix | Carlos | done; matrix 375/375 on staging | #6 |
| SG-13 | ML pipeline: features, baselines, GBM with ranges, tuning, evaluation | Leo | done; ADR-0005 and term dates need Leo | #8 |
| SG-14 | SHAP drivers and model registry with hot swap | Leo, Jay | done; staging migrated (0007); ADR-0006 needs Leo | #9 |
| SG-15 | Forecast API and Forecast home page | Jay | done; staging migrated (0008) | #10, #13 |
| SG-16 | Staging deployment, keep-alive, demo seed | Jay, Leo | done; web on Vercel, API on Render (ADR-0007); shared demo users not created | #12, #15-#19 |
| SG-17 | ML activation gates and first E2E journeys | Carlos | done: gates, and E2E folded into SG-26 journeys (green on 4 projects) | #11, #35 |
| SG-18 | Midterm presentation and live demo (moved to Nov 8, video) | All | deck updated, live demo works; placeholders, narrated video and Canvas are the team's | #14 |
| SG-19 | Staffing scenario engine, API, Scenarios page | Leo, Jay | done; staging migrated (0009); ADR-0008 needs Leo; screenshots on the PR; staffing sensitivity finding for Leo | #21, #28 |
| SG-20 | Shift actuals: API, Log a shift, history, approvals, backfill | Jay | done; staging migrated (0010); screenshots on the PR | #22, #27 |
| SG-21 | Import pipeline v1 and PHI guard | Leo | done; staging migrated (0011); ADR-0009 needs Leo | #23 |
| SG-22 | Tests: messy fixtures, import and PHI tests, contract fuzzing | Carlos | done; contract job nightly | #24 |
| SG-23 | NVIDIA NIM client, briefing agent with number guardrail, import mapping agent | Jay, Leo | in progress: merged; NIM_API_KEY not set (models unconfirmed, cassettes are stand-ins); ADR-0011 needs review | #33 |
| SG-24 | Imports review UI and Model Performance page | Jay | in progress: merged; staging migrated (0012); staging import run needs a steward login; ADR-0010 needs review | #32 |
| SG-25 | Admin console, audit log viewer, Trust Center, policy acceptance, cookie consent | Jay | in progress: merged; staging migrated (0014); legal text needs human review; ADR-0012 needs review | #34 |
| SG-26 | Role end-to-end journeys across browsers, AI agent evals | Carlos | done: 7 journeys green on 4 projects (run 47588574560), agent evals replay green, flake rate chromium 0.33%, firefox 0.66%, webkit 0%, tablet 0% (runs 47609997199, 47618192544) | #35, #74, #76, #85, #86, #107, #108, #111, #114, #116, #117 |
| SG-27 | i18n EN/ES: messages, locale switching, Spanish drafts | Jay | in progress: coding merged (all 963 strings, i18n CI, Spanish legal banner, translate endpoint 0016, ADR-0014/0017); needs a Spanish review of es.json, es_core_news_sm approval, NIM_API_KEY | #48, #53, #54, #55, #56 |
| SG-28 | Security and accessibility: headers, CSP, scanners, threat model, ASVS, axe, Lighthouse | Jay, Carlos | in progress: merged; nonce on next-themes and Turnstile, Zod jitless (#80); CSP report-only until after Dec 16 (ADR-0013); before enforce: Next nonce missing on Vercel (B6), Turnstile versioned loader (B7); signed-in axe/Lighthouse wait on demo users; manual a11y passes (Carlos) | #37, #38, #39, #42, #80 |
| SG-29 | Real data: ingest, recalibrate, sim-to-real, freeze thresholds | Leo | in progress: synthetic-only tooling merged; no real data (team decision); ADR-0016 values pending | #50, #51 |
| SG-30 | Automation: nightly forecasts, alerts, backups, cleanup, weekly retrain | Jay, Leo | in progress: merged; staging migrated (0015); needs INTERNAL_TOKEN_STAGING, SMTP_*, BACKUP_AGE_RECIPIENT, retrain secrets, restore drill (ADR-0015) | #49 |
| SG-31 | QA extras: autofix loop, k6 load tests, visual regression | Carlos | in progress: all merged; visual stable 5/5 with Arabic RTL set; public load run passes (p95 241 ms); autofix live drill needs AUTOFIX_ENABLED + NIM_API_KEY; authed load run needs demo users + E2E_* secrets | #60, #61, #63, #67, #69 |
| SG-32 | Product extras: 12 languages, offline PWA, Microsoft/Google sign-in, notifications | Jay | in progress: all merged; staging migrated (0018, 0019); needs NIM full translations (sg i18n translate --all), language reviews, OAuth app registrations + NEXT_PUBLIC_OAUTH_PROVIDERS, ADR-0019 review | #64, #65, #66, #68, #69 |
| SG-33 | Drift and accuracy monitoring | Leo | done: merged; staging migrated (0017); drift drill opened issue #62 | #59 |
| SG-34 | Release: prod config, sg release, migration plan, smoke, launch runbook, regression, bug bash | Jay | in progress: tooling merged; bug bash B8-B21 fixed or recorded (ops/reports/release/v1.0.0-regression.md); B5 relabelled (0 real rows); preflight 9/9 and v1.0.0-rc.1 tagged on 34c3020 (Dec 6); demo on staging (ADR-0020 update); Jay's review items in handoff.md | #75, #77, #78, #80, #83, #88-#117 |
