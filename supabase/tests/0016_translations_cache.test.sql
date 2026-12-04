-- SG-27: translations_cache is for the API's service role only, its checks hold, and the
-- nightly purge removes expired rows.
begin;
create extension if not exists pgtap with schema extensions;

select plan(10);

select has_table('public', 'translations_cache', 'translations_cache exists');
select is(
  (select relrowsecurity from pg_class where oid = 'public.translations_cache'::regclass),
  true, 'RLS is enabled'
);
select is(
  (select count(*)::int from pg_policies where schemaname = 'public' and tablename = 'translations_cache'),
  0, 'no policy grants anything to users'
);

insert into public.translations_cache (key, target_locale, translated, model, prompt_version, expires_at) values
  (repeat('1', 64), 'es', 'Lavadora 2 fuera de servicio', 'm/x', 'v1', now() - interval '1 minute'),
  (repeat('2', 64), 'en', 'Washer 2 down', 'm/x', 'v1', now() + interval '1 day');

select throws_ok(
  $$insert into public.translations_cache (key, target_locale, translated, model, prompt_version)
    values ('not-a-hash', 'es', 'x', 'm', 'v1')$$,
  '23514', null, 'the key must be a sha256 hex digest'
);
select throws_ok(
  $$insert into public.translations_cache (key, target_locale, translated, model, prompt_version)
    values (repeat('3', 64), 'fr', 'x', 'm', 'v1')$$,
  '23514', null, 'only en and es targets'
);

create temp table purged as select public.purge_expired() as r;
select is((select (r ->> 'translations_cache')::int from purged), 1, 'expired translations removed');
select is((select count(*)::int from public.translations_cache), 1, 'the fresh translation stays');

set local role authenticated;
set local request.jwt.claims = '{"sub":"e0000000-0000-4000-8000-0000000000a1","role":"authenticated","aal":"aal2"}';
select throws_ok($$select count(*) from public.translations_cache$$, '42501', null,
                 'signed-in users cannot read translations_cache');
select throws_ok(
  $$insert into public.translations_cache (key, target_locale, translated, model, prompt_version)
    values (repeat('4', 64), 'es', 'x', 'm', 'v1')$$,
  '42501', null, 'signed-in users cannot write translations_cache'
);
reset role;

set local role anon;
select throws_ok($$select count(*) from public.translations_cache$$, '42501', null,
                 'anon cannot read translations_cache');
reset role;

select * from finish();
rollback;
