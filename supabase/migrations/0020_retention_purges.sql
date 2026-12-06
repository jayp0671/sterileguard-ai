-- SG-25: the nightly purge matches the data-retention page (Jay, 2026-12-06,
-- docs/legal-review-aid.md).
--
-- - agent_calls (hashes only, 0013) older than 1 year are deleted.
-- - consents (0014) older than 2 years are deleted.
-- - Unsubmitted drafts fall back to 90 days, not 30, when a department has no
--   retention_days_drafts setting (the API and seed default is 90).
--
-- Same body as 0016 plus two deletes and two counts; 0015 and 0016 are not edited.

create or replace function public.purge_expired()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  n_keys integer;
  n_cache integer;
  n_translations integer;
  n_plans integer;
  n_actuals integer;
  n_agent_calls integer;
  n_consents integer;
  paths jsonb;
begin
  n_keys := public.purge_idempotency_keys();

  delete from public.agent_cache where expires_at < now();
  get diagnostics n_cache = row_count;

  delete from public.translations_cache where expires_at < now();
  get diagnostics n_translations = row_count;

  delete from public.shift_plans p
  using public.departments d
  where p.department_id = d.id
    and p.status = 'draft'
    and p.updated_at < now() - make_interval(
      days => coalesce((d.settings ->> 'retention_days_drafts')::integer, 90)
    );
  get diagnostics n_plans = row_count;

  delete from public.shift_actuals a
  using public.departments d
  where a.department_id = d.id
    and a.status = 'draft'
    and a.updated_at < now() - make_interval(
      days => coalesce((d.settings ->> 'retention_days_drafts')::integer, 90)
    );
  get diagnostics n_actuals = row_count;

  -- Retention page: AI usage records 1 year, cookie consent records 2 years.
  delete from public.agent_calls where created_at < now() - interval '1 year';
  get diagnostics n_agent_calls = row_count;

  delete from public.consents where created_at < now() - interval '2 years';
  get diagnostics n_consents = row_count;

  select coalesce(jsonb_agg(jsonb_build_object('job_id', j.id, 'path', j.storage_path)), '[]'::jsonb)
  into paths
  from public.import_jobs j
  where j.storage_path is not null and j.created_at < now() - interval '24 hours';

  return jsonb_build_object(
    'idempotency_keys', n_keys,
    'agent_cache', n_cache,
    'translations_cache', n_translations,
    'draft_plans', n_plans,
    'draft_actuals', n_actuals,
    'agent_calls', n_agent_calls,
    'consents', n_consents,
    'import_files', paths
  );
end;
$$;
revoke execute on function public.purge_expired() from anon, authenticated, public;
grant execute on function public.purge_expired() to service_role;
