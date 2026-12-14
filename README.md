# SterileGuard AI

SterileGuard AI forecasts next-day overtime for a hospital Dental Central Sterile department and
recommends staffing changes before the shift starts. It shows an overtime estimate with an 80%
range, a burden category, plain-language drivers (SHAP), staffing scenarios and a short AI
briefing. It is decision support only, stores no patient data, and is an academic prototype for
CPE 595 Applied Machine Learning (Stevens, Group 8). HIPAA-style safeguards, not HIPAA certified.

Every staffing recommendation is a model estimate, not a guarantee. The model is trained and
evaluated on calibrated simulated days. No real department days were ingested (team decision,
SG-29).

## Live app

| What | Where |
| --- | --- |
| Web app (staging, used for the demo) | https://sterileguard-ai.vercel.app |
| API health | https://sterileguard-api.onrender.com/health |
| Status page | https://sterileguard-ai.vercel.app/status |
| Trust Center | https://sterileguard-ai.vercel.app/trust |

Sign-in is invite-only, with a password or magic link and mandatory two-factor (TOTP). The free
API sleeps after 15 idle minutes and takes about a minute to wake.

## What it does

| Screen | What you get |
| --- | --- |
| Plan tomorrow | Tomorrow's inputs (patients, staff by start time, equipment), with suggested values from recent days |
| Forecast | Overtime labor-hours with an 80% range, Low/Moderate/High burden with its probability, the top drivers in plain language, and an AI briefing |
| Scenarios | Every staffing option scored at once, the trade-off chart, and the smallest change that meets the department's target |
| Log a shift | A 4-step tablet form for what actually happened, with drafts kept offline |
| Shift history | Predicted vs actual for each day, with approvals |
| Imports | CSV or Excel upload with a PHI guard and an AI column-mapping agent |
| Model | Model performance, drift monitoring and the model card |
| Admin | Users and roles, department settings, audit log |

The app runs in English and Spanish. The Spanish is machine translated and not yet reviewed by a
speaker.

## Roles

| Role | Can do |
| --- | --- |
| Technician | See tomorrow's plan and forecast, log a shift, see shift history |
| Supervisor | Everything a technician can, plus edit and finalize the plan, run scenarios and apply one, approve shifts, see model performance |
| Department admin | Everything a supervisor can, plus invite users, change roles, department settings and the audit log |
| Data steward | Import data and review imports; cannot activate a model |
| Platform admin | Activate or roll back model versions |

Roles are enforced three times: the web app hides actions, the API rejects them, and Postgres
row-level security blocks them.

## Architecture

| Part | Stack | Hosting (free tier) |
| --- | --- | --- |
| Web | Next.js, TypeScript, next-intl, offline PWA | Vercel |
| API | FastAPI, scikit-learn, SHAP | Render (Docker) |
| Database and auth | Postgres with RLS, Supabase Auth with TOTP, Storage for models | Supabase |
| Simulator | SimPy, calibrated with Optuna, 5,000 days | offline |
| ML | HistGradientBoosting with monotonic constraints, quantile models, calibrated classifier, 7 activation gates | offline, weekly retrain in GitHub Actions |
| AI agents | NVIDIA NIM: briefing (number guardrail; a fallback model if the primary hangs, then the template), import mapping, translations | hosted API |

## Usage

The evening before a shift, on the live app:

1. **Supervisor, Plan tomorrow:** check the suggested inputs (patients, staff by start time,
   equipment), change what you know, then **Finalize plan**.
2. **Forecast:** **Compute forecast** shows the most likely overtime, its 80% range, the burden
   category with its probability, the drivers in plain language and the AI briefing.
3. **Scenarios:** **Run scenarios** scores every staffing option and recommends the smallest change
   that meets the department's target. **Apply to tomorrow's plan** asks first and recomputes.
4. **After the shift, technician, Log a shift:** four steps (date, overtime past 3:00 PM, context,
   review), then **Submit for approval**. Drafts are kept on the device, also offline.
5. **Supervisor, Shift history:** approve the logged shift; predicted and actual sit side by side.
6. **Model performance:** accuracy on logged days, drift checks and the model card.

