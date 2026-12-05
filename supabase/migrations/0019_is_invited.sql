-- SG-32 Part C: Microsoft and Google sign-in stay invite-only.
--
-- After an OAuth sign-in the session is aal1, so the person cannot read memberships or invites
-- (both need aal2). The web callback asks this function whether the signed-in person has a
-- membership or an open invite for their email; if not, it signs them out with "Your account
-- hasn't been invited." It answers only about the caller and only true or false.
create function public.is_invited()
returns boolean
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  me uuid := (select auth.uid());
  my_email text := (select auth.email());
begin
  if me is null then
    return false;
  end if;
  return exists (select 1 from public.memberships m where m.user_id = me)
    or (my_email is not null and exists (
      select 1 from public.invites i
      where lower(i.email::text) = lower(my_email)
        and i.accepted_at is null
        and i.revoked_at is null
        and i.expires_at > now()
    ));
end;
$$;
revoke execute on function public.is_invited() from anon, public;
grant execute on function public.is_invited() to authenticated;
