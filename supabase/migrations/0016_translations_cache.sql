-- SG-27: cache for on-demand note translations (POST /v1/agents/translate).
--
-- The source text has already passed the PHI guard before it reaches NIM, and the answer has
-- passed the translation guardrail before it is stored here. The key is
-- sha256(agent + prompt_version + model + canonical input JSON + target locale), so a row is
-- never looked up by its text. Only the API's service role reads or writes this table: no
-- policy grants anything to signed-in users, and anon and authenticated have no table
-- privileges at all (same pattern as agent_cache, 0013).

create table public.translations_cache (
  key text primary key check (key ~ '^[0-9a-f]{64}$'),
  target_locale text not null check (target_locale in ('en', 'es')),
  translated text not null check (char_length(translated) between 1 and 3000),
  model text not null check (char_length(model) <= 200),
  prompt_version text not null check (char_length(prompt_version) <= 20),
  created_at timestamptz not null default now(),
  expires_at timestamptz not null default now() + interval '30 days'
);
comment on table public.translations_cache is
  'SG-27: guarded note translations keyed by input hash; service role only.';
create index translations_cache_expires_at_idx on public.translations_cache (expires_at);

alter table public.translations_cache enable row level security;
revoke all on public.translations_cache from anon, authenticated;

-- The nightly purge (0015) also drops expired translations. Same body as 0015 plus one delete
-- and one count; 0015 itself is not edited.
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
    'translations_cache', n_translations,
    'draft_plans', n_plans,
    'draft_actuals', n_actuals,
    'import_files', paths
  );
end;
$$;
revoke execute on function public.purge_expired() from anon, authenticated, public;
grant execute on function public.purge_expired() to service_role;
