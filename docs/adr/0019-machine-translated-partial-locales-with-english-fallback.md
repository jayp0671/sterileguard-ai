# 0019. Machine-translated partial locales with English fallback

- Status: accepted (Jay, 2026-12-06, docs/adr/REVIEW.md)
- Date: 2026-12-04
- Deciders: coding agent (Sprint 7); Jay to confirm
- Ticket: SG-32 Part A

## Context and problem statement

SG-32 adds 12 languages (pt, ht, fr, zh-CN, hi, gu, tl, vi, ko, ar, pl, ru) as machine drafts.
The UI has about 1,000 English messages. The planned translator is NIM through
`sg i18n translate`, and `NIM_API_KEY` is not set anywhere yet (Jay's step). Until SG-32,
`sg i18n check` failed when any locale missed a key, so a language could only ship complete.

## Considered options

1. Wait for the NIM key and ship all 12 languages complete in one go.
2. Ship each language as a partial draft: the coding agent translates the app chrome (navigation,
   shell, footer, common words, burden labels) for all 12, plus the forecast and plan screens in
   Arabic for the right-to-left check. Missing keys show in English through the existing
   `withFallback`. The file says so in `_meta.partial: true`; `check` reports its coverage
   instead of failing, and still fails on stale keys and placeholder mismatches.
3. Ship the languages with English copies of every key.

## Decision outcome

Chosen option 2. Every language is usable for navigation today, Arabic exercises the RTL
layout on real screens, and one command (`uv run sg i18n translate --all`) completes every
file once the key exists. Complete files (English, Spanish) keep the strict rule. `merge_translations`
removes `partial` when a file covers every key, so the strict rule returns per language.
Option 3 would hide untranslated text from the coverage report and from translators.

### Consequences

- Good: no fake translations; coverage is visible in `sg i18n check` output and CI logs.
- Good: the switcher labels every non-reviewed language "Machine translated", with a note that
  drafts may contain mistakes and untranslated text shows in English.
- Bad: a partial language mixes two languages on one screen until the NIM run.
- Bad: no language other than English is reviewed by a speaker (Spanish review is still Jay's
  open item); none of these drafts are claimed reviewed.
- AI briefing and the shift-note translate endpoint stay English and Spanish: other locales get the
  English briefing (`briefingLocale`); extending them needs a `translations_cache` migration.

## Links

- Plan section: §6.4 (languages)
- ADR-0014 (locale resolution), ADR-0017 (Spanish text in the PHI guard)

## Update 2026-12-06: only English and Spanish are offered

Jay decided on Dec 6 to switch off the 12 partial languages for the Dec 10 demo. A count on main
showed each covers 79 of 1,055 keys (Arabic 215), so they showed mostly English. NIM was too
slow that day to translate the rest (i18n.yml timed out).

- `ENABLED_LOCALES = ["en", "es"]` in `apps/web/src/i18n/config.ts`. The switcher, cookie,
  profile and Accept-Language resolution only accept those two. Anything else resolves to English.
- The 12 message files stay in the repo and `sg i18n translate` still fills them. To bring a
  language back, add it to `ENABLED_LOCALES` once its file is complete.
- Spanish stays a machine-translated draft. The human review was dropped on Dec 6 (Jay).
- Legal pages that mention "12 other languages" (accessibility, ai-transparency) need Jay's
  wording change (hard rule 7). The proposed wording is in the PR.
