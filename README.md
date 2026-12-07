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
| AI agents | NVIDIA NIM: briefing (number guardrail, template fallback), import mapping, translations | hosted API |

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

Claude Code and Codex for implementation, NVIDIA NIM for in-app agents. See the AI usage log.
