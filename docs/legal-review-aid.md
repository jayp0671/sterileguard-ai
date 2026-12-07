# Legal and Spanish review aid (SG-25, SG-27)

Prepared by the coding agent on 2026-12-06 for the human reviewers. It changes no legal text
(AGENTS.md rule 7): it lists what each draft claims, what the code does today, and what a
person must decide. Drafts live in `apps/web/src/content/legal/en/` (version 1.0.0, effective
2026-11-23, every file marked "draft, needs human review"). Raising a version makes every user
accept again at next sign-in (Terms, "Changes").

How to use: tick each box after checking. Rows marked **Mismatch** are places where the text and
the code disagree today; the reviewer decides whether the text or the code changes (code changes
go through a ticket; text changes need the reviewer's sign-off).

## Decisions (Jay, 2026-12-06)

- Cookies: the three missing rows are added (language cookie, sidebar, offline storage).
- Retention: the code changes, not the text: migration 0020 purges `agent_calls` after 1 year
  and `consents` after 2 years, and drafts fall back to 90 days.
- Translations are no longer "planned" (AI transparency, accessibility).
- Subprocessors: NVIDIA NIM is "In use"; email stays "Not in use".
- Employee notice: technicians and supervisors log; supervisors approve.
- Contact stays GitHub issues. Version stays 1.0.0 (no forced re-acceptance).
- New Jersey "45 days": matches the New Jersey Data Privacy Act as summarized by several law
  firms (45 days, one 45-day extension with notice). Text unchanged.
- Languages (later on Dec 6): only English and Spanish are offered (ADR-0019 update). The
  accessibility and AI transparency pages no longer mention 12 other languages. The Spanish
  review is dropped, so AI transparency says no Spanish speaker has reviewed the Spanish screens.
- Open: Turnstile status, OAuth rows, privacy additions (language, notifications), and the
  licenses page refresh.

## Across all drafts

- [ ] "Academic prototype" and "HIPAA-style safeguards" wording kept; no page claims HIPAA
      compliance (checked by the agent: none does; hipaa-notice says "not HIPAA compliant").
- [ ] Contact route is GitHub issues for privacy, deletion and accessibility. Decide whether a
      course or team email is better (an issue is public; the pages already say "no personal
      details in the issue").
- [ ] Effective dates (2026-11-23) and version 1.0.0: set the real date when approved.
- [ ] "Not legal advice" template banner (`trust.template`) stays on every page.

## privacy.md

- [ ] What we collect matches the app: email, optional display name, role, TOTP enrollment,
      daily counts, audit and request logs, cookie choice. Not listed: the **language choice**
      (`NEXT_LOCALE` cookie and the profile locale) and **notification preferences** (SG-32).
      Decide whether to add them.
- [ ] "Audit logs are kept 6 years": nothing deletes audit rows (append-only), so this is a
      minimum. Fine as written if "kept" means "at least".
- [ ] "Uploaded import files are deleted after they are committed, or within 24 hours":
      `purge_expired` (migration 0016) removes files older than 24 hours nightly. Check the
      "after they are committed" part with the imports owner.
- [ ] "New Jersey" privacy law rights and "45 days": a reviewer confirms the statute and period.
- [ ] Optional sign-in with Microsoft or Google (SG-32, off unless `NEXT_PUBLIC_OAUTH_PROVIDERS`
      is set) is not mentioned. Add a sentence if it is turned on for the demo.

## terms.md

- [ ] "Model estimate, not a guarantee" and "never makes staffing decisions" (AGENTS.md rule 8).
- [ ] Acceptable use forbids ranking or disciplining employees; matches employee-data-notice.
- [ ] "No warranty" and liability paragraph: a reviewer checks the wording (student project).
- [ ] "Accounts are by invitation only": true for password and OAuth sign-in (`is_invited()`,
      migration 0019).

## cookies.md

| Claim | Code today | |
| --- | --- | --- |
| `sb-<project>-auth-token`, session up to 12 hours | Supabase cookie; 12-hour limit enforced by the proxy | OK |
| `sg_session_started_at`, 12 hours | `route-guard.ts`; cleared on sign-out | OK |
| `sg_consent`, 12 months | `consent.ts`, `Max-Age` 365 days | OK |
| `theme`, `sg_anon_id`, `sg.department` in local storage | all present | OK |
| (not listed) `NEXT_LOCALE` cookie, 12 months | `i18n/config.ts`, `language-switcher.tsx` | **Mismatch: missing row** |
| (not listed) `sg.sidebar.collapsed` local storage | `app-shell.tsx` | **Mismatch: missing row** |
| (not listed) offline outbox in IndexedDB and service-worker caches (static files only, 30 days) | `offline-outbox.ts`, `sw/sw.ts` (SG-32) | **Mismatch: missing row** |
| PostHog only after "Accept analytics"; GPC counts as refusal | journey 7 checks zero PostHog requests | OK |

- [ ] Decide how to list the three missing items (all essential or preference storage, no
      tracking).

## data-retention.md

| Data | Draft says | Code today | |
| --- | --- | --- | --- |
| Audit log | 6 years | never deleted | OK as a minimum |
| Unsubmitted drafts | department setting, default 90 days | API and seed default 90; `purge_expired` falls back to **30** when a department has no setting | **Mismatch for departments created without settings** |
| Import files | within 24 hours | nightly purge, 24 hours | OK |
| AI usage records (hashes only) | 1 year | `agent_calls` (migration 0013): **no purge** | **Mismatch: not deleted** |
| Cookie consent records | 2 years | `consents` (migration 0014): **no purge** | **Mismatch: not deleted** |
| AI response cache | not listed | `agent_cache`, expires after 30 days, purged nightly | consider listing |
| Translation cache | not listed | `translations_cache`, purged nightly | consider listing |

- [ ] Decide: change the text, or add the missing purges in a new migration (never edit 0013,
      0014 or 0016). The agent did not change either; the nightly job needs the SG-30 secrets
      before any purge runs on staging.

## subprocessors.md

- [ ] NVIDIA NIM "in use when configured": NIM is configured on staging since #112. Change the
      status to "In use" if the reviewer agrees.
- [ ] Cloudflare Turnstile "in use when enabled": it renders on staging sign-in.
- [ ] Microsoft and Google (identity providers) are not listed; add them if OAuth is turned on.
- [ ] Email: nightly alerts send through SMTP once `SMTP_*` is set (SG-30). Name the provider
      Jay picks; today the row says "Not in use".
- [ ] "All providers are used on their free tiers. None has signed a Business Associate
      Agreement." Matches AGENTS.md rules 5 and 6.

## hipaa-notice.md

- [ ] Says "not HIPAA compliant", "no Business Associate Agreement exists". Keep.
- [ ] Safeguards list: invite-only, TOTP for every role (also after OAuth sign-in), 15-minute
      idle sign-out, 12-hour limit, append-only audit log, import checks, HTTPS. All present.
- [ ] "encryption at rest by the hosting providers": a reviewer confirms with Supabase's
      published docs.

## employee-data-notice.md

- [ ] "Supervisors log and approve the daily totals": technicians also log shifts; supervisors
      approve (journey 3). Decide whether to say "Technicians and supervisors log".

## ai-transparency.md

- [ ] Briefing guardrail: "missing 'Model estimate.'" matches `sg_agents/briefing.py` (English
      "Model estimate.", Spanish "Estimación del modelo.").
- [ ] Row "Translations (planned) - a language model drafts Spanish text": since SG-27 and SG-32
      the app has a `/v1/agents/translate` endpoint for notes and 12 machine-translated locales.
      **Mismatch: no longer planned**; the reviewer updates the row.
- [ ] Limitations: "trained on simulated days"; real-data checks are pending (SG-29). Still true.

## security.md

- [ ] Re-authentication for role changes, exports and model activation: `reauth-dialog.tsx` is
      used by admin views, shift history (export) and model performance. OK.
- [ ] "Secret scanning before every commit and in CI" (gitleaks), "dependency and code scanning
      on every pull request" (pip-audit, pnpm audit, CodeQL). OK.
- [ ] Response time "within 5 business days": the team confirms someone will answer.

## accessibility.md

- [ ] "51 checks in CI": `styles/tokens.test.ts` builds its checks from token pairs for light and
      dark; count them with `pnpm --filter @sg/web test tokens` before keeping the number.
- [ ] Known issue "Spanish is not available yet (planned)": **Mismatch**: Spanish shipped in
      SG-27 and 11 more machine-translated locales in SG-32.
- [ ] "A full screen reader audit has not been done yet": still true until Jay's screen-reader
      pass; update after it.
- [ ] Keyboard: the Dec 5 keyboard pass on Forecast, Plan, Scenarios and Log a shift was clean.

## licenses.md

- [ ] Generated by `sg compliance licenses`. It predates the Dec 5 upgrades (it lists `next`
      16.4.2; the app uses 16.5.0). Regenerate before release; no wording to review.

## Spanish review of `apps/web/src/messages/es.json`

`es.json` has all 1,055 keys of `en.json` plus a `_meta` block (`machine_translated: true`,
`reviewed: false`, per-key source hashes). ICU placeholders and plurals match English in every
key the agent checked. A Spanish speaker should read these first, because a wrong word here
changes a safety meaning:

- [ ] `common.modelEstimate`: "Estimación del modelo, no una garantía."
- [ ] `briefing.template` ends with "Estimación del modelo." (the guardrail requires this exact
      ending; changing it means changing `ENDINGS` in `sg_agents/briefing.py` in the same PR).
- [ ] `common.footer`, `status.note`, `auth.panelFootnote`: "Prototipo académico", "No apto para
      uso clínico", "Salvaguardas al estilo HIPAA".
- [ ] `trust.description`: "no cumple con HIPAA" (must stay a negative statement).
- [ ] `trust.template`: "No es asesoramiento legal."
- [ ] `policyGate.description`, `policyGate.agree` (the text users accept).
- [ ] PHI warnings: `shiftLog.notesWarning`, `imports.accepted`, `imports.description`,
      `imports.phi.*`, `translate.blocked`.
- [ ] Domain terms: "Central de Esterilización Dental", "horas extra", "carga" (burden),
      "personal por hora de entrada", "lavadora" (washer), "esterilizador".
- [ ] 19 strings are identical to English on purpose or by accident (for example
      `footer.legal`, `roles.supervisor`, `shiftHistory.real`, `model.sets.rmse`,
      `admin.audit.actor`): confirm each.
- [ ] When done: set `_meta.reviewed` to true in the same PR and record the reviewer in
      `docs/ai-usage-log.md`. Spanish legal pages are not translated; the app shows the English
      text with a banner (SG-27), which the reviewer should also confirm.
