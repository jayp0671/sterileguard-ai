# Automated fix loop (SG-31 Part A, plan §15.3)

When `ci` fails on a branch of this repository, `.github/workflows/autofix.yml`:

1. writes `ops/reports/failures/<run>.md` (failing tests with error excerpts up to 200 lines,
   files changed in the PR, likely related files) with `sg fix run`;
2. stops at the guardrail when a failure or the likely fix is in a protected path
   (`supabase/migrations/**`, `supabase/tests/**`, `apps/api/src/sg_api/deps.py`,
   `apps/api/src/sg_api/core/**`, `apps/web/src/middleware.ts` and `proxy.ts`, `.github/**`,
   legal content, any test file);
3. otherwise runs Aider up to 3 times on NVIDIA NIM (`coding` model in `ops/prompts/models.yaml`).
   An attempt counts only if the diff is at most 200 changed lines, touches no protected path,
   `sg test affected` passes and no previously passing test fails;
4. on success pushes `autofix/<pr>-<run>` and opens a PR into the failing branch, labeled
   `autofix`. **It is never merged automatically.** On failure it writes
   `ops/reports/autofix/<date>-<run>.md` (hypothesis, files, suggested fix) and opens an issue.

At most 10 runs a day; never on `main`, on `autofix/*` branches or on forks.

## Turn it on (Jay)

1. Repository secret `NIM_API_KEY` (same key as `ops/runbooks/nim.md`). Without it every run is
   report only.
2. Repository variable `AUTOFIX_ENABLED` = `true` (Settings, Secrets and variables, Actions,
   Variables). Until then only manual runs happen.

```powershell
gh secret set NIM_API_KEY
```

```powershell
gh variable set AUTOFIX_ENABLED --body true
```

## Run it by hand

- On GitHub: Actions, autofix, Run workflow, with the failed CI run id.
- Locally, report only: `uv run sg fix report --run <id>` (default: the latest failed run of the
  current branch).
- Locally with your own assistant: `uv run sg fix --run <id>` builds the report and opens Claude
  Code (`claude`) or Codex (`codex`), whichever is installed, with the report and the
  protected-path rules as the prompt.

## Reviewing an autofix PR

Read the diff like any other PR. The loop never edits tests, migrations, RLS, auth or legal text;
if a fix needs one of those, a person does it (with an ADR where AGENTS.md rule 7 applies).
