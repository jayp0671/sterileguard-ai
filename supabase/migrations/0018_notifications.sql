-- SG-32 Part D: in-app notifications and per-user alert preferences (plan §6.5). The ticket
-- names this 0013_notifications.sql; 0013 is SG-23's agents migration and 0017 is the last one
-- merged, so this is 0018.
--
-- notifications: one row per person and event. Written only by triggers below and by the API's
-- nightly job (service role); a user reads their own rows and may set read_at, nothing else.
-- Payloads hold ids, dates and numbers only: no names, no free text, no patient data.
--
-- notification_prefs: one row per user. email_alerts turns the nightly overtime email off;
-- alert_threshold_override replaces the department's alert level for that user (hours, p50).

create table public.notifications (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  -- null for platform-wide events (a model candidate)
  department_id uuid references public.departments (id) on delete cascade,
  type text not null check (
    type in ('high_overtime', 'shift_awaiting_approval', 'import_committed', 'model_candidate')
  ),
  payload jsonb not null default '{}'::jsonb check (jsonb_typeof(payload) = 'object'),
  read_at timestamptz,
  created_at timestamptz not null default now()
);
comment on table public.notifications is
  'SG-32: in-app notifications. Own rows only; payloads carry ids, dates and numbers.';

create index notifications_user_created_idx on public.notifications (user_id, created_at desc);
create index notifications_user_unread_idx
  on public.notifications (user_id) where read_at is null;
create index notifications_department_idx on public.notifications (department_id);

alter table public.notifications enable row level security;
revoke all on public.notifications from anon;
revoke insert, update, delete, truncate on public.notifications from authenticated;
-- Marking as read is the only change a user makes.
grant update (read_at) on public.notifications to authenticated;

create policy notifications_select_own on public.notifications
for select to authenticated
using ((select public.is_aal2()) and user_id = (select auth.uid()));

create policy notifications_update_own on public.notifications
for update to authenticated
using ((select public.is_aal2()) and user_id = (select auth.uid()))
with check ((select public.is_aal2()) and user_id = (select auth.uid()));

create table public.notification_prefs (
  user_id uuid primary key references auth.users (id) on delete cascade,
  email_alerts boolean not null default true,
  alert_threshold_override numeric(5, 2)
    check (alert_threshold_override is null or alert_threshold_override between 0 and 100),
  updated_at timestamptz not null default now()
);
comment on table public.notification_prefs is
  'SG-32: per-user notification preferences. Own row only.';

alter table public.notification_prefs enable row level security;
revoke all on public.notification_prefs from anon;
revoke delete, truncate on public.notification_prefs from authenticated;

create policy notification_prefs_select_own on public.notification_prefs
for select to authenticated
using ((select public.is_aal2()) and user_id = (select auth.uid()));

create policy notification_prefs_insert_own on public.notification_prefs
for insert to authenticated
with check ((select public.is_aal2()) and user_id = (select auth.uid()));

create policy notification_prefs_update_own on public.notification_prefs
for update to authenticated
using ((select public.is_aal2()) and user_id = (select auth.uid()))
with check ((select public.is_aal2()) and user_id = (select auth.uid()));

-- ---------------------------------------------------------------------------
-- Fan-out: one row per member with any of the given roles in the department.
-- ---------------------------------------------------------------------------
create function public.notify_department(
  dept uuid, roles public.app_role[], kind text, body jsonb
)
returns integer
language sql
security definer
set search_path = ''
as $$
  with inserted as (
    insert into public.notifications (user_id, department_id, type, payload)
    select distinct m.user_id, dept, kind, body
    from public.memberships m
    where m.department_id = dept and m.role = any (roles)
    returning 1
  )
  select count(*)::integer from inserted;
$$;
revoke execute on function public.notify_department(uuid, public.app_role[], text, jsonb)
  from anon, authenticated, public;
grant execute on function public.notify_department(uuid, public.app_role[], text, jsonb)
  to service_role;

-- A shift log submitted for approval: the department's supervisors and admins.
create function public.notify_shift_submitted()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if new.status = 'submitted' and old.status is distinct from 'submitted' then
    perform public.notify_department(
      new.department_id,
      array['supervisor', 'dept_admin']::public.app_role[],
      'shift_awaiting_approval',
      jsonb_build_object('shift_id', new.id, 'shift_date', new.shift_date)
    );
  end if;
  return new;
end;
$$;
revoke execute on function public.notify_shift_submitted() from anon, authenticated, public;

create trigger shift_actuals_notify_submitted
after update of status on public.shift_actuals
for each row execute function public.notify_shift_submitted();

-- An import committed: the department's data stewards and admins.
create function public.notify_import_committed()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if new.status = 'committed' and old.status is distinct from 'committed' then
    perform public.notify_department(
      new.department_id,
      array['data_steward', 'dept_admin']::public.app_role[],
      'import_committed',
      jsonb_build_object('job_id', new.id)
    );
  end if;
  return new;
end;
$$;
revoke execute on function public.notify_import_committed() from anon, authenticated, public;

create trigger import_jobs_notify_committed
after update of status on public.import_jobs
for each row execute function public.notify_import_committed();

-- A new model candidate: platform admins (models are global, so no department).
create function public.notify_model_candidate()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if new.status = 'candidate' then
    insert into public.notifications (user_id, department_id, type, payload)
    select distinct m.user_id, null::uuid, 'model_candidate',
      jsonb_build_object('version', new.version, 'feature_set', new.feature_set)
    from public.memberships m
    where m.role = 'platform_admin';
  end if;
  return new;
end;
$$;
revoke execute on function public.notify_model_candidate() from anon, authenticated, public;

create trigger model_versions_notify_candidate
after insert on public.model_versions
for each row execute function public.notify_model_candidate();

-- ---------------------------------------------------------------------------
-- Alert recipients with their preferences (replaces 0015's alert_recipients for the API;
-- the old function stays for older API builds). No row in notification_prefs = defaults.
-- ---------------------------------------------------------------------------
create function public.alert_recipients_with_prefs(dept uuid)
returns table (
  user_id uuid, email text, locale text, email_alerts boolean, threshold_override numeric
)
language sql
stable
security definer
set search_path = ''
as $$
  select distinct on (m.user_id)
    m.user_id,
    u.email::text,
    coalesce(p.locale, 'en'),
    coalesce(np.email_alerts, true),
    np.alert_threshold_override
  from public.memberships m
  join auth.users u on u.id = m.user_id
  left join public.profiles p on p.user_id = m.user_id
  left join public.notification_prefs np on np.user_id = m.user_id
  where m.department_id = dept
    and m.role in ('supervisor', 'dept_admin')
    and u.deleted_at is null
  order by m.user_id;
$$;
revoke execute on function public.alert_recipients_with_prefs(uuid)
  from anon, authenticated, public;
grant execute on function public.alert_recipients_with_prefs(uuid) to service_role;
