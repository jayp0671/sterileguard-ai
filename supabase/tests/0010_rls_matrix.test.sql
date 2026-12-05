-- SG-12: full RLS permission matrix (plan §2.2, §15.1).
-- Every table x {select, insert, update, delete} x {each department-A role, a department-B
-- technician, an aal1 user, anon}. Expected results live in the `rules` table below: each
-- (table, operation) lists the actors that are allowed, and every other actor must be denied.
-- Each attempt runs in its own subtransaction that is always rolled back, so attempts never
-- affect one another. Every later DB ticket must add its tables here.
begin;
create extension if not exists pgtap with schema extensions;

-- ---------------------------------------------------------------------------
-- Fixtures: org A (department A) and a separate org B (department B)
-- ---------------------------------------------------------------------------
insert into public.organizations (id, name) values
  ('40000000-0000-4000-8000-000000000001', 'Matrix Org A'),
  ('40000000-0000-4000-8000-000000000011', 'Matrix Org B');
insert into public.facilities (id, organization_id, name) values
  ('40000000-0000-4000-8000-000000000002', '40000000-0000-4000-8000-000000000001', 'Fac A'),
  ('40000000-0000-4000-8000-000000000012', '40000000-0000-4000-8000-000000000011', 'Fac B');
insert into public.departments (id, facility_id, name, slug) values
  ('40000000-0000-4000-8000-00000000000a', '40000000-0000-4000-8000-000000000002', 'Dept A', 'mx-dept-a'),
  ('40000000-0000-4000-8000-00000000000b', '40000000-0000-4000-8000-000000000012', 'Dept B', 'mx-dept-b');

insert into auth.users (id, email, aud, role) values
  ('40000000-0000-4000-8000-0000000000a1', 'mx-tech-a@example.test', 'authenticated', 'authenticated'),
  ('40000000-0000-4000-8000-0000000000a2', 'mx-sup-a@example.test', 'authenticated', 'authenticated'),
  ('40000000-0000-4000-8000-0000000000a3', 'mx-admin-a@example.test', 'authenticated', 'authenticated'),
  ('40000000-0000-4000-8000-0000000000a4', 'mx-steward-a@example.test', 'authenticated', 'authenticated'),
  ('40000000-0000-4000-8000-0000000000a5', 'mx-platform@example.test', 'authenticated', 'authenticated'),
  ('40000000-0000-4000-8000-0000000000a6', 'mx-aal1@example.test', 'authenticated', 'authenticated'),
  ('40000000-0000-4000-8000-0000000000b1', 'mx-tech-b@example.test', 'authenticated', 'authenticated'),
  ('40000000-0000-4000-8000-0000000000c1', 'mx-spare@example.test', 'authenticated', 'authenticated');

-- The platform admin's membership is in department B, so their access to A comes only from
-- is_platform_admin(). The aal1 user is a dept_admin of A who has not completed two-factor.
insert into public.memberships (user_id, department_id, role) values
  ('40000000-0000-4000-8000-0000000000a1', '40000000-0000-4000-8000-00000000000a', 'technician'),
  ('40000000-0000-4000-8000-0000000000a2', '40000000-0000-4000-8000-00000000000a', 'supervisor'),
  ('40000000-0000-4000-8000-0000000000a3', '40000000-0000-4000-8000-00000000000a', 'dept_admin'),
  ('40000000-0000-4000-8000-0000000000a4', '40000000-0000-4000-8000-00000000000a', 'data_steward'),
  ('40000000-0000-4000-8000-0000000000a5', '40000000-0000-4000-8000-00000000000b', 'platform_admin'),
  ('40000000-0000-4000-8000-0000000000a6', '40000000-0000-4000-8000-00000000000a', 'dept_admin'),
  ('40000000-0000-4000-8000-0000000000b1', '40000000-0000-4000-8000-00000000000b', 'technician');

insert into public.invites (id, email, department_id, role, invited_by) values
  ('40000000-0000-4000-8000-0000000000e1', 'mx-invitee@example.test',
   '40000000-0000-4000-8000-00000000000a', 'technician', '40000000-0000-4000-8000-0000000000a3');
insert into public.datasets (id, department_id, source, name, row_count, content_hash) values
  ('40000000-0000-4000-8000-0000000000f3', '40000000-0000-4000-8000-00000000000a',
   'simulated', 'mx', 1, 'hash');
insert into public.shift_plans (id, department_id, plan_date, regular_patients, morning_staff_present, source)
values ('40000000-0000-4000-8000-0000000000f1', '40000000-0000-4000-8000-00000000000a',
        '2026-11-02', 300, 3, 'real');
insert into public.shift_actuals (id, department_id, shift_date, ot_labor_hours, source, created_by)
values ('40000000-0000-4000-8000-0000000000f2', '40000000-0000-4000-8000-00000000000a',
        '2026-11-02', 4.5, 'real', '40000000-0000-4000-8000-0000000000a1');
insert into public.idempotency_keys (user_id, key, method, path, body_hash, status, response)
values ('40000000-0000-4000-8000-0000000000a1', 'mx-key-1', 'PUT', '/v1/plans/x', 'h', 200, '{}');
insert into public.model_versions (id, version, feature_set, artifact_path, card, metrics, training_dataset_ids)
values ('40000000-0000-4000-8000-0000000000d1', 'mx-20261026-0000-abc1234', 'full', 'mx/artifact.joblib',
        '{}', '{}', array['40000000-0000-4000-8000-0000000000f3']::uuid[]);
