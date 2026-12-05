"""SG-33: PSI, rolling real accuracy and the monitoring status. Synthetic data only."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from sg_ml import monitoring as mon
from sg_ml.__main__ import main

CARD: dict[str, Any] = {
    "feature_set": "full",
    "metrics": {"feature_sets": {"full": {"mae": 1.0, "coverage_80": 0.8}}},
}


def test_bins_are_training_deciles_with_shares(rows: pd.DataFrame) -> None:
    bins = mon.feature_bins(rows)
    assert set(bins) == set(mon.MONITORED) & set(rows.columns)
    spec = bins["regular_patients"]
    assert spec["edges"] == sorted(spec["edges"])
    assert len(spec["expected"]) == len(spec["edges"]) + 1
    assert sum(spec["expected"]) == pytest.approx(1.0, abs=1e-4)
    # Low-cardinality inputs collapse to their distinct values, not ten empty bins.
    assert len(bins["carryover_backlog_estimate"]["edges"]) <= 3


def test_psi_is_zero_for_identical_shares_and_grows_with_shift() -> None:
    assert mon.psi([0.25] * 4, [0.25] * 4) == pytest.approx(0.0)
    small = mon.psi([0.25] * 4, [0.3, 0.25, 0.25, 0.2])
    large = mon.psi([0.25] * 4, [0.05, 0.05, 0.2, 0.7])
    assert 0 < small < mon.PSI_DRIFT < large


def test_same_distribution_is_ok(rows: pd.DataFrame) -> None:
    bins = mon.feature_bins(rows)
    plans = mon.synthetic_plans(rows, days=200, seed=1)
    check = mon.run_check(
        model_version="v",
        feature_set="full",
        card=CARD,
        bins=bins,
        plans=plans,
        forecasts=[],
        actuals=[],
    )
    assert check.status == "ok"
    assert all(v <= mon.PSI_DRIFT for v in check.psi.values())


def test_shifted_patient_distribution_is_drift(rows: pd.DataFrame) -> None:
    """Acceptance: a synthetic shifted patient distribution triggers drift."""
    bins = mon.feature_bins(rows)
    plans = mon.synthetic_plans(rows, shift={"regular_patients": 1.4})
    check = mon.run_check(
        model_version="v",
        feature_set="full",
        card=CARD,
        bins=bins,
        plans=plans,
        forecasts=[],
        actuals=[],
    )
    assert check.status == "drift"
    assert check.psi["regular_patients"] > mon.PSI_DRIFT
    assert any("regular_patients" in r for r in check.reasons)
    body = mon.issue_body([check], synthetic=True)
    assert "**drift**" in body and "Synthetic drill" in body
    assert "Model estimate, not a guarantee." in body


def _days(n: int, err: float, inside: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    forecasts, actuals = [], []
    for i in range(n):
        day = f"2026-11-{i + 1:02d}"
        forecasts.append(
            {
                "department_id": "d",
                "target_date": day,
                "ot_p10": 1,
                "ot_p50": 2,
                "ot_p90": 3,
                "created_at": "2026-10-01T00:00:00",
            }
        )
        # An older forecast for the same day must not count.
        forecasts.append(
            {
                "department_id": "d",
                "target_date": day,
                "ot_p10": 0,
                "ot_p50": 9,
                "ot_p90": 10,
                "created_at": "2026-09-01T00:00:00",
            }
        )
        actual = 2 + err if inside else 2 + err + 5
        actuals.append({"department_id": "d", "shift_date": day, "ot_labor_hours": actual})
    return forecasts, actuals


def test_rolling_accuracy_uses_latest_forecast_per_day() -> None:
    f, a = _days(10, 0.5, inside=True)
    acc = mon.rolling_accuracy(f, a)
    assert acc == {"days": 10, "mae": 0.5, "coverage_80": 1.0}


def test_high_real_error_is_degraded_and_beats_drift(rows: pd.DataFrame) -> None:
    f, a = _days(10, 0.5, inside=False)  # error 5.5 h, never covered
    check = mon.run_check(
        model_version="v",
        feature_set="full",
        card=CARD,
        bins=mon.feature_bins(rows),
        plans=mon.synthetic_plans(rows, shift={"regular_patients": 1.4}),
        forecasts=f,
        actuals=a,
    )
    assert check.status == "degraded"
    assert check.real_mae == pytest.approx(5.5)
    assert check.real_coverage == 0.0


def test_too_few_days_never_alarms(rows: pd.DataFrame) -> None:
    f, a = _days(3, 0.5, inside=False)
    check = mon.run_check(
        model_version="v",
        feature_set="full",
        card=CARD,
        bins=mon.feature_bins(rows),
        plans=mon.synthetic_plans(rows, days=5, shift={"regular_patients": 2.0}),
        forecasts=f,
        actuals=a,
    )
    assert check.status == "ok"
    assert check.psi == {}
    assert len(check.details["notes"]) == 2


def test_row_has_aggregates_only(rows: pd.DataFrame) -> None:
    check = mon.run_check(
        model_version="v",
        feature_set="full",
        card=CARD,
        bins=mon.feature_bins(rows),
        plans=mon.synthetic_plans(rows),
        forecasts=[],
        actuals=[],
    )
    row = check.row()
    assert set(row) == {
        "model_version",
        "feature_set",
        "status",
        "psi",
        "real_mae",
        "real_coverage",
        "details",
    }
    assert all(isinstance(v, (int, float, dict)) for v in row["details"]["plan_values"].values())


def test_cli_synthetic_drill_writes_issue(rows: pd.DataFrame, tmp_path: Path, capsys: Any) -> None:
    ref = tmp_path / "ref.parquet"
    rows.to_parquet(ref)
    out = tmp_path / "report.md"
    assert main(["monitor", "--synthetic-drift", "--reference", str(ref), "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert '"status": "drift"' in printed
    assert "regular_patients" in out.read_text(encoding="utf-8")
