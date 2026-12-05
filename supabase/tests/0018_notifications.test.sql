-- SG-32 Part D: notifications come from triggers, users see and mark only their own, and
-- alert recipients carry their preferences.
begin;
create extension if not exists pgtap with schema extensions;

select plan(14);

select has_table('public', 'notifications', 'notifications exists');
select has_table('public', 'notification_prefs', 'notification_prefs exists');

insert into public.organizations (id, name) values ('e1800000-0000-4000-8000-000000000001', 'Ntf Org');
insert into public.facilities (id, organization_id, name)
values ('e1800000-0000-4000-8000-000000000002', 'e1800000-0000-4000-8000-000000000001', 'Ntf Fac');
insert into public.departments (id, facility_id, name, slug)
values ('e1800000-0000-4000-8000-00000000000a', 'e1800000-0000-4000-8000-000000000002', 'Ntf Dept', 'ntf-dept');
insert into auth.users (id, email, aud, role) values
  ('e1800000-0000-4000-8000-0000000000a1', 'ntf-tech@example.test', 'authenticated', 'authenticated'),
  ('e1800000-0000-4000-8000-0000000000a2', 'ntf-sup@example.test', 'authenticated', 'authenticated'),
  ('e1800000-0000-4000-8000-0000000000a3', 'ntf-steward@example.test', 'authenticated', 'authenticated'),
  ('e1800000-0000-4000-8000-0000000000a4', 'ntf-platform@example.test', 'authenticated', 'authenticated');
insert into public.memberships (user_id, department_id, role) values
  ('e1800000-0000-4000-8000-0000000000a1', 'e1800000-0000-4000-8000-00000000000a', 'technician'),
  ('e1800000-0000-4000-8000-0000000000a2', 'e1800000-0000-4000-8000-00000000000a', 'supervisor'),
  ('e1800000-0000-4000-8000-0000000000a3', 'e1800000-0000-4000-8000-00000000000a', 'data_steward'),
  ('e1800000-0000-4000-8000-0000000000a4', 'e1800000-0000-4000-8000-00000000000a', 'platform_admin');

-- Queries filter on this file's department: staging may hold other notifications.
-- Shift submitted -> the supervisor (not the technician who logged it).
insert into public.shift_actuals (id, department_id, shift_date, ot_labor_hours, source, created_by)
values ('e1800000-0000-4000-8000-0000000000c1', 'e1800000-0000-4000-8000-00000000000a',
        '2026-11-20', 4, 'simulated', 'e1800000-0000-4000-8000-0000000000a1');
update public.shift_actuals set status = 'submitted' where id = 'e1800000-0000-4000-8000-0000000000c1';
select is(
  (select array_agg(user_id::text) from public.notifications where type = 'shift_awaiting_approval'
     and department_id = 'e1800000-0000-4000-8000-00000000000a'),
  array['e1800000-0000-4000-8000-0000000000a2'],
  'a submitted shift notifies the supervisor only'
);
update public.shift_actuals set ot_labor_hours = 5 where id = 'e1800000-0000-4000-8000-0000000000c1';
select is((select count(*)::int from public.notifications where type = 'shift_awaiting_approval'
     and department_id = 'e1800000-0000-4000-8000-00000000000a'), 1,
          'editing a submitted shift does not notify again');

-- Import committed -> the data steward.
insert into public.import_jobs (id, department_id, original_filename, content_hash, created_by)
values ('e1800000-0000-4000-8000-0000000000d1', 'e1800000-0000-4000-8000-00000000000a',
        'week.csv', repeat('a', 64), 'e1800000-0000-4000-8000-0000000000a3');
update public.import_jobs set status = 'committed' where id = 'e1800000-0000-4000-8000-0000000000d1';
select is(
  (select array_agg(user_id::text) from public.notifications where type = 'import_committed'
     and department_id = 'e1800000-0000-4000-8000-00000000000a'),
  array['e1800000-0000-4000-8000-0000000000a3'],
  'a committed import notifies the data steward'
);

-- Model candidate -> platform admins, no department.
insert into public.model_versions (version, feature_set, artifact_path, card, metrics, training_dataset_ids)
values ('ntf-v1', 'full', 'models/ntf-v1', '{}', '{}', array[]::uuid[]);
select is(
  (select count(*)::int from public.notifications
   where type = 'model_candidate' and department_id is null
     and user_id = 'e1800000-0000-4000-8000-0000000000a4'),
  1, 'a model candidate notifies platform admins'
);

select throws_ok(
  $$insert into public.notifications (user_id, type) values ('e1800000-0000-4000-8000-0000000000a1', 'other')$$,
  '23514', null, 'type is one of the four kinds'
);
select throws_ok(
  $$insert into public.notification_prefs (user_id, alert_threshold_override) values ('e1800000-0000-4000-8000-0000000000a1', -1)$$,
  '23514', null, 'threshold override is between 0 and 100'
);

-- Recipients with preferences: defaults without a row, then the stored choice.
select is(
  (select email_alerts from public.alert_recipients_with_prefs('e1800000-0000-4000-8000-00000000000a')
   where user_id = 'e1800000-0000-4000-8000-0000000000a2'),
  true, 'no preference row means email alerts on'
);
insert into public.notification_prefs (user_id, email_alerts, alert_threshold_override)
values ('e1800000-0000-4000-8000-0000000000a2', false, 6.5);
select results_eq(
  $$select email_alerts, threshold_override from public.alert_recipients_with_prefs('e1800000-0000-4000-8000-00000000000a')$$,
  $$values (false, 6.50::numeric)$$,
  'recipients are supervisors and admins, with their preferences'
);

-- The supervisor sees and marks only their own notifications, and cannot change the payload.
set local role authenticated;
set local request.jwt.claims = '{"sub":"e1800000-0000-4000-8000-0000000000a2","role":"authenticated","aal":"aal2"}';
select is((select count(*)::int from public.notifications), 1, 'a user reads only their own rows');
update public.notifications set read_at = now();
select is((select count(*)::int from public.notifications where read_at is not null), 1,
          'a user marks their own notification read');
select throws_ok(
  $$update public.notifications set payload = '{"x": 1}'$$,
  '42501', null, 'a user cannot edit the payload'
);
set local request.jwt.claims = '{"sub":"e1800000-0000-4000-8000-0000000000a2","role":"authenticated","aal":"aal1"}';
select is((select count(*)::int from public.notifications), 0, 'aal1 sessions read nothing');
reset role;

select * from finish();
rollback;
