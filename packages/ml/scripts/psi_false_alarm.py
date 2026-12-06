"""How often the weekly drift check (SG-33, ADR-0018) alarms on simulated data.

Bins come from one half of a simulated dataset (as training does); 500 plan windows are drawn
from the other half, unshifted (false alarms) and with patients x1.2 and x1.4 (detection).
Usage: uv run python packages/ml/scripts/psi_false_alarm.py [dataset] [p_value]
"""

from __future__ import annotations

import sys

import numpy as np

from sg_ml import monitoring as mon
from sg_ml.data import load_dataset


def main(dataset: str = "latest", p_value: float = mon.DRIFT_P_VALUE, n: int = 500) -> None:
    ref, _ = load_dataset(dataset)
    idx = np.random.default_rng(0).permutation(len(ref))
    half = len(ref) // 2
    bins = mon.feature_bins(ref.iloc[idx[:half]])
    hold = ref.iloc[idx[half:]]
    for label, shift in (
        ("none", None),
        ("patients x1.2", {"regular_patients": 1.2}),
        ("patients x1.4", {"regular_patients": 1.4}),
    ):
        for days in (20, mon.PLAN_WINDOW_DAYS):
            alarms = psi_only = 0
            for seed in range(n):
                plans = mon.synthetic_plans(hold, days=days, shift=shift, seed=seed)
                scores, _, p = mon.psi_by_feature(bins, plans)
                psi_only += any(v > 0.2 for v in scores.values())
                alarms += any(scores[f] > 0.2 and p[f] < p_value for f in scores)
            print(
                f"shift {label:14} days {days}: alarm {alarms / n:.1%}, "
                f"PSI > 0.2 alone {psi_only / n:.0%}"
            )


if __name__ == "__main__":
    main(
        sys.argv[1] if len(sys.argv) > 1 else "latest",
        float(sys.argv[2]) if len(sys.argv) > 2 else mon.DRIFT_P_VALUE,
    )
