# 0021. Department data source: entries in the demo department are simulated

- Status: accepted for the prototype (coding agent, Sprint 8, on the head chat's request); Jay to review
- Date: 2026-12-05
- Deciders: coding agent (Sprint 8); Jay to review
- Ticket: SG-34 (bug B5 in `ops/reports/release/v1.0.0-regression.md`)

## Context and problem statement

The API labelled every plan and shift log made in the app `source = 'real'`
(`services/plans.py`, `services/shifts.py`), including in the demo department
`00000000-0000-4000-8000-000000000003`, whose history is simulated. On staging, E2E runs and
demo clicks had created 12 such rows (8 `shift_actuals`, 4 `shift_plans`). That breaks three
things:

1. **Hard rule 2.** `source = 'real'` must mean real department data. Demo clicks were labelled
   as real.
2. **Monitoring and retraining.** Real-accuracy monitoring (SG-33) and any real-data retrain
   (SG-29) read `source = 'real'`, so demo entries would count.
3. **Release gate.** `sg release preflight` refuses a release while any `source = 'real'` row
   exists. Prod hosts the demo department too (ADR-0020).

## Considered options

1. **A department setting decides the source of the app's entries** (chosen):
   `departments.settings.data_source = "simulated"` for the demo department. Anything else,
   including a missing key, means "real".
2. Add a third source value `'demo'`. This needs a migration to the check constraint and changes
   to every validator (`sg_data.schema`, pandera, the API contract and web types). Too wide a
   change the week before the freeze.
3. Exclude the demo department in the preflight and in monitoring. That leaves rows labelled
   real that are not real.

## Decision

- `plans.entry_source(settings)` returns `"simulated"` when `settings.data_source` is
  `"simulated"`, and otherwise `"real"`.
- The app uses that source for **both writes and reads** of the department's own entries:
  - saving a plan
  - logging a shift, including the duplicate check and backfill plans
  - loading tomorrow's plan and plan history
  - the forecast input plan
  - the nightly run's final-plan check
  - live accuracy on the Model page
- The demo department can therefore still log, approve and track predicted vs actual. Its
  logged days line up with its simulated history, and it never writes `real`.
- `supabase/seed.sql` sets `data_source: "simulated"` on the demo department. A real
  department leaves it unset (real by default).
  - Admin > Department settings does not edit this key. Unknown keys are kept on save.
  - Only SQL or the relabel script can change it.
- Existing rows: `ops/scripts/relabel_demo_entries.py` (`sg db relabel-demo`) sets the setting
  and relabels `real` rows in simulated departments.
  - Where a simulated row already exists for the same date (unique on department, date and
    source), the duplicate demo entry is deleted. For a plan, its forecasts keep their numbers;
    `plan_id` is set to null.
  - Every change goes through the existing `audit_row_change` triggers, so `audit_log` holds the
    before image. The script prints the audit ids and has a `--restore` path.
  - It runs as a dry run in a rolled-back transaction unless `--apply` is given.
- Monitoring, retraining and the release gate keep counting only `source = 'real'`.

## Consequences

- In a demo department, a backfill for a date the simulated history already covers is refused as
  "already logged". That is the department's record for that date.
- The demo department's history list already showed simulated rows. New entries look the same.
- A real department works exactly as before (no setting means real).
- Risk: a misconfigured real department with `data_source = "simulated"` would label real
  entries as simulated. Only a platform admin with SQL can set it, and the admin settings form
  does not expose it.
