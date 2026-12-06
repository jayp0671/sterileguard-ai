# 0016. Burden thresholds frozen from terciles of real overtime

- Status: accepted (Jay, 2026-12-06, docs/adr/REVIEW.md) for simulated data; revisit the values once real data exists
- Date: 2026-12-04
- Deciders: Leo (domain), Jay (reviewer needed)
- Ticket: SG-29

## Context and problem statement

The burden category (Low, Moderate, High) needs two cut points on next-day overtime
labor-hours. Plan §10.0 rule 4 and §12.1 say they come from terciles of real overtime once about
30 real days exist and are then frozen before the final evaluation. Until then every model uses
provisional terciles of simulated training overtime (`sg_ml.models.burden_thresholds`,
`thresholds_source = "simulated_provisional"`).

There are no real days to freeze from. Leo's unlabeled sticky-note counts were set aside and
the team stays on mock data for now (handoff 2026-11-05). So this ADR fixes the method and the
tooling now and leaves the values to whoever has the real days.

Real overtime may be skewed: many days end on time (0 h) and a few run long. If more than about
two thirds of days have no overtime, both terciles are 0 h and Moderate is empty.

## Considered options

1. Terciles of real overtime: the same rule as the provisional thresholds, applied to real
   days. Classes are balanced, and moving to real data changes the data, not the method.
2. Fixed hours chosen by the department (for example High above 8 h). This is easy to explain,
   but nobody has proposed the numbers and they would not adapt to this department.
3. A zero-split for heavy skew: Low means no overtime (t1 = 0 h), and the overtime days are
   split at their median (t2). Moderate and High both get days even when most days are 0 h.

## Decision outcome

Chosen option: 1, terciles, with 3 as a documented fallback used only when the terciles
collapse (t2 - t1 < 0.5 h, which happens when days without overtime dominate). That is what
"clearly heavy skew" means here. `method=auto` applies this rule, and the method that was used
is stored with the values. Skewness and the share of 0 h days are stored for transparency, but
they do not switch the method by themselves. Quantiles do not change under monotone
transforms, so a "log-scale tercile" option would give the same values.

How it is frozen (`sg ml freeze-thresholds`, `sg_ml.thresholds`):

- Input: approved real days (`shift_actuals.source = 'real'`, `status = 'approved'`), one
  value per date, at least 30 days. Fewer days, duplicate dates or negative values are refused.
- Stored at `departments.settings.burden_thresholds` as
  `{values: [t1, t2], method, n, date_from, date_to, share_zero, skewness, class_counts,
  reason, thresholds_source: "real", frozen_at}`. Other settings keys are kept.
- Dry run by default. `--apply` writes. Once real values are stored, the command refuses to
  overwrite them unless given `--force`, so "frozen" stays frozen.
- Classes stay as in `burden_class`: low if y <= t1, moderate if y <= t2, otherwise high.

Values: **pending real data.** When they exist, record t1, t2, n, the date range and the method
here, and change the status to accepted.

### Consequences

- Good: one rule from simulation to real data, a stored audit trail of how the values were
  made, and no accidental re-freeze.
- Good: the tool and the method can be tested on synthetic data now (`test_thresholds.py`).
- Bad: about 30 days give noisy terciles. A few extra days can move a cut point by an hour or
  more. That is accepted because the plan freezes them once rather than tuning them.
- Follow-up (not done here): training still uses the provisional simulated terciles. After the
  freeze, retraining should read the stored values and set `thresholds_source = "real"` on the
  artifact. That waits for the team decision to use real data.

## Links

- Plan section: §10.0 rule 4, §12.1, §12.4
- Code: `packages/ml/src/sg_ml/thresholds.py`, `sg ml freeze-thresholds`
- Runbook: `ops/runbooks/data-import.md` (Real days for SG-29)
- Notebook: `packages/ml/notebooks/03_sim_to_real.ipynb`