insert into public.forecasts (id, department_id, target_date, plan_id, model_version, feature_set, ot_p10, ot_p50, ot_p90, trigger, created_by)
values ('40000000-0000-4000-8000-0000000000d3', '40000000-0000-4000-8000-00000000000a', '2026-11-02',
        '40000000-0000-4000-8000-0000000000f1', 'mx-v', 'full', 1, 2, 3, 'manual', '40000000-0000-4000-8000-0000000000a2');
insert into public.forecast_drivers (forecast_id, rank, feature, value, contribution_hours, text_key, default_text)
values ('40000000-0000-4000-8000-0000000000d3', 1, 'regular_patients', '300', 1.2, 'drivers.regular_patients.pos', 'x');
insert into public.scenarios (id, department_id, target_date, forecast_id, model_version, request, result, created_by)
values ('40000000-0000-4000-8000-0000000000d5', '40000000-0000-4000-8000-00000000000a', '2026-11-02',
        '40000000-0000-4000-8000-0000000000d3', 'mx-v', '{}', '{"options": []}', '40000000-0000-4000-8000-0000000000a2');
insert into public.import_jobs (id, department_id, original_filename, content_hash, created_by)
values ('40000000-0000-4000-8000-0000000000e5', '40000000-0000-4000-8000-00000000000a', 'mx.csv', 'h',
        '40000000-0000-4000-8000-0000000000a4');
insert into public.mapping_templates (id, department_id, column_signature, mapping, created_by)
values ('40000000-0000-4000-8000-0000000000e6', '40000000-0000-4000-8000-00000000000a', 'sig-1', '{}',
        '40000000-0000-4000-8000-0000000000a4');
insert into public.policy_acceptances (user_id, policy, version)
values ('40000000-0000-4000-8000-0000000000a1', 'terms', '1.0.0');
insert into public.consents (user_id, version, analytics)
values ('40000000-0000-4000-8000-0000000000a1', '1.0.0', false);
insert into public.admin_actions (id, department_id, actor_id, action, target_user_id)
values ('40000000-0000-4000-8000-0000000000e9', '40000000-0000-4000-8000-00000000000a',
        '40000000-0000-4000-8000-0000000000a3', 'mfa_reset', '40000000-0000-4000-8000-0000000000a1');
insert into public.agent_calls (agent, model, prompt_version, input_hash, status)
values ('briefing', 'mx/model', 'v1', repeat('a', 64), 'ok');
insert into public.agent_cache (key, agent, value)
values (repeat('b', 64), 'briefing', '{"text": "mx"}');
insert into public.translations_cache (key, target_locale, translated, model, prompt_version)
values (repeat('9', 64), 'es', 'mx', 'mx/model', 'v1');
insert into public.alert_log (department_id, target_date, recipients, status)
values ('40000000-0000-4000-8000-00000000000a', '2026-11-10', 1, 'sent');
insert into public.model_monitoring (id, model_version, status)
values ('40000000-0000-4000-8000-0000000000d7', 'mx-20261026-0000-abc1234', 'ok');
insert into public.notifications (id, user_id, department_id, type, payload)
values ('40000000-0000-4000-8000-0000000000d8', '40000000-0000-4000-8000-0000000000a1',
        '40000000-0000-4000-8000-00000000000a', 'high_overtime', '{}');
insert into public.notification_prefs (user_id, email_alerts)
values ('40000000-0000-4000-8000-0000000000a1', true);

-- ---------------------------------------------------------------------------
-- Actors and rules
-- ---------------------------------------------------------------------------
create temp table actors (actor text primary key, claims text, db_role text);
insert into actors values
  ('tech_a', '{"sub":"40000000-0000-4000-8000-0000000000a1","role":"authenticated","aal":"aal2"}', 'authenticated'),
  ('sup_a', '{"sub":"40000000-0000-4000-8000-0000000000a2","role":"authenticated","aal":"aal2"}', 'authenticated'),
  ('admin_a', '{"sub":"40000000-0000-4000-8000-0000000000a3","role":"authenticated","aal":"aal2"}', 'authenticated'),
  ('steward_a', '{"sub":"40000000-0000-4000-8000-0000000000a4","role":"authenticated","aal":"aal2"}', 'authenticated'),
  ('platform', '{"sub":"40000000-0000-4000-8000-0000000000a5","role":"authenticated","aal":"aal2"}', 'authenticated'),
  ('aal1_a', '{"sub":"40000000-0000-4000-8000-0000000000a6","role":"authenticated","aal":"aal1"}', 'authenticated'),
  ('tech_b', '{"sub":"40000000-0000-4000-8000-0000000000b1","role":"authenticated","aal":"aal2"}', 'authenticated'),
  ('anon', '{"role":"anon"}', 'anon');

