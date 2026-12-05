# Load tests (SG-31 Part B, plan §15.3)

k6 scripts live in `ops/load/`: `forecast.js` (GET next-day, POST compute once per four reads)
and `scenarios.js` (POST /v1/scenarios). Both ramp to 20 virtual users over 30 seconds and hold
for 2 minutes after warming the free Render instance. Thresholds: forecast p95 < 1 s, scenarios
p95 < 2 s, error rate < 1%. Agent endpoints are never called.

## Run

- GitHub (recommended, k6 is installed there): Actions, load, Run workflow. Choose the script, a
  target date that has a saved plan (for compute and scenarios), or tick "public" for the
  /health and /ready profile. The report is in the run summary and the `load-report-*` artifact.
- Locally (needs k6 or Docker): `uv run sg test load --script all --target-date 2026-12-08`.
  Reports go to `ops/reports/load/` (`<stamp>-load.md` and k6 summary JSON).

## Settings for the authenticated profile (Jay)

The scripts sign in as the demo supervisor and department admin (`sg demo seed-demo`, then
`sg demo e2e-secrets --apply`, ops/runbooks/demo.md). The workflow also needs:

```powershell
gh secret set SUPABASE_ANON_KEY_STAGING
```

```powershell
gh variable set SUPABASE_URL_STAGING --body https://hhmrrvgvrjyrwvrrolzv.supabase.co
```

Without these it runs the public profile only.

## Reading the result

Each user is paced under the API's per-user limits (120 reads a minute, 30 forecast computes or
scenarios a minute), so a 429 is a real error. The free tiers bound what "load" means here: one
Render free instance (0.1 CPU) and the Supabase free plan. The report lists these limits; use the
numbers to compare changes, not as capacity promises.

## Public mode and the per-IP limit

Every k6 virtual user shares the runner's IP, and the API allows one IP 120 requests a minute.
The first public run (2026-12-05, run 47474426136) ramped to 20 users and got 76% 429s: it
measured the limiter, not the API. Latency was still fine (p95 495 ms). Public mode now sends a
steady 100 requests a minute (k6 `constant-arrival-rate`), under the limit with room for the
warm-up. The authenticated mode spreads requests over the E2E users' own limits and keeps the
20-user ramp.
