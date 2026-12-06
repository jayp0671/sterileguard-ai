# Production migration plan (SG-34)

The ordered list of migrations for an empty production Supabase project, with what each one
adds and how to recover if it fails. The table between the markers is generated from
`supabase/migrations` by `uv run sg release plan`; a test fails when it is stale.

## How prod is migrated

1. Create the prod project empty (no seed). `SUPABASE_DB_URL_PROD` goes in the main checkout's
   `.env` only (session pooler URL, password URL-encoded).
2. `uv run sg release preflight --env prod --version v1.0.0` lists every migration as pending
   and confirms there are no `source = 'real'` rows (a new project has none).
3. `uv run sg db migrate --env prod` prints the pending list (a `supabase db push --dry-run`) and
   stops. Read it: it must be exactly the rows below, in this order.
4. `uv run sg db migrate --env prod --confirm` applies them in file order.
5. `uv run sg release preflight --env prod --version v1.0.0` again: 0 pending, 0 unknown.
6. Prod is never tested with pgTAP (`sg db rls-test` refuses prod). The same files passed the
   full pgTAP suite and the RLS matrix (926 rows) on staging, migrated through 0019.

Seed data: none from the migrations themselves except two storage buckets (`models`,
`imports`, both private) and the `handle_new_user` trigger that creates a profile row at
sign-up. The demo tenancy (one simulated organization, facility and the Dental Central Sterile
department) is added only by `sg db seed --env prod --allow-prod-demo` (ADR-0020).

## Migrations in order

<!-- BEGIN GENERATED: sg release plan -->

| # | File | Ticket | What it adds | Tables, views, types | Functions |
| --- | --- | --- | --- | --- | --- |
| 1 | `0001_tenancy.sql` | SG-03 | tenancy schema, roles and the RLS pattern every later table copies | app_role, organizations, facilities, departments, profiles, memberships | set_updated_at, handle_new_user, is_aal2, is_member, has_role, is_platform_admin |
| 2 | `0002_invites.sql` | SG-04 | invite-only onboarding | invites | accept_pending_invites |
| 3 | `0003_session_policy.sql` | SG-04 | server-side enforcement of the 12-hour absolute session limit (plan §9.2) | - | session_age_seconds |
| 4 | `0004_shift_data.sql` | SG-08 | datasets, shift plans (inputs known at 7:00 AM) and shift actuals (outcomes) | datasets, shift_plans, shift_actuals | - |
| 5 | `0005_audit.sql` | SG-08 | append-only audit log | audit_log | audit_log_immutable, audit_row_change |
| 6 | `0006_idempotency.sql` | SG-11 | Idempotency-Key storage for POST, PUT and PATCH (plan §7.2) | idempotency_keys | purge_idempotency_keys |
| 7 | `0007_models.sql` | SG-14 | model registry (plan §12.7) | model_versions | has_any_role, activate_model_version, rollback_model_version |
| 8 | `0008_forecasts.sql` | SG-15 | forecasts and their SHAP drivers (plan §6.2, §7.2, §12) | forecasts, forecast_drivers | - |
| 9 | `0009_scenarios.sql` | SG-19 | staffing scenario runs (plan §6.2, §12.6) | scenarios | audit_scenario_change |
| 10 | `0010_shift_reopen.sql` | SG-20 | shift actuals workflow columns | - | - |
| 11 | `0011_imports.sql` | SG-21 | import jobs, mapping templates and the private imports bucket (plan §10.1) | import_jobs, mapping_templates | - |
| 12 | `0012_import_commit.sql` | SG-24 | commit an import job from the API with the data steward's own token (ADR-0010) | - | commit_import |
| 13 | `0013_agents.sql` | SG-23 | LLM usage log and response cache (plan §13) | agent_calls, agent_cache | - |
| 14 | `0014_compliance.sql` | SG-25 | policy acceptance, cookie consent log, and audited admin actions (plan §14) | policy_acceptances, consents, admin_actions | - |
| 15 | `0015_automation.sql` | SG-30 | nightly automation (plan §7.3, §17.2) | alert_log | purge_expired, alert_recipients |
| 16 | `0016_translations_cache.sql` | SG-27 | cache for on-demand note translations (POST /v1/agents/translate) | translations_cache | purge_expired |
| 17 | `0017_monitoring.sql` | SG-33 | drift and accuracy monitoring (plan §12.7) | model_monitoring | - |
| 18 | `0018_notifications.sql` | SG-32 Part D | in-app notifications and per-user alert preferences (plan §6.5) | notifications, notification_prefs | notify_department, notify_shift_submitted, notify_import_committed, notify_model_candidate, alert_recipients_with_prefs |
| 19 | `0019_is_invited.sql` | SG-32 Part C | Microsoft and Google sign-in stay invite-only | - | is_invited |
| 20 | `0020_retention_purges.sql` | SG-25 | the nightly purge matches the data-retention page (Jay, 2026-12-06, docs/legal-review-aid.md) | - | purge_expired |

<!-- END GENERATED -->

## Rollback notes

Hard rule 7: a merged migration is never edited or reverted in place. Recovery is one of:

| Situation | What to do |
| --- | --- |
| A file fails during the first prod push | The CLI stops at the failing file and records only the files that finished. Read the error, fix the cause outside the migration (for example a missing extension or a setting in the dashboard), and run `sg db migrate --env prod --confirm` again; it resumes at the failing file. |
| The first push goes wrong in a way that is hard to untangle | Prod holds no data yet: delete the prod project in the Supabase dashboard and create it again (free tier allows two active projects: staging and prod). Then start again at step 1. |
| A problem shows up after launch | Write a forward fix as the next free migration (0020 or later), trial it in a rolled-back transaction on staging, `sg db migrate --env staging`, `sg db rls-test --env staging`, then prod with `--confirm`. |
| The app release must go back but the schema stays | Every migration so far only adds tables, columns, functions and policies, so an older web or API build keeps working on the newer schema. Roll back the app (`sg release rollback --env prod`) and leave the database alone. |
| Data must be restored | `sg db restore` (ops/runbooks/restore.md) restores an age-encrypted backup into a local database for checking; restoring into prod is a manual, reviewed step. |

Migration-specific notes:

- **0001 tenancy** creates the `app_role` type and the RLS helpers every later file calls. If it
  fails, nothing else can run; recreate the project.
- **0002 invites** needs the `citext` extension (created in the `extensions` schema).
- **0003 session policy** reads `auth.sessions`; it needs the Supabase-managed `auth` schema,
  which every hosted project has.
- **0005 audit** makes `audit_log` append-only, even for the owner. Do not try to clean it up
  after a failed later file; leave it.
- **0007 models** and **0011 imports** create private storage buckets only when
  `storage.buckets` exists (hosted projects always have it).
- **0019 is_invited** is what keeps Microsoft and Google sign-in invite-only. OAuth stays off in
  prod until it is applied and the providers are enabled (ops/runbooks/oauth.md).
