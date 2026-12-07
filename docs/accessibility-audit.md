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

No keyboard traps.

## Screen-reader pass (2026-12-06, Chrome, staging, coding agent for Jay)

This is not a run with NVDA. The agent read what a screen reader reads: the accessibility tree
(Playwright `ariaSnapshot`), live regions, page titles and focus after actions, on Forecast,
Plan tomorrow, Scenarios (supervisor) and Log a shift (technician).
The script is `apps/web/e2e/_bugbash/sr.spec.ts`, which is not committed.

| Check | Result |
| --- | --- |
| Landmarks: banner, `navigation "Main"`, main, `contentinfo`, `navigation "Legal"` | Present on all four pages |
| One `h1` per page that names it | Pass ("Tomorrow, Monday, December 7", "Plan tomorrow", "What if, ...", "What happened today") |
| Buttons, links and fields without an accessible name | None found |
| Scenario steppers | Each is a named group with "One fewer/One more: <row>" buttons and a `status` that reads the new count |
| Scenario result | Polite live region; reads the estimate, range and burden after each change |
| Step list in Log a shift | `list "Steps"`, current step marked `aria-current="step"` |
| **Page title** | **Fixed.** Every app page was titled "SterileGuard AI", so a screen reader announced the same title on every navigation (WCAG 2.4.2). The shell now sets "<page> · SterileGuard AI" from the active nav item. |
| **Focus after Next/Back in Log a shift** | **Fixed.** Focus fell to `body` when the step changed, so a screen reader user lost their place (WCAG 2.4.3). Focus now moves to a hidden heading "Step 2: Overtime" (unit test in `shift-form.test.tsx`). |

A person with NVDA or VoiceOver should still confirm the speech output. That check is optional
for the Dec 10 demo.

## Not yet covered

- Lighthouse on Forecast, Plan, Scenarios and Log a shift needs a signed-in session (shared
  demo users, `ops/runbooks/demo.md`).
- Manual passes (Carlos): the `design:accessibility-review` skill on the five pages, and a
  real NVDA or VoiceOver listen to confirm the pass above. Record the date, browser, assistive
  tech and issues here, then propose the statement update.