-- stmt returns the number of department-A target rows the actor could read or change.
create temp table rules (tbl text, op text, stmt text, allowed text[]);
insert into rules values
  -- organizations: visible through a department you belong to; platform admin manages
  ('organizations', 'select', $q$select count(*) from public.organizations where id = '40000000-0000-4000-8000-000000000001'$q$,
   array['tech_a','sup_a','admin_a','steward_a','platform']),
  ('organizations', 'insert', $q$with t as (insert into public.organizations (name) values ('mx-new') returning 1) select count(*) from t$q$,
   array['platform']),
  ('organizations', 'update', $q$with t as (update public.organizations set name = 'mx-upd' where id = '40000000-0000-4000-8000-000000000001' returning 1) select count(*) from t$q$,
   array['platform']),
  ('organizations', 'delete', $q$with t as (delete from public.organizations where id = '40000000-0000-4000-8000-000000000001' returning 1) select count(*) from t$q$,
   array['platform']),
  -- facilities
  ('facilities', 'select', $q$select count(*) from public.facilities where id = '40000000-0000-4000-8000-000000000002'$q$,
   array['tech_a','sup_a','admin_a','steward_a','platform']),
  ('facilities', 'insert', $q$with t as (insert into public.facilities (organization_id, name) values ('40000000-0000-4000-8000-000000000001', 'mx-new') returning 1) select count(*) from t$q$,
   array['platform']),
  ('facilities', 'update', $q$with t as (update public.facilities set name = 'mx-upd' where id = '40000000-0000-4000-8000-000000000002' returning 1) select count(*) from t$q$,
   array['platform']),
  ('facilities', 'delete', $q$with t as (delete from public.facilities where id = '40000000-0000-4000-8000-000000000002' returning 1) select count(*) from t$q$,
   array['platform']),
  -- departments: members read; dept_admin edits settings; platform admin creates and deletes
  ('departments', 'select', $q$select count(*) from public.departments where id = '40000000-0000-4000-8000-00000000000a'$q$,
   array['tech_a','sup_a','admin_a','steward_a','platform']),
  ('departments', 'insert', $q$with t as (insert into public.departments (facility_id, name, slug) values ('40000000-0000-4000-8000-000000000002', 'mx-new', 'mx-new') returning 1) select count(*) from t$q$,
   array['platform']),
  ('departments', 'update', $q$with t as (update public.departments set name = 'mx-upd' where id = '40000000-0000-4000-8000-00000000000a' returning 1) select count(*) from t$q$,
   array['admin_a','platform']),
  ('departments', 'delete', $q$with t as (delete from public.departments where id = '40000000-0000-4000-8000-00000000000a' returning 1) select count(*) from t$q$,
   array['platform']),
  -- profiles: only your own row; rows are created by the auth trigger, never deleted by users
  ('profiles', 'select', $q$select count(*) from public.profiles where user_id = '40000000-0000-4000-8000-0000000000a1'$q$,
   array['tech_a']),
  ('profiles', 'insert', $q$with t as (insert into public.profiles (user_id) values ('40000000-0000-4000-8000-0000000000c1') returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('profiles', 'update', $q$with t as (update public.profiles set theme = 'dark' where user_id = '40000000-0000-4000-8000-0000000000a1' returning 1) select count(*) from t$q$,
   array['tech_a']),
  ('profiles', 'delete', $q$with t as (delete from public.profiles where user_id = '40000000-0000-4000-8000-0000000000a1' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- memberships: own rows readable; dept_admin and platform admin manage
  ('memberships', 'select', $q$select count(*) from public.memberships where user_id = '40000000-0000-4000-8000-0000000000a1' and department_id = '40000000-0000-4000-8000-00000000000a'$q$,
   array['tech_a','admin_a','platform']),
  ('memberships', 'insert', $q$with t as (insert into public.memberships (user_id, department_id, role) values ('40000000-0000-4000-8000-0000000000c1', '40000000-0000-4000-8000-00000000000a', 'technician') returning 1) select count(*) from t$q$,
   array['admin_a','platform']),
  ('memberships', 'update', $q$with t as (update public.memberships set role = 'supervisor' where user_id = '40000000-0000-4000-8000-0000000000a1' and department_id = '40000000-0000-4000-8000-00000000000a' returning 1) select count(*) from t$q$,
   array['admin_a','platform']),
  ('memberships', 'delete', $q$with t as (delete from public.memberships where user_id = '40000000-0000-4000-8000-0000000000a1' and department_id = '40000000-0000-4000-8000-00000000000a' returning 1) select count(*) from t$q$,
   array['admin_a','platform']),
  -- invites: dept_admin and platform admin; never deleted (revoked instead)
  ('invites', 'select', $q$select count(*) from public.invites where id = '40000000-0000-4000-8000-0000000000e1'$q$,
   array['admin_a','platform']),
  ('invites', 'insert', $q$with t as (insert into public.invites (email, department_id, role, invited_by) values ('mx-new@example.test', '40000000-0000-4000-8000-00000000000a', 'technician', (select auth.uid())) returning 1) select count(*) from t$q$,
   array['admin_a','platform']),
  ('invites', 'update', $q$with t as (update public.invites set revoked_at = now() where id = '40000000-0000-4000-8000-0000000000e1' returning 1) select count(*) from t$q$,
   array['admin_a','platform']),
  ('invites', 'delete', $q$with t as (delete from public.invites where id = '40000000-0000-4000-8000-0000000000e1' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- shift_plans: members read; supervisor and dept_admin write; no deletes
  ('shift_plans', 'select', $q$select count(*) from public.shift_plans where id = '40000000-0000-4000-8000-0000000000f1'$q$,
   array['tech_a','sup_a','admin_a','steward_a','platform']),
  ('shift_plans', 'insert', $q$with t as (insert into public.shift_plans (department_id, plan_date, regular_patients, morning_staff_present, source) values ('40000000-0000-4000-8000-00000000000a', '2026-11-03', 300, 3, 'real') returning 1) select count(*) from t$q$,
   array['sup_a','admin_a']),
  ('shift_plans', 'update', $q$with t as (update public.shift_plans set regular_patients = 310 where id = '40000000-0000-4000-8000-0000000000f1' returning 1) select count(*) from t$q$,
   array['sup_a','admin_a']),
  ('shift_plans', 'delete', $q$with t as (delete from public.shift_plans where id = '40000000-0000-4000-8000-0000000000f1' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- shift_actuals: technician and above file their own; edit rules by role and approval
  ('shift_actuals', 'select', $q$select count(*) from public.shift_actuals where id = '40000000-0000-4000-8000-0000000000f2'$q$,
   array['tech_a','sup_a','admin_a','steward_a','platform']),
  ('shift_actuals', 'insert', $q$with t as (insert into public.shift_actuals (department_id, shift_date, ot_labor_hours, source, created_by) values ('40000000-0000-4000-8000-00000000000a', '2026-11-03', 2.0, 'real', (select auth.uid())) returning 1) select count(*) from t$q$,
   array['tech_a','sup_a','admin_a']),
  ('shift_actuals', 'update', $q$with t as (update public.shift_actuals set ot_labor_hours = 3 where id = '40000000-0000-4000-8000-0000000000f2' returning 1) select count(*) from t$q$,
   array['tech_a','sup_a','admin_a']),
  ('shift_actuals', 'delete', $q$with t as (delete from public.shift_actuals where id = '40000000-0000-4000-8000-0000000000f2' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- datasets: members read; data_steward and dept_admin register; immutable afterwards
  ('datasets', 'select', $q$select count(*) from public.datasets where id = '40000000-0000-4000-8000-0000000000f3'$q$,
   array['tech_a','sup_a','admin_a','steward_a','platform']),
  ('datasets', 'insert', $q$with t as (insert into public.datasets (department_id, source, name, row_count, content_hash, created_by) values ('40000000-0000-4000-8000-00000000000a', 'simulated', 'mx-new', 1, 'h', (select auth.uid())) returning 1) select count(*) from t$q$,
   array['admin_a','steward_a']),
  ('datasets', 'update', $q$with t as (update public.datasets set name = 'mx-upd' where id = '40000000-0000-4000-8000-0000000000f3' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('datasets', 'delete', $q$with t as (delete from public.datasets where id = '40000000-0000-4000-8000-0000000000f3' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- audit_log: dept_admin and platform admin read; nobody writes, edits or deletes
  ('audit_log', 'select', $q$select count(*) from public.audit_log where department_id = '40000000-0000-4000-8000-00000000000a'$q$,
   array['admin_a','platform']),
  ('audit_log', 'insert', $q$with t as (insert into public.audit_log (action, entity) values ('insert', 'mx') returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('audit_log', 'update', $q$with t as (update public.audit_log set entity = 'mx' where department_id = '40000000-0000-4000-8000-00000000000a' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('audit_log', 'delete', $q$with t as (delete from public.audit_log where department_id = '40000000-0000-4000-8000-00000000000a' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- idempotency_keys: each aal2 user reads and writes only their own keys
  ('idempotency_keys', 'select', $q$select count(*) from public.idempotency_keys where user_id = '40000000-0000-4000-8000-0000000000a1' and key = 'mx-key-1'$q$,
   array['tech_a']),
  ('idempotency_keys', 'insert', $q$with t as (insert into public.idempotency_keys (user_id, key, method, path, body_hash, status, response) values ((select auth.uid()), 'mx-key-2', 'PUT', '/p', 'h', 200, '{}') returning 1) select count(*) from t$q$,
   array['tech_a','sup_a','admin_a','steward_a','platform','tech_b']),
  ('idempotency_keys', 'update', $q$with t as (update public.idempotency_keys set status = 201 where user_id = '40000000-0000-4000-8000-0000000000a1' and key = 'mx-key-1' returning 1) select count(*) from t$q$,
   array['tech_a']),
  ('idempotency_keys', 'delete', $q$with t as (delete from public.idempotency_keys where user_id = '40000000-0000-4000-8000-0000000000a1' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- model_versions (SG-14): global; supervisor and above in any department read; no direct writes
  ('model_versions', 'select', $q$select count(*) from public.model_versions where id = '40000000-0000-4000-8000-0000000000d1'$q$,
   array['sup_a','admin_a','platform']),
  ('model_versions', 'insert', $q$with t as (insert into public.model_versions (version, feature_set, artifact_path, card, metrics, training_dataset_ids) values ('mx-new', 'full', 'p', '{}', '{}', '{}') returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('model_versions', 'update', $q$with t as (update public.model_versions set status = 'rejected' where id = '40000000-0000-4000-8000-0000000000d1' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('model_versions', 'delete', $q$with t as (delete from public.model_versions where id = '40000000-0000-4000-8000-0000000000d1' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- forecasts (SG-15): members read; supervisors and dept admins create their own; never edited
  ('forecasts', 'select', $q$select count(*) from public.forecasts where id = '40000000-0000-4000-8000-0000000000d3'$q$,
   array['tech_a','sup_a','admin_a','steward_a','platform']),
  ('forecasts', 'insert', $q$with t as (insert into public.forecasts (department_id, target_date, model_version, feature_set, trigger, created_by) values ('40000000-0000-4000-8000-00000000000a', '2026-11-03', 'v', 'full', 'manual', (select auth.uid())) returning 1) select count(*) from t$q$,
   array['sup_a','admin_a']),
  ('forecasts', 'update', $q$with t as (update public.forecasts set ot_p50 = 2.5 where id = '40000000-0000-4000-8000-0000000000d3' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('forecasts', 'delete', $q$with t as (delete from public.forecasts where id = '40000000-0000-4000-8000-0000000000d3' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('forecast_drivers', 'select', $q$select count(*) from public.forecast_drivers where forecast_id = '40000000-0000-4000-8000-0000000000d3'$q$,
   array['tech_a','sup_a','admin_a','steward_a','platform']),
  -- drivers can only be added to your own forecast (the fixture forecast belongs to sup_a)
  ('forecast_drivers', 'insert', $q$with t as (insert into public.forecast_drivers (forecast_id, rank, feature, contribution_hours, text_key, default_text) values ('40000000-0000-4000-8000-0000000000d3', 2, 'mf_cases', 0.5, 'k', 'x') returning 1) select count(*) from t$q$,
   array['sup_a']),
  ('forecast_drivers', 'update', $q$with t as (update public.forecast_drivers set default_text = 'y' where forecast_id = '40000000-0000-4000-8000-0000000000d3' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('forecast_drivers', 'delete', $q$with t as (delete from public.forecast_drivers where forecast_id = '40000000-0000-4000-8000-0000000000d3' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- scenarios (SG-19): members read; supervisors and dept admins run and apply; only the
  -- applied_* columns can change, and runs are never deleted
  ('scenarios', 'select', $q$select count(*) from public.scenarios where id = '40000000-0000-4000-8000-0000000000d5'$q$,
   array['tech_a','sup_a','admin_a','steward_a','platform']),
  ('scenarios', 'insert', $q$with t as (insert into public.scenarios (department_id, target_date, model_version, request, result, created_by) values ('40000000-0000-4000-8000-00000000000a', '2026-11-03', 'v', '{}', '{}', (select auth.uid())) returning 1) select count(*) from t$q$,
   array['sup_a','admin_a']),
  ('scenarios', 'update', $q$with t as (update public.scenarios set applied = true, applied_option_id = 'm+1', applied_at = now(), applied_by = (select auth.uid()) where id = '40000000-0000-4000-8000-0000000000d5' returning 1) select count(*) from t$q$,
   array['sup_a','admin_a']),
  ('scenarios', 'update result', $q$with t as (update public.scenarios set result = '{"options": [1]}' where id = '40000000-0000-4000-8000-0000000000d5' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('scenarios', 'delete', $q$with t as (delete from public.scenarios where id = '40000000-0000-4000-8000-0000000000d5' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- import_jobs (SG-21): data stewards and dept admins of the department; never deleted
  ('import_jobs', 'select', $q$select count(*) from public.import_jobs where id = '40000000-0000-4000-8000-0000000000e5'$q$,
   array['admin_a','steward_a']),
  ('import_jobs', 'insert', $q$with t as (insert into public.import_jobs (department_id, original_filename, content_hash, created_by) values ('40000000-0000-4000-8000-00000000000a', 'n.csv', 'h2', (select auth.uid())) returning 1) select count(*) from t$q$,
   array['admin_a','steward_a']),
  ('import_jobs', 'update', $q$with t as (update public.import_jobs set status = 'cancelled' where id = '40000000-0000-4000-8000-0000000000e5' returning 1) select count(*) from t$q$,
   array['admin_a','steward_a']),
  ('import_jobs', 'delete', $q$with t as (delete from public.import_jobs where id = '40000000-0000-4000-8000-0000000000e5' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- mapping_templates (SG-21): stewards and dept admins; only dept admins delete
  ('mapping_templates', 'select', $q$select count(*) from public.mapping_templates where id = '40000000-0000-4000-8000-0000000000e6'$q$,
   array['admin_a','steward_a']),
  ('mapping_templates', 'insert', $q$with t as (insert into public.mapping_templates (department_id, column_signature, mapping, created_by) values ('40000000-0000-4000-8000-00000000000a', 'sig-2', '{}', (select auth.uid())) returning 1) select count(*) from t$q$,
   array['admin_a','steward_a']),
  ('mapping_templates', 'update', $q$with t as (update public.mapping_templates set mapping = '{"a": null}' where id = '40000000-0000-4000-8000-0000000000e6' returning 1) select count(*) from t$q$,
   array['admin_a','steward_a']),
  ('mapping_templates', 'delete', $q$with t as (delete from public.mapping_templates where id = '40000000-0000-4000-8000-0000000000e6' returning 1) select count(*) from t$q$,
   array['admin_a']),
  -- commit_import (SG-24, ADR-0010): the security definer path for writing imported real rows.
  -- Stewards and dept admins of the job's department commit; only dept admins overwrite.
  -- agent_calls and agent_cache (SG-23): API service role only; no signed-in user or anon
  ('agent_calls', 'select', $q$select count(*) from public.agent_calls where model = 'mx/model'$q$,
   array[]::text[]),
  ('agent_calls', 'insert', $q$with t as (insert into public.agent_calls (agent, model, prompt_version, input_hash, status) values ('briefing', 'mx/new', 'v1', repeat('c', 64), 'ok') returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('agent_calls', 'update', $q$with t as (update public.agent_calls set status = 'x' where model = 'mx/model' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('agent_calls', 'delete', $q$with t as (delete from public.agent_calls where model = 'mx/model' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('agent_cache', 'select', $q$select count(*) from public.agent_cache where key = repeat('b', 64)$q$,
   array[]::text[]),
  ('agent_cache', 'insert', $q$with t as (insert into public.agent_cache (key, agent, value) values (repeat('d', 64), 'briefing', '{}') returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('agent_cache', 'update', $q$with t as (update public.agent_cache set value = '{}' where key = repeat('b', 64) returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('agent_cache', 'delete', $q$with t as (delete from public.agent_cache where key = repeat('b', 64) returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- translations_cache (SG-27): note translations; API service role only
  ('translations_cache', 'select', $q$select count(*) from public.translations_cache where key = repeat('9', 64)$q$,
   array[]::text[]),
  ('translations_cache', 'insert', $q$with t as (insert into public.translations_cache (key, target_locale, translated, model, prompt_version) values (repeat('8', 64), 'en', 'x', 'm', 'v1') returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('translations_cache', 'update', $q$with t as (update public.translations_cache set translated = 'y' where key = repeat('9', 64) returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('translations_cache', 'delete', $q$with t as (delete from public.translations_cache where key = repeat('9', 64) returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- model_monitoring (SG-33): global like model_versions; supervisor and above read; service role writes
  ('model_monitoring', 'select', $q$select count(*) from public.model_monitoring where id = '40000000-0000-4000-8000-0000000000d7'$q$,
   array['sup_a','admin_a','platform']),
  ('model_monitoring', 'insert', $q$with t as (insert into public.model_monitoring (model_version, status) values ('mx-new', 'ok') returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('model_monitoring', 'update', $q$with t as (update public.model_monitoring set status = 'drift' where id = '40000000-0000-4000-8000-0000000000d7' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('model_monitoring', 'delete', $q$with t as (delete from public.model_monitoring where id = '40000000-0000-4000-8000-0000000000d7' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- notifications (SG-32): own rows only; users only mark them read; triggers and the API write
  ('notifications', 'select', $q$select count(*) from public.notifications where id = '40000000-0000-4000-8000-0000000000d8'$q$,
   array['tech_a']),
  ('notifications', 'insert', $q$with t as (insert into public.notifications (user_id, type) values ((select auth.uid()), 'high_overtime') returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('notifications', 'update', $q$with t as (update public.notifications set read_at = now() where id = '40000000-0000-4000-8000-0000000000d8' returning 1) select count(*) from t$q$,
   array['tech_a']),
  ('notifications', 'delete', $q$with t as (delete from public.notifications where id = '40000000-0000-4000-8000-0000000000d8' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- notification_prefs (SG-32): own row only. tech_a already has one, so its insert conflicts.
  ('notification_prefs', 'select', $q$select count(*) from public.notification_prefs where user_id = '40000000-0000-4000-8000-0000000000a1'$q$,
   array['tech_a']),
  ('notification_prefs', 'insert', $q$with t as (insert into public.notification_prefs (user_id, email_alerts) values ((select auth.uid()), false) returning 1) select count(*) from t$q$,
   array['sup_a','admin_a','steward_a','platform','tech_b']),
  ('notification_prefs', 'update', $q$with t as (update public.notification_prefs set email_alerts = false where user_id = '40000000-0000-4000-8000-0000000000a1' returning 1) select count(*) from t$q$,
   array['tech_a']),
  ('notification_prefs', 'delete', $q$with t as (delete from public.notification_prefs where user_id = '40000000-0000-4000-8000-0000000000a1' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- alert_log (SG-30): nightly alert de-duplication; API service role only
  ('alert_log', 'select', $q$select count(*) from public.alert_log where target_date = '2026-11-10'$q$,
   array[]::text[]),
  ('alert_log', 'insert', $q$with t as (insert into public.alert_log (department_id, target_date) values ('40000000-0000-4000-8000-00000000000a', '2026-11-11') returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('alert_log', 'update', $q$with t as (update public.alert_log set status = 'failed' where target_date = '2026-11-10' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('alert_log', 'delete', $q$with t as (delete from public.alert_log where target_date = '2026-11-10' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- policy_acceptances (SG-25): own rows only; never edited or removed
  ('policy_acceptances', 'select', $q$select count(*) from public.policy_acceptances where user_id = '40000000-0000-4000-8000-0000000000a1'$q$,
   array['tech_a']),
  ('policy_acceptances', 'insert', $q$with t as (insert into public.policy_acceptances (user_id, policy, version) values ((select auth.uid()), 'privacy', '1.0.0') returning 1) select count(*) from t$q$,
   array['tech_a','sup_a','admin_a','steward_a','platform','tech_b']),
  ('policy_acceptances', 'update', $q$with t as (update public.policy_acceptances set version = '1.0.1' where user_id = '40000000-0000-4000-8000-0000000000a1' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('policy_acceptances', 'delete', $q$with t as (delete from public.policy_acceptances where user_id = '40000000-0000-4000-8000-0000000000a1' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- consents (SG-25): API service role only
  ('consents', 'select', $q$select count(*) from public.consents where user_id = '40000000-0000-4000-8000-0000000000a1'$q$,
   array[]::text[]),
  ('consents', 'insert', $q$with t as (insert into public.consents (anon_id, version) values ('mx-anon-123', '1.0.0') returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('consents', 'update', $q$with t as (update public.consents set analytics = true where user_id = '40000000-0000-4000-8000-0000000000a1' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('consents', 'delete', $q$with t as (delete from public.consents where user_id = '40000000-0000-4000-8000-0000000000a1' returning 1) select count(*) from t$q$,
   array[]::text[]),
  -- admin_actions (SG-25): dept admins and platform admins; the actor is the caller; append-only
  ('admin_actions', 'select', $q$select count(*) from public.admin_actions where id = '40000000-0000-4000-8000-0000000000e9'$q$,
   array['admin_a','platform']),
  ('admin_actions', 'insert', $q$with t as (insert into public.admin_actions (department_id, actor_id, action) values ('40000000-0000-4000-8000-00000000000a', (select auth.uid()), 'audit_export') returning 1) select count(*) from t$q$,
   array['admin_a','platform']),
  ('admin_actions', 'update', $q$with t as (update public.admin_actions set detail = '{"x": 1}' where id = '40000000-0000-4000-8000-0000000000e9' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('admin_actions', 'delete', $q$with t as (delete from public.admin_actions where id = '40000000-0000-4000-8000-0000000000e9' returning 1) select count(*) from t$q$,
   array[]::text[]),
  ('fn commit_import', 'execute', $q$select (public.commit_import('40000000-0000-4000-8000-0000000000e5', '[{"plan_date": "2026-11-12", "regular_patients": 300, "morning_staff_present": 3}]', '[]') ->> 'plans')::int$q$,
   array['admin_a','steward_a']),
  ('fn commit_import', 'execute overwrite', $q$select (public.commit_import('40000000-0000-4000-8000-0000000000e5', '[{"plan_date": "2026-11-02", "regular_patients": 310, "morning_staff_present": 3}]', '[]', true) ->> 'plans')::int$q$,
   array['admin_a']);

create temp table matrix as
select r.tbl, r.op, a.actor, r.stmt, a.claims, a.db_role, a.actor = any (r.allowed) as expected
from rules r cross join actors a;

-- Run one statement as an actor. The block always raises, so its effects (and the role
-- switch) roll back; the row count travels out in the error message.
create function pg_temp.sgt_try(stmt text, claims text, db_role text)
returns boolean
language plpgsql
as $fn$
declare
  n integer;
begin
  begin
    perform set_config('request.jwt.claims', claims, true);
    execute format('set local role %I', db_role);
    execute stmt into n;
    raise exception using errcode = 'P0001', message = 'SGT:' || coalesce(n, 0);
  exception
    when sqlstate 'P0001' then
      if sqlerrm like 'SGT:%' then
        return substr(sqlerrm, 5)::integer > 0;
      end if;
      return false;
    when others then
      return false;
  end;
end;
$fn$;

-- Audited tables, for the exactly-one-audit-row checks below.
create temp table audited (tbl text, ins text, upd text, del text);
insert into audited values
  ('memberships',
   $q$insert into public.memberships (user_id, department_id, role) values ('40000000-0000-4000-8000-0000000000c1', '40000000-0000-4000-8000-00000000000a', 'supervisor')$q$,
   $q$update public.memberships set role = 'technician' where user_id = '40000000-0000-4000-8000-0000000000c1' and role = 'supervisor'$q$,
   $q$delete from public.memberships where user_id = '40000000-0000-4000-8000-0000000000c1'$q$),
  ('invites',
   $q$insert into public.invites (id, email, department_id, role, invited_by) values ('40000000-0000-4000-8000-0000000000e2', 'mx-audit@example.test', '40000000-0000-4000-8000-00000000000a', 'technician', '40000000-0000-4000-8000-0000000000a3')$q$,
   $q$update public.invites set revoked_at = now() where id = '40000000-0000-4000-8000-0000000000e2'$q$,
   $q$delete from public.invites where id = '40000000-0000-4000-8000-0000000000e2'$q$),
  ('departments',
   $q$insert into public.departments (id, facility_id, name, slug) values ('40000000-0000-4000-8000-00000000000c', '40000000-0000-4000-8000-000000000002', 'Dept C', 'mx-dept-c')$q$,
   $q$update public.departments set name = 'Dept C2' where id = '40000000-0000-4000-8000-00000000000c'$q$,
   $q$delete from public.departments where id = '40000000-0000-4000-8000-00000000000c'$q$),
  ('datasets',
   $q$insert into public.datasets (id, department_id, source, name, row_count, content_hash) values ('40000000-0000-4000-8000-0000000000f4', '40000000-0000-4000-8000-00000000000a', 'simulated', 'mx2', 1, 'h')$q$,
   $q$update public.datasets set name = 'mx3' where id = '40000000-0000-4000-8000-0000000000f4'$q$,
   $q$delete from public.datasets where id = '40000000-0000-4000-8000-0000000000f4'$q$),
  ('shift_plans',
   $q$insert into public.shift_plans (id, department_id, plan_date, regular_patients, morning_staff_present, source) values ('40000000-0000-4000-8000-0000000000f5', '40000000-0000-4000-8000-00000000000a', '2026-11-04', 300, 3, 'real')$q$,
   $q$update public.shift_plans set regular_patients = 301 where id = '40000000-0000-4000-8000-0000000000f5'$q$,
   $q$delete from public.shift_plans where id = '40000000-0000-4000-8000-0000000000f5'$q$),
  ('shift_actuals',
   $q$insert into public.shift_actuals (id, department_id, shift_date, ot_labor_hours, source) values ('40000000-0000-4000-8000-0000000000f6', '40000000-0000-4000-8000-00000000000a', '2026-11-04', 1, 'real')$q$,
   $q$update public.shift_actuals set ot_labor_hours = 2 where id = '40000000-0000-4000-8000-0000000000f6'$q$,
   $q$delete from public.shift_actuals where id = '40000000-0000-4000-8000-0000000000f6'$q$),
  ('model_versions',
   $q$insert into public.model_versions (id, version, feature_set, artifact_path, card, metrics, training_dataset_ids) values ('40000000-0000-4000-8000-0000000000d2', 'mx-audit', 'core', 'p', '{}', '{}', '{}')$q$,
   $q$update public.model_versions set status = 'rejected' where id = '40000000-0000-4000-8000-0000000000d2'$q$,
   $q$delete from public.model_versions where id = '40000000-0000-4000-8000-0000000000d2'$q$),
  ('forecasts',
   $q$insert into public.forecasts (id, department_id, target_date, model_version, feature_set, trigger) values ('40000000-0000-4000-8000-0000000000d4', '40000000-0000-4000-8000-00000000000a', '2026-11-05', 'v', 'full', 'manual')$q$,
   $q$update public.forecasts set ot_p50 = 1 where id = '40000000-0000-4000-8000-0000000000d4'$q$,
   $q$delete from public.forecasts where id = '40000000-0000-4000-8000-0000000000d4'$q$),
  ('scenarios',
   $q$insert into public.scenarios (id, department_id, target_date, model_version, request, result) values ('40000000-0000-4000-8000-0000000000d6', '40000000-0000-4000-8000-00000000000a', '2026-11-05', 'v', '{}', '{}')$q$,
   $q$update public.scenarios set applied = true, applied_option_id = 'm+1' where id = '40000000-0000-4000-8000-0000000000d6'$q$,
   $q$delete from public.scenarios where id = '40000000-0000-4000-8000-0000000000d6'$q$),
  ('import_jobs',
   $q$insert into public.import_jobs (id, department_id, original_filename, content_hash) values ('40000000-0000-4000-8000-0000000000e7', '40000000-0000-4000-8000-00000000000a', 'a.csv', 'h3')$q$,
   $q$update public.import_jobs set status = 'parsed' where id = '40000000-0000-4000-8000-0000000000e7'$q$,
   $q$delete from public.import_jobs where id = '40000000-0000-4000-8000-0000000000e7'$q$),
  ('mapping_templates',
   $q$insert into public.mapping_templates (id, department_id, column_signature, mapping) values ('40000000-0000-4000-8000-0000000000e8', '40000000-0000-4000-8000-00000000000a', 'sig-3', '{}')$q$,
   $q$update public.mapping_templates set mapping = '{"b": null}' where id = '40000000-0000-4000-8000-0000000000e8'$q$,
   $q$delete from public.mapping_templates where id = '40000000-0000-4000-8000-0000000000e8'$q$);

-- One audit row per change, with the right before/after shape.
create function pg_temp.sgt_audit_delta(stmt text, tbl text, act text)
returns text
language plpgsql
as $fn$
declare
  before_n integer;
  after_n integer;
  shape_ok boolean;
begin
  select count(*) into before_n from public.audit_log where entity = tbl and action = act;
  execute stmt;
  select count(*) into after_n from public.audit_log where entity = tbl and action = act;
  select case act
           when 'insert' then before is null and after is not null
           when 'update' then before is not null and after is not null and before <> after
           else before is not null and after is null
         end
    into shape_ok
  from public.audit_log where entity = tbl and action = act order by id desc limit 1;
  return (after_n - before_n)::text || ':' || coalesce(shape_ok, false)::text;
end;
$fn$;

-- Tables that must appear in the matrix: every table in public.
create temp table covered as select distinct tbl from rules;

select plan(
  (select count(*)::integer from matrix)
  + (select count(*)::integer from audited) * 3
  + 5
);

select is(pg_temp.sgt_try(stmt, claims, db_role), expected,
          format('%s %s by %s should be %s', tbl, op, actor, case when expected then 'allowed' else 'denied' end))
from matrix
order by tbl, op, actor;

select is(pg_temp.sgt_audit_delta(ins, tbl, 'insert'), '1:true', tbl || ' insert writes one audit row')
from audited order by tbl;
select is(pg_temp.sgt_audit_delta(upd, tbl, 'update'), '1:true', tbl || ' update writes one audit row')
from audited order by tbl;
select is(pg_temp.sgt_audit_delta(del, tbl, 'delete'), '1:true', tbl || ' delete writes one audit row')
from audited order by tbl;

-- Coverage and helpers
select is(
  (select array_agg(c.relname::text order by c.relname)
   from pg_class c join pg_namespace n on n.oid = c.relnamespace
   where n.nspname = 'public' and c.relkind = 'r'
     and c.relname::text not in (select tbl from covered)),
  null::text[],
  'every table in public is covered by the RLS matrix'
);
select is(
  (select count(*)::integer from pg_class c join pg_namespace n on n.oid = c.relnamespace
   where n.nspname = 'public' and c.relkind = 'r' and not c.relrowsecurity),
  0, 'RLS is enabled on every public table'
);
select is(
  (select count(*)::integer from pg_proc p join pg_namespace n on n.oid = p.pronamespace
   where n.nspname = 'public' and p.prosecdef
     and not coalesce(p.proconfig @> array['search_path=""'], false)),
  0, 'every security definer function has an empty search_path'
);
select is(
  (select count(*)::integer from pg_proc p join pg_namespace n on n.oid = p.pronamespace
   where n.nspname = 'public' and p.prosecdef and has_function_privilege('anon', p.oid, 'execute')),
  0, 'anon cannot execute any security definer function'
);
select throws_ok($$update public.audit_log set entity = 'mx'$$, '42501', null,
  'audit rows cannot be updated even by the table owner');

select * from finish();
rollback;
