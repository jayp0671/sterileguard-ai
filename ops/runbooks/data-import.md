# Data import runbook (SG-21)

For real log files, such as Leo's week 1 or later Kronos exports. Real files stay on the
private team drive or the steward's laptop: never copy one into the repo, a ticket, a chat or
a prompt.

## 1. Profile (writes nothing)

```
uv run sg data profile "D:/private/week1.xlsx"
```

It prints the sheet and header row it chose, which columns the PHI guard dropped (names, IDs,
badge numbers), how many text cells it blocked, the proposed mapping (`exact`, `synonym`,
`fuzzy` or `template`), and row-level errors. Add `--sheet "Name"` to pick a sheet, and
`--week-start 2026-09-14` when the days are column headers like Mon, Tue.

## 2. Dry run against staging

```
uv run sg data import "D:/private/week1.xlsx" --department dental-cs --env staging
```

Same report, using the department's settings and saved mapping templates. Nothing is written.
Fix errors in a copy of the file, not by hand in the database.

## 3. Commit

```
uv run sg data import "D:/private/week1.xlsx" --department dental-cs --env staging --commit
```

- Valid rows load as `source = 'real'` plans (final) and actuals (approved), under one new
  dataset that points at the import job.
- Days that already have a real row are skipped. `--overwrite` replaces them: a department
  admin's decision, recorded by the audit triggers.
- Running the same file again changes nothing (matched by content hash).
- The mapping is saved as a template, so the next file with the same columns maps itself.

## Afterwards

- Check the days on the Shift history page (`/app/history`).
- The raw file is never uploaded by the CLI. Uploads through the app (SG-24) are deleted after
  commit, or 24 hours after upload at the latest (SG-30 nightly job).

## Real days for SG-29: quality report, sim-to-real, thresholds

Status: the tooling is built and tested on synthetic data only. The team set Leo's unlabeled
counts aside and stays on mock data, so nobody has run these steps on real days yet. Run them
only after the team decides to use real data, in this order, once about 30 real days are
committed with the steps above. Every output holds aggregates only, and `ops/reports/` and
`data/` are gitignored. Still, never commit a notebook with outputs, a CSV or a screenshot of
real days.

1. Quality report (reads the database, writes `ops/reports/data/real-quality.md`):

   ```
   uv run sg data report --source real --env staging
   uv run sg data report --source simulated --env staging
   ```

   Read the warnings first: duplicate dates, days without overtime, missing Tier 1 fields and
   fewer than 30 days. `--csv D:/private/days.csv` reads a private file instead of the database.

2. Recalibrate the simulator on the real days (SG-09 tooling), then validate:

   ```
   uv run sg sim calibrate --env staging
   uv run sg sim validate --env staging
   ```

3. Sim-to-real comparison (options a, b, c, both feature sets). Export the real days to a
   private CSV outside the repo (one row per date, canonical column names, no notes), then run:

   ```
   $env:SG_REAL_CSV = "D:/private/real_days.csv"; uv run sg ml notebook --run 03
   ```

   Without `--save` the outputs are not written back into the notebook. Figures go to
   `packages/ml/reports/figures/` (gitignored). Without `SG_REAL_CSV` the notebook runs on a
   clearly labelled synthetic stand-in.

4. Freeze the burden thresholds (ADR-0016). Look at the dry run first, then write once:

   ```
   uv run sg ml freeze-thresholds --env staging
   uv run sg ml freeze-thresholds --env staging --apply
   ```

   This needs at least 30 approved real days. It uses terciles by default and the zero-split
   only when the terciles collapse. Once frozen, it refuses to overwrite the values without
   `--force`. Record the values in ADR-0016.

5. Retrain with real thresholds: not wired yet. Training still uses the provisional simulated
   terciles (see ADR-0016 follow-up).

## Drift and accuracy monitoring (SG-33, ADR-0018)

Runs every Sunday inside `.github/workflows/retrain.yml`, before training, once
`SUPABASE_DB_URL_STAGING` is a repository secret. It writes one `model_monitoring` row per active
model and opens a GitHub issue when the status is `drift` or `degraded`. The Model page shows the
latest status, PSI per input and the rolling real MAE (Monitoring panel).

- Run it by hand: `uv run sg ml monitor --env staging` (needs `SUPABASE_URL_STAGING` and
  `SUPABASE_SERVICE_ROLE_KEY_STAGING` in `.env`, like `sg ml register`), or without storing:
  `--no-store`. A simulated dataset must exist for models trained before SG-33
  (`uv run sg sim run --days 2000 --env none`).
- Drill the alert: Actions, retrain, Run workflow with `monitor_only` and `synthetic_drift`
  ticked. It samples simulated plans with patients x1.4, opens an issue titled `[drill] ...`, and
  stores nothing. Locally: `uv run sg ml monitor --synthetic-drift`.
- When an issue opens: check whether the department really changed (new clinic sessions, staffing
  pattern), then retrain on recent real days (SG-29 tooling) and compare the candidate before
  activating anything. Until about 10 real plan days exist the check only reports
  "not enough real days".
