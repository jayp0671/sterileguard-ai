-- SG-33: model_monitoring checks hold, supervisors and above read it, nobody writes it directly.
begin;
create extension if not exists pgtap with schema extensions;

select plan(9);

select has_table('public', 'model_monitoring', 'model_monitoring exists');
select is(
  (select relrowsecurity from pg_class where oid = 'public.model_monitoring'::regclass),
  true, 'RLS is enabled'
);

insert into public.organizations (id, name) values ('e1700000-0000-4000-8000-000000000001', 'Mon Org');
insert into public.facilities (id, organization_id, name)
values ('e1700000-0000-4000-8000-000000000002', 'e1700000-0000-4000-8000-000000000001', 'Mon Fac');
insert into public.departments (id, facility_id, name, slug)
values ('e1700000-0000-4000-8000-00000000000a', 'e1700000-0000-4000-8000-000000000002', 'Mon Dept', 'mon-dept');
insert into auth.users (id, email, aud, role) values
  ('e1700000-0000-4000-8000-0000000000a1', 'mon-tech@example.test', 'authenticated', 'authenticated'),
  ('e1700000-0000-4000-8000-0000000000a2', 'mon-sup@example.test', 'authenticated', 'authenticated');
insert into public.memberships (user_id, department_id, role) values
  ('e1700000-0000-4000-8000-0000000000a1', 'e1700000-0000-4000-8000-00000000000a', 'technician'),
  ('e1700000-0000-4000-8000-0000000000a2', 'e1700000-0000-4000-8000-00000000000a', 'supervisor');

insert into public.model_monitoring (model_version, psi, real_mae, real_coverage, status)
values ('mon-v1', '{"regular_patients": 0.31}', 1.2, 0.8, 'drift');

select throws_ok(
  $$insert into public.model_monitoring (model_version, status) values ('mon-v1', 'bad')$$,
  '23514', null, 'status is ok, drift or degraded'
);
select throws_ok(
  $$insert into public.model_monitoring (model_version, status, real_coverage) values ('mon-v1', 'ok', 1.5)$$,
  '23514', null, 'coverage is a share between 0 and 1'
);
select throws_ok(
  $$insert into public.model_monitoring (model_version, status, psi) values ('mon-v1', 'ok', '[1]')$$,
  '23514', null, 'psi is a JSON object'
);

set local role authenticated;
set local request.jwt.claims = '{"sub":"e1700000-0000-4000-8000-0000000000a2","role":"authenticated","aal":"aal2"}';
select is((select count(*)::int from public.model_monitoring where model_version = 'mon-v1'), 1,
          'a supervisor reads monitoring rows');
select throws_ok(
  $$insert into public.model_monitoring (model_version, status) values ('mon-v2', 'ok')$$,
  '42501', null, 'a supervisor cannot write monitoring rows'
);
set local request.jwt.claims = '{"sub":"e1700000-0000-4000-8000-0000000000a1","role":"authenticated","aal":"aal2"}';
select is((select count(*)::int from public.model_monitoring), 0,
          'a technician reads no monitoring rows');
reset role;

set local role anon;
select throws_ok($$select count(*) from public.model_monitoring$$, '42501', null,
                 'anon cannot read model_monitoring');
reset role;

select * from finish();
rollback;
