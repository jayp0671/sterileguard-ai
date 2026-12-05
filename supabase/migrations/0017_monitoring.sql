-- SG-33: drift and accuracy monitoring (plan §12.7). The ticket names this 0014_monitoring.sql;
-- 0014 is SG-25's compliance migration and 0016 is the last one merged, so this is 0017.
--
-- One row per weekly check of an active model version: population stability index per input
-- (last 4 weeks of real plans against the training distribution stored in the model card),
-- rolling 14-day real MAE and 80% coverage, and a status. `sg ml monitor` writes rows with the
-- service role from the weekly retrain workflow; nobody writes directly. Models are global, so
-- rows are too: supervisors and above in any department read them (same rule as
-- model_versions, 0007). Aggregates only: no data rows, no people.

create table public.model_monitoring (
  id uuid primary key default gen_random_uuid(),
  model_version text not null check (char_length(model_version) between 1 and 100),
  feature_set text not null default 'full' check (feature_set in ('full', 'core')),
  computed_at timestamptz not null default now(),
  -- {"regular_patients": 0.04, ...}; a feature with too few real days is absent
  psi jsonb not null default '{}'::jsonb check (jsonb_typeof(psi) = 'object'),
  real_mae numeric(6, 3) check (real_mae >= 0),
  real_coverage numeric(4, 3) check (real_coverage between 0 and 1),
  status text not null check (status in ('ok', 'drift', 'degraded')),
  -- sample sizes, the card values compared against, thresholds and reasons (aggregates only)
  details jsonb not null default '{}'::jsonb check (jsonb_typeof(details) = 'object')
);
comment on table public.model_monitoring is
  'SG-33: weekly drift (PSI) and real-accuracy checks of active models. Aggregates only.';

create index model_monitoring_version_computed_idx
  on public.model_monitoring (model_version, computed_at desc);
create index model_monitoring_computed_idx on public.model_monitoring (computed_at desc);

alter table public.model_monitoring enable row level security;
revoke all on public.model_monitoring from anon;
revoke insert, update, delete, truncate on public.model_monitoring from authenticated;

create policy model_monitoring_select on public.model_monitoring
for select to authenticated
using (
  (select public.is_aal2())
  and (select public.has_any_role(array['supervisor', 'dept_admin', 'platform_admin']::public.app_role[]))
);
