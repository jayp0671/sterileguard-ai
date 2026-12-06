# Accessibility audit (SG-28 Part C)

Target: WCAG 2.2 AA (plan §6.5). Last run 2026-12-03 against a local production build of the
web app (Next.js 16.4.6). Results feed the accessibility statement (`/trust/accessibility`); that
page is legal text, so updating it waits for a human reviewer (hard rule 7).

## Automated checks

| Check | Where | Result |
| --- | --- | --- |
| axe (serious and critical fail), public pages: sign-in, magic link, reset password, Trust Center, privacy, HIPAA notice, accessibility statement, cookie preferences dialog | `e2e/journeys/08-accessibility.spec.ts`, every preview in `e2e.yml` | 8/8 clean (chromium, local) |
| axe, signed-in pages per role: Forecast, Plan, Scenarios, History, Log a shift, Imports, Model, Admin users, department, audit | same spec, per role storage state | waits on shared demo users |
| axe in jsdom on Forecast, Plan, Scenarios, Log a shift (color contrast excluded: no layout in jsdom) | `src/test/axe.ts`, page tests | 4/4 clean after one fix |
| Lighthouse (desktop): accessibility >= 0.95, performance >= 0.85, LCP < 2.5 s, CLS < 0.1 | `.github/workflows/a11y.yml`, `lighthouserc.json` | sign-in: a11y 1.00, perf 0.92, LCP 1.9 s, CLS 0.004; Trust Center: a11y 1.00, perf 1.00 |

## Fixed

- Briefing card loading skeleton had `aria-label` on a plain `div` (axe `aria-prohibited-attr`,
  serious). It now has `role="status"`, so screen readers announce "Loading the summary".

## Keyboard-only pass (2026-12-05, Chrome 159, staging, coding agent for Carlos)

Tab from the top of each page until focus returns to the first stop
(`apps/web/e2e/_bugbash/keyboard.spec.ts`, not committed):

| Page | Role | Stops | Result |
| --- | --- | ---: | --- |
| Forecast | supervisor | 30 | Skip link first; every stop has a visible focus ring; Recompute and Edit plan reachable |
| Plan tomorrow | supervisor | 64 | Same; native date field takes one Tab per segment (browser behaviour); Finalize plan reachable |
| Scenarios | supervisor | 34 | Same; Apply appears only once a scenario differs from the plan |
| Log a shift (step 1 of 4) | technician | 28 | Same; Next reachable |

No keyboard traps. The screen reader pass (NVDA or VoiceOver) still needs a person.

## Not yet covered

- Lighthouse on Forecast, Plan, Scenarios and Log a shift needs a signed-in session (shared
  demo users, `ops/runbooks/demo.md`).
- Manual passes (Carlos): the `design:accessibility-review` skill on the five pages and a
  screen reader pass (NVDA or VoiceOver) on Forecast, Plan and Log a
  shift. Record date, browser, assistive tech and issues here, then propose the statement update.
