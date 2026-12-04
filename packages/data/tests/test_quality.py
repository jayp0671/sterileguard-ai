"""Data quality report (SG-29). Synthetic frames only, fixed seeds, no database."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from sg_data.quality import OT_BIN_LABELS, REPORT_FIELDS, quality_report, to_markdown


def frame(n: int = 40, seed: int = 3) -> pd.DataFrame:
    """Weekday rows with a known overtime rule: more patients up, more morning staff down."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2030-01-07", periods=n)
    patients = rng.normal(360, 50, n).round()
    staff = rng.integers(2, 6, n)
    ot = np.clip(0.06 * patients - 2.5 * staff + rng.normal(0, 1, n), 0, None).round(2)
    return pd.DataFrame(
        {
            "date": dates,
            "regular_patients": patients,
            "morning_staff_present": staff,
            "mf_cases": rng.poisson(20, n).astype(float),
            "aft_11_staff": rng.integers(1, 4, n),
            "ot_labor_hours": ot,
        }
    )


def test_counts_coverage_and_duplicates() -> None:
    df = frame()
    # Drop three weekdays in a row and duplicate one date.
    df = pd.concat([df.drop(index=[10, 11, 12]), df.iloc[[5]]], ignore_index=True)
    rep = quality_report(df, "real")
    assert rep["rows"] == 38
    cov = rep["coverage"]
    assert cov["distinct_dates"] == 37
    assert cov["weekdays_in_range"] == 40
    assert cov["missing_weekdays"] == 3
    assert cov["longest_weekday_gap"] == 3
    assert cov["weekday_coverage"] == pytest.approx(37 / 40, abs=1e-3)
    assert rep["duplicates"] == {"duplicate_dates": 1, "extra_rows": 1}
    assert any("more than once" in w for w in rep["warnings"])


def test_missingness_reports_every_field() -> None:
    df = frame()
    df.loc[:9, "mf_cases"] = np.nan
    df["mf_cases__missing"] = df["mf_cases"].isna()
    rep = quality_report(df, "real")
    by = {m["field"]: m for m in rep["missingness"]}
    assert set(by) == set(REPORT_FIELDS)
    assert by["mf_cases"]["empty_pct"] == 25.0
    assert by["mf_cases"]["defaulted_pct"] == 25.0
    assert by["regular_patients"]["empty_pct"] == 0.0
    assert by["washers_up"]["present"] is False
    assert by["washers_up"]["empty_pct"] == 100.0


def test_iqr_outliers_flag_planted_values() -> None:
    df = frame()
    df.loc[3, "regular_patients"] = 790
    df.loc[4, "regular_patients"] = 5
    rep = quality_report(df, "real")
    pts = next(o for o in rep["outliers"] if o["field"] == "regular_patients")
    assert pts["above"] >= 1
    assert pts["below"] >= 1
    assert pts["high_fence"] < 790


def test_weekday_overtime_and_correlations() -> None:
    rep = quality_report(frame(), "simulated")
    assert [w["weekday"] for w in rep["weekday"]] == ["Mon", "Tue", "Wed", "Thu", "Fri"]
    assert sum(w["n"] for w in rep["weekday"]) == 40
    ot = rep["overtime"]
    assert ot["n"] == 40
    assert ot["min"] <= ot["p25"] <= ot["median"] <= ot["p75"] <= ot["max"]
    assert sum(ot["histogram"].values()) == 40
    assert list(ot["histogram"]) == list(OT_BIN_LABELS)
    corr = {c["field"]: c for c in rep["correlations"]}
    assert corr["regular_patients"]["pearson"] > 0
    assert corr["morning_staff_present"]["pearson"] < 0
    assert corr["patients_per_morning_staff"]["spearman"] > 0
    assert "ot_available_staff" not in corr  # absent columns are skipped


def test_small_sample_warning() -> None:
    rep = quality_report(frame(n=12), "real")
    assert any("about 30" in w for w in rep["warnings"])


def test_report_has_aggregates_only() -> None:
    """No row values, no dates other than the range ends, and JSON-serialisable."""
    df = frame()
    df["notes"] = "SYNTHETIC-NOTE-SHOULD-NOT-APPEAR"
    rep = quality_report(df, "real")
    text = to_markdown(rep) + json.dumps(rep)
    assert "SYNTHETIC-NOTE" not in text
    inner = [d.date().isoformat() for d in df["date"].iloc[1:-1]]
    assert not any(d in text for d in inner)
    for value in df["ot_labor_hours"].iloc[:10]:
        assert f"| {value:g} |" not in to_markdown(rep).split("## Overtime")[0]


def test_needs_a_date_column() -> None:
    with pytest.raises(ValueError, match="date"):
        quality_report(pd.DataFrame({"x": [1]}), "real")


def test_empty_frame() -> None:
    rep = quality_report(pd.DataFrame({"date": []}), "real")
    assert rep["rows"] == 0
    assert rep["overtime"] == {"n": 0}
    assert "Data quality" in to_markdown(rep)
