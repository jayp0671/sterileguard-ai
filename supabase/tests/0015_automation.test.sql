-- SG-30: purge_expired removes only what has expired; alert_log and the automation functions are
-- for the service role only.
begin;
create extension if not exists pgtap with schema extensions;

select plan(11);

insert into public.organizations (id, name) values ('e0000000-0000-4000-8000-000000000001', 'Au Org');
insert into public.facilities (id, organization_id, name)
values ('e0000000-0000-4000-8000-000000000002', 'e0000000-0000-4000-8000-000000000001', 'Au Fac');
insert into public.departments (id, facility_id, name, slug, settings)
values ('e0000000-0000-4000-8000-000000000003', 'e0000000-0000-4000-8000-000000000002', 'Au Dept',
        'au-dept', '{"retention_days_drafts": 10}');
insert into auth.users (id, email, aud, role) values
  ('e0000000-0000-4000-8000-0000000000a1', 'au-sup@example.test', 'authenticated', 'authenticated'),
  ('e0000000-0000-4000-8000-0000000000a2', 'au-tech@example.test', 'authenticated', 'authenticated');
insert into public.memberships (user_id, department_id, role) values
  ('e0000000-0000-4000-8000-0000000000a1', 'e0000000-0000-4000-8000-000000000003', 'supervisor'),
  ('e0000000-0000-4000-8000-0000000000a2', 'e0000000-0000-4000-8000-000000000003', 'technician');

-- Old and fresh drafts, an old final plan, an old submitted actual.
insert into public.shift_plans (department_id, plan_date, regular_patients, morning_staff_present,
                                source, status, updated_at) values
  ('e0000000-0000-4000-8000-000000000003', '2026-01-05', 300, 8, 'real', 'draft', now() - interval '11 days'),
  ('e0000000-0000-4000-8000-000000000003', '2026-01-06', 300, 8, 'real', 'draft', now() - interval '9 days'),
  ('e0000000-0000-4000-8000-000000000003', '2026-01-07', 300, 8, 'real', 'final', now() - interval '90 days');
insert into public.shift_actuals (department_id, shift_date, ot_labor_hours, source, status, updated_at) values
  ('e0000000-0000-4000-8000-000000000003', '2026-01-05', 2, 'real', 'draft', now() - interval '11 days'),
  ('e0000000-0000-4000-8000-000000000003', '2026-01-06', 2, 'real', 'submitted', now() - interval '90 days');
insert into public.agent_cache (key, agent, value, expires_at) values
  (repeat('e', 64), 'briefing', '{}', now() - interval '1 minute'),
  (repeat('f', 64), 'briefing', '{}', now() + interval '1 day');
insert into public.import_jobs (department_id, storage_path, original_filename, content_hash, created_at) values
  ('e0000000-0000-4000-8000-000000000003', 'e0000000-0000-4000-8000-000000000003/old/a.xlsx', 'a.xlsx', 'h1',
   now() - interval '25 hours'),
  ('e0000000-0000-4000-8000-000000000003', 'e0000000-0000-4000-8000-000000000003/new/b.xlsx', 'b.xlsx', 'h2',
   now() - interval '1 hour');

select set_eq(
  $$select email from public.alert_recipients('e0000000-0000-4000-8000-000000000003')$$,
  array['au-sup@example.test'],
  'alert recipients are the supervisors, not technicians'
);

create temp table purged as select public.purge_expired() as r;

select is((select (r ->> 'draft_plans')::int from purged), 1, 'one expired draft plan removed');
select is(
  (select count(*)::int from public.shift_plans where department_id = 'e0000000-0000-4000-8000-000000000003'),
  2, 'the fresh draft and the final plan stay'
);
select is((select (r ->> 'draft_actuals')::int from purged), 1, 'one expired draft actual removed');
select is(
  (select status from public.shift_actuals where department_id = 'e0000000-0000-4000-8000-000000000003'),
  'submitted', 'submitted actuals are never purged'
);
select is((select (r ->> 'agent_cache')::int from purged), 1, 'expired agent cache rows removed');
select is(
  (select jsonb_array_length(r -> 'import_files') from purged), 1,
  'only import files older than 24 hours are returned for deletion'
);

set local role authenticated;
set local request.jwt.claims = '{"sub":"e0000000-0000-4000-8000-0000000000a1","role":"authenticated","aal":"aal2"}';
select throws_ok($$select public.purge_expired()$$, '42501', null, 'users cannot purge');
select throws_ok(
  $$select * from public.alert_recipients('e0000000-0000-4000-8000-000000000003')$$,
  '42501', null, 'users cannot list alert recipients'
);
select throws_ok($$select count(*) from public.alert_log$$, '42501', null, 'users cannot read alert_log');
reset role;

set local role anon;
select throws_ok($$select count(*) from public.alert_log$$, '42501', null, 'anon cannot read alert_log');
reset role;

select * from finish();
rollback;
