# 0014. Locale from profile, cookie and Accept-Language, without a URL prefix

- Status: accepted (Jay, 2026-12-06, docs/adr/REVIEW.md)
- Date: 2026-12-04
- Deciders: Jay (reviewer needed)
- Ticket: SG-27

## Context and problem statement

SG-27 adds Spanish next to English. next-intl supports two setups: a locale segment in every URL
(`/es/app/plan`) or a locale read per request with no URL change. The app is behind sign-in, the
pages are not indexed, and the proxy, auth redirects, journeys and the Trust Center already use
fixed paths. The ticket asks for this order: the user's profile language, then a cookie, then the
browser's Accept-Language, then English.

## Considered options

1. `[locale]` segment in every route. Shareable language URLs and static pages per language, but
   every route, redirect, `next` parameter, test and doc link moves.
2. No URL prefix. `src/i18n/request.ts` reads the `NEXT_LOCALE` cookie and Accept-Language on
   each request; the client copies the profile's `locale` into the cookie after sign-in.

## Decision

Option 2.

- `i18n/config.ts` holds the locale list, native names and `resolveLocale` (cookie, then
  Accept-Language by q value, then `en`). The pseudo-locale `xx` is accepted outside production
  only, for overflow checks.
- The language picker (footer on public pages, account menu and Settings in the app) writes the
  cookie, updates `profiles.locale` when signed in (own-row RLS from 0001), then refreshes.
- `useLocaleFromProfile` adopts the profile language after sign-in when it differs from the cookie,
  so the profile wins on a new device.
- Missing Spanish keys fall back to English per key (`withFallback`), never to a raw key.
- `es.json` carries `_meta` (machine translated, not reviewed, source hashes). `sg i18n check`
  fails on missing or stale keys, ICU placeholder mismatches, and new hard-coded strings above
  the per-file baseline in `ops/i18n/literal-baseline.json`.

## Consequences

- Reading cookies in the request config makes every page render per request (the sign-in page
  and Trust Center are no longer prerendered). This also suits ADR-0013, whose nonce CSP needs
  per-request rendering. Cost: a little more server time on the free Vercel tier; Lighthouse on
  /sign-in is rechecked by the a11y workflow.
- Language is not in the URL, so a shared link opens in the reader's own language.
- Spanish text is a draft. Legal pages keep the English text as the version that prevails, and a
  Spanish speaker must review `es.json` before it is called final.
