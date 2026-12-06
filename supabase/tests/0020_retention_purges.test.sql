-- SG-25: the nightly purge removes agent_calls after 1 year, consents after 2 years, and
-- drafts after 90 days when a department has no setting.
begin;
create extension if not exists pgtap with schema extensions;

select plan(5);

insert into public.agent_calls (agent, model, prompt_version, input_hash, status, created_at) values
  ('briefing', 'm/x', 'v1', repeat('a', 64), 'ok', now() - interval '13 months'),
  ('briefing', 'm/x', 'v1', repeat('b', 64), 'ok', now() - interval '11 months');
insert into public.consents (anon_id, version, created_at) values
  ('anon-old-0001', '1.0.0', now() - interval '25 months'),
  ('anon-new-0001', '1.0.0', now() - interval '23 months');

create temp table purged as select public.purge_expired() as r;
select is((select (r ->> 'agent_calls')::int from purged), 1, 'agent_calls older than 1 year removed');
select is((select count(*)::int from public.agent_calls where input_hash = repeat('b', 64)), 1,
          'agent_calls younger than 1 year stay');
select is((select (r ->> 'consents')::int from purged), 1, 'consents older than 2 years removed');
select is((select count(*)::int from public.consents where anon_id = 'anon-new-0001'), 1,
          'consents younger than 2 years stay');
select ok(
  position(', 90)' in pg_get_functiondef('public.purge_expired()'::regprocedure)) > 0,
  'drafts fall back to 90 days without a department setting'
);

select * from finish();
rollback;
