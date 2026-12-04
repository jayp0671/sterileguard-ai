-- SG-30: nightly automation (plan §7.3, §17.2). Alert de-duplication and one cleanup function.
-- Both are for the service role only: the nightly workflow calls the API's internal routes,
-- which use the service role. No user role can read or call them.

-- One alert email per department per forecast date, however often the nightly job runs.
create table public.alert_log (
  department_id uuid not null references public.departments (id) on delete cascade,
  target_date date not null,
  forecast_id uuid references public.forecasts (id) on delete set null,
  recipients integer not null default 0 check (recipients >= 0),
  status text not null default 'pending' check (status in ('pending', 'sent', 'skipped', 'failed')),
  created_at timestamptz not null default now(),
  primary key (department_id, target_date)
);
comment on table public.alert_log is
  'SG-30: one overtime alert per department and date (counts only, never addresses).';
create index alert_log_forecast_id_idx on public.alert_log (forecast_id);

alter table public.alert_log enable row level security;
revoke all on public.alert_log from anon, authenticated;

-- Deletes expired rows and returns what it removed, plus the storage paths of import files older
-- than 24 hours for the caller to delete from the private `imports` bucket (Storage objects are
-- removed through the Storage API, not SQL). Draft plans and actuals are kept for the
-- department's retention_days_drafts setting (default 30 days).
create function public.purge_expired()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  n_keys integer;
  n_cache integer;
  n_plans integer;
  n_actuals integer;
  paths jsonb;
begin
  n_keys := public.purge_idempotency_keys();

  delete from public.agent_cache where expires_at < now();
  get diagnostics n_cache = row_count;

  delete from public.shift_plans p
  using public.departments d
  where p.department_id = d.id
    and p.status = 'draft'
    and p.updated_at < now() - make_interval(
      days => coalesce((d.settings ->> 'retention_days_drafts')::integer, 30)
    );
  get diagnostics n_plans = row_count;

  delete from public.shift_actuals a
  using public.departments d
  where a.department_id = d.id
    and a.status = 'draft'
    and a.updated_at < now() - make_interval(
      days => coalesce((d.settings ->> 'retention_days_drafts')::integer, 30)
    );
  get diagnostics n_actuals = row_count;

  select coalesce(jsonb_agg(jsonb_build_object('job_id', j.id, 'path', j.storage_path)), '[]'::jsonb)
  into paths
  from public.import_jobs j
  where j.storage_path is not null and j.created_at < now() - interval '24 hours';

  return jsonb_build_object(
    'idempotency_keys', n_keys,
    'agent_cache', n_cache,
    'draft_plans', n_plans,
    'draft_actuals', n_actuals,
    'import_files', paths
  );
end;
$$;
revoke execute on function public.purge_expired() from anon, authenticated, public;
grant execute on function public.purge_expired() to service_role;

-- Alert recipients: the department's supervisors and department admins, with their language.
-- Until per-user alert preferences exist (SG-32) every supervisor gets the alert. Addresses go
-- only to the mail sender; the API never logs them.
create function public.alert_recipients(dept uuid)
returns table (email text, locale text)
language sql
stable
security definer
set search_path = ''
as $$
  select distinct u.email::text, coalesce(p.locale, 'en')
  from public.memberships m
  join auth.users u on u.id = m.user_id
  left join public.profiles p on p.user_id = m.user_id
  where m.department_id = dept
    and m.role in ('supervisor', 'dept_admin')
    and u.email is not null
    and u.deleted_at is null;
$$;
revoke execute on function public.alert_recipients(uuid) from anon, authenticated, public;
grant execute on function public.alert_recipients(uuid) to service_role;
