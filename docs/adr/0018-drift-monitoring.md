# 0018. Drift monitoring: PSI with a significance guard, global rows, card bins

- Status: accepted (Jay, 2026-12-06, docs/adr/REVIEW.md)
- Date: 2026-12-04
- Deciders: Jay (reviewer needed), Leo (data)
- Ticket: SG-33

## Context and problem statement

SG-33 asks for a weekly check that warns when real inputs drift away from the training data
(population stability index, PSI > 0.2 on any of 8 inputs over the last 4 weeks of real plans)
or when real accuracy degrades (rolling 14-day MAE more than 30% above the model card, or 80%
coverage below 0.65), stored in `model_monitoring` (the ticket says migration 0014; 0014 to 0016
are taken, so it is 0017).

Four weeks of a weekday operation is about 20 real plans. A simulation of the check on the
calibrated simulator (300 draws of 20 to 28 days from the training distribution itself, so no
drift at all) showed that PSI > 0.2 alone fires on at least one of the 8 inputs in 70% to 100%
of weeks: with 10 decile bins and 20 days, empty bins and sampling noise push PSI far above 0.2.
A monitor that cries wolf every week gets ignored.

## Considered options

1. PSI > 0.2 alone, as written. Simple, but about every week is "drift" at this sample size.
2. Fewer bins (quintiles or quartiles) and a small-sample bias correction. Still 20% to 50% false
   alarms over 8 inputs in the same simulation.
3. Keep decile bins and the 0.2 threshold, smooth the real counts (+0.5 per bin), and call an
   input drifted only when PSI > 0.2 **and** a chi-square goodness-of-fit test of the real bin
   counts against the training shares gives p < 0.01.

## Decision outcome

Chosen option: 3. In the same simulation it raised a false alarm in about 3% of weeks (any of 8
inputs), detected a 40% shift in regular patients 100% of the time and a 20% shift 80% to 93% of
the time (20 and 28 days). PSI values are still stored and shown as computed; the p-values are
in `details.psi_p_values`.

Other choices:

- Bins: training deciles of each input, de-duplicated (integer inputs such as carryover collapse
  to their distinct values), stored in the model card as `feature_bins` by `sg ml train` from
  SG-33 on. Cards registered earlier (the active 20261026 model) fall back to bins from a
  reference simulated dataset (`--reference latest`, the dataset the weekly workflow simulates
  first); `details.bins_source` records which was used.
- Minimum sample: PSI needs 10 real plan days and the rolling metrics need 7 real days with both
  a forecast and an approved log. Below that the row says so in `details.notes` and the status
  stays `ok`: too little data never raises an alarm, and never proves the model is fine either.
- Status precedence: `degraded` beats `drift` (accuracy is what users feel).
- Rows are global, like `model_versions` (models are global): supervisors and above in any
  department read them; only the service role writes. Rows carry aggregates only (PSI, MAE,
  coverage, day counts), never data rows. Two columns beyond the ticket: `feature_set` and
  `details`.
- Real data only: plans and actuals with `source = 'real'`. The team stays on mock data for now,
  so on staging the check reports "not enough real days" until real days exist.
- The weekly retrain workflow runs the check before training and opens an issue when the status
  is not `ok`. `workflow_dispatch` with `monitor_only` skips training; `synthetic_drift` drills
  the alert on simulated plans with patients x1.4, opens an issue titled `[drill] ...` and
  stores nothing.

### Consequences

- Good: alerts mean something at a 20-day sample; the panel and issue explain every flag.
- Bad: a real but small shift (under about 20%) can take several weeks to flag.
- The p-value guard is an addition to the ticket's rule and needs a reviewer's agreement.

## Validation 2026-12-05 (Leo's bin check, done by the coding agent)

`packages/ml/scripts/psi_false_alarm.py` takes bins from one half of the 5,000-day simulated
dataset (seed 42) and draws 500 plan windows from the other half:

| Shift | 20 days | 28 days |
| --- | ---: | ---: |
| none (false alarm) | 5.0% | 5.0% |
| patients x1.2 | 80.6% | 94.0% |
| patients x1.4 | 99.6% | 100.0% |

PSI above 0.2 alone fires on 97-100% of unshifted windows, so the chi-square condition is what
makes the rule usable. The bins are sound (training deciles, de-duplicated for the discrete staff
counts, right-closed). A Bonferroni threshold (p < 0.00125 over 8 inputs) cuts false alarms to
0.6% but detects a x1.2 shift only 65% / 86% of the time; we keep p < 0.01 (about one false
issue in 20 weekly checks). Simulated data only.
