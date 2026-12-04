"""Sim-to-real evaluation (SG-29). Synthetic data only: simulator-shaped rows and a stand-in
'real' slice with added noise. Fixed seeds, no network, no files."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from sg_ml import sim_to_real as s2r
from sg_ml.features import FeatureContext

from .conftest import FAST_PARAMS

WEIGHTS = (1.0, 20.0, 200.0)


@pytest.fixture(scope="module")
def split(rows: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    return s2r.synthetic_standin(rows, n_days=40, noise_sd=1.0, bias=3.0, seed=5)


@pytest.fixture(scope="module")
def results(
    split: tuple[pd.DataFrame, pd.DataFrame], ctx: FeatureContext
) -> list[s2r.OptionResult]:
    sim, real = split
    return s2r.compare(sim, real, ctx, params=FAST_PARAMS, weights=WEIGHTS, seed=3)


def test_standin_is_labelled_later_and_disjoint(
    rows: pd.DataFrame, split: tuple[pd.DataFrame, pd.DataFrame]
) -> None:
    sim, real = split
    assert len(real) == 40
    assert (real["source"] == "real").all()
    assert (sim["source"] == "simulated").all()
    assert sim["date"].max() < real["date"].min()
    assert len(sim) + len(real) == len(rows)
    assert (real["ot_labor_hours"] >= 0).all()
    # Noise and bias were added, deterministically.
    orig = rows.sort_values("date").tail(40)["ot_labor_hours"].to_numpy()
    assert not np.allclose(orig, real["ot_labor_hours"].to_numpy())
    again = s2r.synthetic_standin(rows, n_days=40, noise_sd=1.0, bias=3.0, seed=5)[1]
    pd.testing.assert_frame_equal(real, again)


def test_standin_needs_enough_days(rows: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="more than"):
        s2r.synthetic_standin(rows.head(10), n_days=40)


def test_prepare_holds_out_the_latest_real_days(
    split: tuple[pd.DataFrame, pd.DataFrame], ctx: FeatureContext
) -> None:
    sim, real = split
    P = s2r.prepare(sim, real, ctx)
    assert len(P.real_holdout) == 8  # ceil(40 * 0.2)
    assert len(P.real_train) == 32
    assert P.real_train["date"].max() < P.real_holdout["date"].min()
    assert (P.sim["source"] == "simulated").all()
    # Lags of real days come from real history only (the first real day has none).
    assert pd.isna(P.real_train["ot_hours_prev_day"].iloc[0])


def test_prepare_rejects_duplicates_and_tiny_samples(
    split: tuple[pd.DataFrame, pd.DataFrame], ctx: FeatureContext
) -> None:
    sim, real = split
    with pytest.raises(ValueError, match="one row per date"):
        s2r.prepare(sim, pd.concat([real, real.iloc[[3]]]), ctx)
    with pytest.raises(ValueError, match="too few"):
        s2r.prepare(sim, real.head(9), ctx)


def test_ts_folds_validate_on_later_days() -> None:
    folds = s2r.ts_folds(32)
    assert len(folds) == 3
    for tr, va in folds:
        assert tr.max() < va.min()
    assert len(s2r.ts_folds(8)) == 2


def test_metrics_by_hand() -> None:
    y = np.array([0.0, 2.0, 4.0, 6.0])
    band = np.array([[0, 1, 2], [0, 2, 3], [1, 3, 3.5], [5, 7, 8]], dtype=float)
    m = s2r.metrics(y, band)
    assert m["mae"] == pytest.approx(0.75)
    assert m["rmse"] == pytest.approx(np.sqrt((1 + 0 + 1 + 1) / 4), abs=1e-4)
    assert m["coverage_80"] == pytest.approx(0.75)  # 4.0 is above 3.5
    assert m["bias"] == pytest.approx(0.25)
    assert m["n"] == 4


def test_residuals_by_weekday() -> None:
    dates = pd.Series(pd.to_datetime(["2030-01-07", "2030-01-08", "2030-01-14"]))  # Mon Tue Mon
    t = s2r.residuals_by_weekday(dates, np.array([3.0, 1.0, 5.0]), np.array([2.0, 2.0, 2.0]))
    assert t["weekday"].tolist() == ["mon", "tue"]
    assert t.set_index("weekday").loc["mon", "mean_residual"] == pytest.approx(2.0)
    assert t.set_index("weekday").loc["tue", "mae"] == pytest.approx(1.0)


def test_every_option_and_feature_set(results: list[s2r.OptionResult]) -> None:
    combos = {(r.option, r.model, r.feature_set) for r in results}
    assert len(combos) == 8
    assert {r.option for r in results} == {"a", "b", "c"}
    assert {r.feature_set for r in results} == {"full", "core"}
    for r in results:
        assert set(r.metrics) == {"mae", "rmse", "coverage_80", "mean_width_80", "bias", "n"}
        assert r.metrics["n"] == 8
        assert 0 <= r.metrics["coverage_80"] <= 1
        assert r.band.shape == (8, 3)
        assert (r.band[:, 0] <= r.band[:, 1]).all() and (r.band[:, 1] <= r.band[:, 2]).all()
        assert r.by_weekday["n"].sum() == 8


def test_option_details(results: list[s2r.OptionResult]) -> None:
    by = {(r.option, r.model, r.feature_set): r for r in results}
    c = by[("c", "sim + real (weighted GBM band)", "full")].details
    assert c["w"] in WEIGHTS
    assert set(c["cv_mae_by_w"]) == set(WEIGHTS)
    assert c["real_train_days"] == 32
    ridge = by[("b", "real only (Ridge)", "full")].details
    assert ridge["alpha"] in s2r.RIDGE_ALPHAS
    gbm = by[("b", "real only (shallow GBM)", "core")].details
    assert gbm["max_depth"] == 2


def test_real_days_correct_the_simulator_bias(results: list[s2r.OptionResult]) -> None:
    """The stand-in runs 3 h above the simulator: sim only must under-forecast, and the
    options that see real days must cut that bias."""
    by = {(r.option, r.model, r.feature_set): r.metrics for r in results}
    a = by[("a", "sim only (GBM band)", "full")]
    c = by[("c", "sim + real (weighted GBM band)", "full")]
    assert a["bias"] < -1.5
    assert abs(c["bias"]) < abs(a["bias"])


def test_deterministic(
    split: tuple[pd.DataFrame, pd.DataFrame],
    ctx: FeatureContext,
    results: list[s2r.OptionResult],
) -> None:
    sim, real = split
    again = s2r.compare(
        sim, real, ctx, params=FAST_PARAMS, weights=WEIGHTS, seed=3, feature_sets=("core",)
    )
    first = [r for r in results if r.feature_set == "core"]
    for x, y in zip(first, again, strict=True):
        assert x.metrics == y.metrics


def test_tables(results: list[s2r.OptionResult]) -> None:
    s = s2r.summary(results)
    assert len(s) == 8
    assert {"option", "model", "feature_set", "mae", "coverage_80", "bias"} <= set(s.columns)
    w = s2r.weekday_table(results)
    assert set(w["weekday"]) <= {"mon", "tue", "wed", "thu", "fri"}


def test_holdout_range(split: tuple[pd.DataFrame, pd.DataFrame], ctx: FeatureContext) -> None:
    sim, real = split
    h = s2r.holdout_range(sim, real, ctx)
    assert h["real_holdout_days"] == 8
    assert h["holdout_to"] == real["date"].max().date().isoformat()


def test_load_real_csv(tmp_path, split: tuple[pd.DataFrame, pd.DataFrame]) -> None:  # type: ignore[no-untyped-def]
    """A private CSV round-trips through the schema check (synthetic file here)."""
    _, real = split
    cols = ["date", "regular_patients", "morning_staff_present", "ot_labor_hours"]
    path = tmp_path / "days.real.csv"
    real[cols].assign(date=real["date"].dt.date).to_csv(path, index=False)
    df = s2r.load_real_csv(path)
    assert len(df) == 40
    assert (df["source"] == "real").all()
    assert df["mf_cases__missing"].all()
