# 0020. Production launch: simulated demo department in prod, release branch, demo-safety freeze

- Status: accepted (Jay, 2026-12-06, docs/adr/REVIEW.md); demo runs on staging (update below)
- Date: 2026-12-05
- Deciders: coding agent (Sprint 8); Jay to confirm
- Ticket: SG-34

## Context and problem statement

SG-34 asks for a production release before the final presentation, which moved from Dec 4 to
**Dec 16, 2026**. Three things need a decision now:

1. **Demo data in prod.** The ticket asks for an ADR on whether prod hosts the demo department
   (`sg demo seed-demo --env prod --allow-prod-demo`). The team stayed on mock and simulated
   data (SG-29), so prod would otherwise be empty and graders would see a blank app.
2. **How prod is pinned.** Staging deploys every push to `main` (Vercel and Render). Prod must
   not move while the team rehearses and presents.
3. **The freeze.** The ticket's "code freeze Dec 1" was written for a Dec 4 presentation. Sprint 9
   (final report) still merges docs and README changes until Dec 11.

Every account step (creating the Supabase, Vercel and Render prod projects, keys) is Jay's; the
agent only writes code and runbooks.

## Considered options

Demo data:

1. Empty prod; demo only on staging.
2. Prod hosts the simulated demo tenancy (`sg db seed --env prod --allow-prod-demo`) and demo
   history (`sg demo seed-demo --env prod --allow-prod-demo`), all labelled simulated.

Pinning:

1. Prod deploys from `main` like staging.
2. Prod deploys from a `release` branch that only ever moves to a tagged commit.
3. Prod deploys by hand from a tag each time.

Freeze:

1. Freeze from Dec 6 (Sprint 8 close) to Dec 17.
2. Freeze code from Dec 12 to Dec 17, with only `release-fix` PRs, enforced by a check.

## Decision outcome

- **Demo data: option 2.** Prod hosts the demo department with simulated data only. No real
  rows exist anywhere (`sg release preflight` fails on any `source = 'real'` row), the dataset is
  labelled simulated in the UI, and demo users are the team's own plus-addressed inbox. This is
  what the ticket recommends: graders get a live, populated app.
- **Pinning: option 2.** A Vercel project `sterileguard-ai-prod` and a Render service
  `sterileguard-api-prod` both build from the `release` branch. `release` only moves by a
  fast-forward push of a tag's commit (`git push origin refs/tags/vX^{commit}:refs/heads/release`),
  and rollback is a forced push back to the previous tag plus the dashboards' instant rollback
  (`sg release rollback`).
- **Freeze: option 2.**
  - Dec 5 to 11: Sprint 8 fixes and Sprint 9 report work merge normally on green CI.
    `v1.0.0-rc.1` is tagged at Sprint 8 close, `v1.0.0` at Sprint 9 close after a green regression.
  - **Dec 12 00:00 to Dec 17 00:00 (New York): demo-safety freeze.** `freeze.yml` fails every PR
    that changes code unless it carries the `release-fix` label (P0 bugs only). Docs-only changes
    may still merge until Dec 14; nothing merges Dec 15 and 16.
  - No Dependabot majors, no CSP changes, no migrations, and no UI changes (which would
    also need new visual baselines) during the freeze. (The full CSP was enforced on Dec 5, before
    the freeze; see the ADR-0013 update. `CSP_MODE=report` stays available as a rollback.)
  - The presentation runs on prod if Jay launched it, otherwise on staging at `v1.0.0`; the
    other one is the fallback, with the recorded video as the last resort.

### Consequences

- Good: the live app is populated for graders without any real data; prod cannot change under
  the presenters; rollback is a branch push plus two dashboard clicks; the freeze is enforced by
  a check, not by memory.
- Good: free tiers only. Supabase free allows two active projects (staging and prod). Vercel
  Hobby allows more than one project. Render's free instance hours are shared by both services;
  both sleep when idle, so two services stay within the monthly allowance.
- Bad: prod and staging share the same migrations but separate data, so a demo reset must name
  the environment (`sg demo reset-demo --env prod --allow-prod-demo`).
- Bad: Render's free services sleep after 15 idle minutes on prod too: wake it before presenting
  (presentation checklist).
- Bad: the freeze blocks Dependabot security bumps for five days unless labelled `release-fix`.

## Update 2026-12-05: the demo runs on staging

Jay decided to keep the presentation on staging (`https://sterileguard-ai.vercel.app`) and not
launch production before Dec 16. Production (section 0-6 of `ops/runbooks/production-launch.md`)
stays documented but is not created; it needs Jay's own accounts. The freeze and the rc and
`v1.0.0` tags still apply, cut from staging. The fallback is the recorded video.

## Links

- Plan section: §17 (environments, release workflow)
- ops/runbooks/production-launch.md, docs/release/migration-plan.md, .env.production.example
- ADR-0007 (API on Render), ADR-0013 (CSP report-only), ADR-0016 (thresholds, real data pending)

## Update 2026-12-06: presentation moved to Dec 10

Jay: the final presentation moved from Dec 16 to **Dec 10, 2026**, with everything ready by Dec 9.
The freeze keeps its shape and shifts with the date:

- Dec 6 to 8: fixes merge normally on green CI. `v1.0.0` is tagged by the evening of Dec 8 after
  a green regression, and staging is verified and reset the same evening.
- **Dec 9 00:00 to Dec 11 00:00 (New York): demo-safety freeze.** `freeze.yml` fails every code PR
  without the `release-fix` label. Docs-only changes may merge on Dec 9; nothing merges on Dec 10.
- The other rules above (no Dependabot majors, CSP changes, migrations or UI changes during the
  freeze; demo on staging, recorded video as the last resort) are unchanged.

## Update 2026-12-07: freeze started early

Jay asked on the evening of Dec 7 to start the freeze once the last fix (the notification badge,
#151) merged. `freeze.yml` now starts at **Dec 7 23:15 New York time** instead of Dec 9 00:00; the
end (Dec 11 00:00) and the docs-only window (until Dec 10 00:00) are unchanged. After 23:15 a code
PR needs the `release-fix` label (P0 only).
