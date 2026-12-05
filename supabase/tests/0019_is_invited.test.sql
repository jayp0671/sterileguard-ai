-- SG-32 Part C: is_invited() lets the OAuth callback keep sign-in invite-only at aal1.
begin;
create extension if not exists pgtap with schema extensions;

select plan(7);

select has_function('public', 'is_invited', array[]::text[], 'is_invited() exists');
select ok(
  not has_function_privilege('anon', 'public.is_invited()', 'execute'),
  'anon cannot call is_invited()'
);

insert into public.organizations (id, name) values ('e1900000-0000-4000-8000-000000000001', 'Inv Org');
insert into public.facilities (id, organization_id, name)
values ('e1900000-0000-4000-8000-000000000002', 'e1900000-0000-4000-8000-000000000001', 'Inv Fac');
insert into public.departments (id, facility_id, name, slug)
values ('e1900000-0000-4000-8000-00000000000a', 'e1900000-0000-4000-8000-000000000002', 'Inv Dept', 'inv-dept');
insert into auth.users (id, email, aud, role) values
  ('e1900000-0000-4000-8000-0000000000a1', 'inv-member@example.test', 'authenticated', 'authenticated'),
  ('e1900000-0000-4000-8000-0000000000a2', 'inv-pending@example.test', 'authenticated', 'authenticated'),
  ('e1900000-0000-4000-8000-0000000000a3', 'inv-stranger@example.test', 'authenticated', 'authenticated'),
  ('e1900000-0000-4000-8000-0000000000a4', 'inv-expired@example.test', 'authenticated', 'authenticated');
insert into public.memberships (user_id, department_id, role)
values ('e1900000-0000-4000-8000-0000000000a1', 'e1900000-0000-4000-8000-00000000000a', 'technician');
insert into public.invites (email, department_id, role, invited_by, expires_at) values
  ('INV-Pending@example.test', 'e1900000-0000-4000-8000-00000000000a', 'technician',
   'e1900000-0000-4000-8000-0000000000a1', now() + interval '1 day'),
  ('inv-expired@example.test', 'e1900000-0000-4000-8000-00000000000a', 'technician',
   'e1900000-0000-4000-8000-0000000000a1', now() - interval '1 day');

set local role authenticated;
set local request.jwt.claims = '{"sub":"e1900000-0000-4000-8000-0000000000a1","email":"inv-member@example.test","role":"authenticated","aal":"aal1"}';
select is(public.is_invited(), true, 'a member is invited, even at aal1');
set local request.jwt.claims = '{"sub":"e1900000-0000-4000-8000-0000000000a2","email":"inv-pending@example.test","role":"authenticated","aal":"aal1"}';
select is(public.is_invited(), true, 'an open invite counts (email case ignored)');
set local request.jwt.claims = '{"sub":"e1900000-0000-4000-8000-0000000000a3","email":"inv-stranger@example.test","role":"authenticated","aal":"aal1"}';
select is(public.is_invited(), false, 'someone without an invite is not');
set local request.jwt.claims = '{"sub":"e1900000-0000-4000-8000-0000000000a4","email":"inv-expired@example.test","role":"authenticated","aal":"aal1"}';
select is(public.is_invited(), false, 'an expired invite does not count');
set local request.jwt.claims = '{"role":"authenticated"}';
select is(public.is_invited(), false, 'no user, no invite');
reset role;

select * from finish();
rollback;