Accounts are invite-only. Course reviewers can ask the team for a demo account.

## Dependencies

| Layer | Needs | Main libraries |
| --- | --- | --- |
| Web | Node 24, pnpm | Next.js, React, TanStack Query, next-intl, Recharts, Tailwind, Supabase JS |
| API and ML | Python 3.12, uv (or pip with `requirements.txt`) | FastAPI, scikit-learn, SHAP, pandas, SimPy, Optuna, psycopg, httpx |
| Database | Docker (local Supabase) | Postgres 17, pgTAP |
| AI agents | an NVIDIA NIM API key (optional: without it the app uses templates and manual mapping) | OpenAI-compatible client |

`requirements.txt` lists every Python dependency with its version, exported from `uv.lock`.

## Run it locally

Needs git, Node 24 (see `.nvmrc`), pnpm, uv, and Docker for the local database.

```bash
uv run sg bootstrap
uv run sg doctor
uv run sg dev
```

Web runs on http://localhost:3000, the API on http://localhost:8000. `uv run sg --help` lists every
command (tests, database, demo data, releases).

Python only, without uv: `pip install -r requirements.txt` on Python 3.12. The file is exported
from `uv.lock`, and a test keeps it current.

## Quality

- Unit, API, simulator, ML and agent tests (pytest, Vitest), pgTAP database and RLS tests.
- Playwright end-to-end journeys on Chromium, Firefox, WebKit and a tablet, visual regression, axe
  and Lighthouse, k6 load tests.
- Security: CSP with nonces, ZAP, Semgrep, gitleaks, a threat model and an ASVS L2 checklist.
- Results for v1.0.0: [ops/reports/release/v1.0.0-regression.md](ops/reports/release/v1.0.0-regression.md).

## Links

- [AGENTS.md](AGENTS.md): how people and AI agents work in this repo
- [docs/PLAN.md](docs/PLAN.md): technical plan v1.0
- [docs/adr/](docs/adr/): architecture decisions
- [docs/testing.md](docs/testing.md): test strategy
- [docs/accessibility-audit.md](docs/accessibility-audit.md): accessibility results
- [CHANGELOG.md](CHANGELOG.md): release notes
- [docs/ai-usage-log.md](docs/ai-usage-log.md): AI tools used and how

## AI tools used

Building it:

- **Claude Code (Anthropic)** helped implement tickets from the team's plan and specs and write
  tests and documentation: features, Playwright journeys, security and accessibility passes,
  staging bug bashes and release tooling. Every change went through a pull request with CI and
  was reviewed before merge.
- The repo is also set up for Codex and other agents through [AGENTS.md](AGENTS.md).
- The team decided the scope, the domain rules and the data policy and reviewed the work. Every
  meaningful use is in [docs/ai-usage-log.md](docs/ai-usage-log.md).

Inside the app (NVIDIA NIM, hosted, free tier):

- **Briefing:** `nvidia/nemotron-3.5-lightning-30b-a3b`, with `minimaxai/minimax-m3.1-flash` as a
  fallback if it hangs ([ADR-0023](docs/adr/0023-briefing-primary-model-nemotron.md)). A
  guardrail rejects any number not in the forecast; otherwise a fixed template answers.
- **Import mapping** and **translation drafts:** `minimaxai/minimax-m3.1-flash`.
- Models and settings: [ops/prompts/models.yaml](ops/prompts/models.yaml).

## Demo video and presentation

- **Full walkthrough of the live app (5:37):** https://youtu.be/aIlimIGqGFg. Recorded on the
  hosted app above. It shows every role: supervisor (plan, forecast, SHAP drivers, AI briefing,
  staffing scenarios, history, model performance), technician (offline drafts, log a shift), data
  steward (guarded import with AI column mapping), department admin (settings, audit log),
  platform admin (model registry) and the public Trust Center. All data shown is simulated, and
  the narration is an AI-generated voice.
- **Live app:** https://sterileguard-ai.vercel.app. Sign-in is invite-only, so the video is the
  way to see the signed-in screens.
