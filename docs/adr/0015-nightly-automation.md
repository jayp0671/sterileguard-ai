# 0015. Nightly automation through internal API routes, age-encrypted backups, manual activation

- Status: accepted (Jay, 2026-12-06, docs/adr/REVIEW.md)
- Date: 2026-12-04
- Deciders: Jay (reviewer needed)
- Ticket: SG-30

## Context and problem statement

SG-30 asks for nightly forecasts and alert emails, cleanup, encrypted backups, a memory sync and
a weekly retrain that proposes (never activates) a candidate model. GitHub Actions is the only
free scheduler we have; its cron runs in UTC. Scheduled jobs have no signed-in user, so they
cannot use the RLS path every request handler uses.

## Decisions

1. **Schedule.** Two crons, 22:00 and 23:00 UTC, and a gate job that continues only when it is
   18:00 in New York. This gives 6 PM local all year (EDT and EST) at the cost of one skipped
   run per day. Manual runs always pass the gate. Keep-alive stays in `keepalive.yml`.
2. **Internal routes, service role.** `POST /v1/internal/forecasts/run` and
   `POST /v1/internal/cleanup` are hidden from OpenAPI, need `X-Internal-Token` (constant-time
   compare, 404 otherwise, like `/internal/models/reload`) and run with the service role through
   `ServiceGateway`, which is used nowhere else. The forecast is the same `forecasts.compute`
   as the app's, with `trigger = 'scheduled'` and no author (`created_by` null). Only
   departments with a **final** real plan for their next workday are forecast.
3. **Alerts.** p50 at or above `alert_threshold_hours`, or P(high) of at least 0.5. Recipients are
   the department's supervisors and department admins (`alert_recipients()`, service role only)
   until SG-32 adds preferences. `alert_log` (primary key department + date) is written before
   sending, so a rerun never sends twice. Mail goes through plain SMTP settings on the API
   host; without them the alert is skipped and recorded in the run summary. The email is plain
   text in the recipient's language (Spanish marked as an unreviewed machine translation) and
   carries "Model estimate, not a guarantee."
4. **Cleanup.** `purge_expired()` (security definer, service role only) removes idempotency keys
   older than 24 h, expired `agent_cache` rows, and draft plans and draft actuals older than the
   department's `retention_days_drafts` (default 30). It returns import file paths older than
   24 h; the API deletes those objects through the Storage API (Supabase blocks deleting
   `storage.objects` from SQL) and clears `storage_path`.
5. **Backups.** `sg db backup` pipes `pg_dump --format=custom` of `public` and `auth` into
   `age -r <public key>`; plaintext never touches disk or the artifact. The public key is a repo
   variable; the private key stays offline. Artifacts are kept 7 days. `sg db restore` decrypts
   into a local database only and compares row counts (`ops/runbooks/restore.md`).
6. **Retrain.** Weekly (Sunday 14:00 UTC) on a new simulated dataset (seed = ISO year and week),
   tuned `full` and `core`, gates, `register` for runs whose gates passed, and a GitHub issue
   "Model candidate <version>" with metrics vs the active model, gates and the SHAP top 10.
   Activation stays manual.
7. **Memory sync** commits `STATE.md` as `github-actions[bot]` with `[skip ci]`. If branch
   protection refuses the push, the job reports it and does not fail the night.

## Consequences

- Nothing runs until Jay sets the GitHub settings listed at the top of `nightly.yml` and
  `retrain.yml` and the SMTP settings on the API host. Each missing setting skips its step with
  a note instead of failing.
- The API host gains SMTP credentials. Alert emails contain forecast numbers and driver
  sentences, never patient or employee data.
- Backups contain real data once SG-29 imports it; they are only ever stored encrypted.
- Retrain trains on simulated data only until real days exist (SG-29).
