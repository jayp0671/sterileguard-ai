"""Freezing burden thresholds (SG-29, ADR-0016). Synthetic overtime only, fixed seeds; the
database helpers are replaced by fakes, so no test ever reads or writes a real day."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import numpy as np
import pandas as pd
import pytest

from sg_ml import __main__ as cli
from sg_ml import thresholds as th
from sg_ml.models import burden_thresholds


def days(y: np.ndarray, start: str = "2030-03-04") -> pd.DataFrame:
    return pd.DataFrame(
        {"date": pd.bdate_range(start, periods=len(y)), "ot_labor_hours": np.round(y, 2)}
    )


@pytest.fixture
def gamma_days() -> pd.DataFrame:
    return days(np.random.default_rng(29).gamma(2.0, 3.0, 36))


def test_terciles_by_default(gamma_days: pd.DataFrame) -> None:
    f = th.freeze_thresholds(gamma_days)
    assert f.method == "terciles"
    assert f.reason == "default"
    assert f.n == 36
    assert f.thresholds_source == "real"
    # Same rule as the provisional (simulated) thresholds.
    expected = burden_thresholds(gamma_days["ot_labor_hours"])
    assert f.values == pytest.approx(tuple(expected), abs=1e-4)
    assert f.date_from == "2030-03-04"
    assert sum(f.class_counts.values()) == 36
    assert min(f.class_counts.values()) >= 11  # roughly a third each


def test_zero_split_only_when_terciles_collapse() -> None:
    rng = np.random.default_rng(3)
    y = np.concatenate([np.zeros(26), rng.uniform(1, 12, 10)])  # 72% of days without overtime
    rng.shuffle(y)
    y = np.round(y, 2)
    f = th.freeze_thresholds(days(y))
    assert f.method == "zero_split"
    assert "collapse" in f.reason
    assert f.values[0] == 0.0
    assert f.values[1] == pytest.approx(float(np.median(y[y > 0])), abs=1e-4)
    assert f.class_counts["moderate"] > 0 and f.class_counts["high"] > 0
    assert f.share_zero == pytest.approx(26 / 36, abs=1e-4)


def test_explicit_method(gamma_days: pd.DataFrame) -> None:
    f = th.freeze_thresholds(gamma_days, method="zero_split")
    assert f.method == "zero_split"
    assert f.reason == "requested"


def test_needs_thirty_days(gamma_days: pd.DataFrame) -> None:
    with pytest.raises(th.ThresholdError, match="at least 30"):
        th.freeze_thresholds(gamma_days.head(29))
    assert th.freeze_thresholds(gamma_days.head(12), min_days=10).n == 12


def test_rejects_bad_input(gamma_days: pd.DataFrame) -> None:
    with pytest.raises(th.ThresholdError, match="one value per date"):
        th.freeze_thresholds(pd.concat([gamma_days, gamma_days.head(1)]))
    neg = gamma_days.copy()
    neg.loc[0, "ot_labor_hours"] = -1
    with pytest.raises(th.ThresholdError, match="negative"):
        th.freeze_thresholds(neg)
    with pytest.raises(th.ThresholdError, match="columns"):
        th.freeze_thresholds(gamma_days.rename(columns={"ot_labor_hours": "ot"}))
    with pytest.raises(th.ThresholdError, match="no day has overtime"):
        th.freeze_thresholds(days(np.zeros(31)))


def test_settings_value(gamma_days: pd.DataFrame) -> None:
    f = th.freeze_thresholds(gamma_days)
    at = dt.datetime(2030, 4, 1, 12, tzinfo=dt.UTC)
    v = f.to_settings(at)
    assert v["thresholds_source"] == "real"
    assert v["frozen_at"] == "2030-04-01T12:00:00+00:00"
    assert len(v["values"]) == 2 and v["values"][0] < v["values"][1]
    assert {"method", "n", "date_from", "date_to", "class_counts"} <= set(v)
    json.dumps(v)
    assert th.already_frozen({"burden_thresholds": v})
    assert not th.already_frozen({"burden_thresholds": None})


def test_sql_reads_only_dates_and_overtime() -> None:
    select = th.REAL_OT_SQL.split("from")[0]
    assert "notes" not in select and "created_by" not in select
    assert "source = 'real'" in th.REAL_OT_SQL and "approved" in th.REAL_OT_SQL


class FakeDb:
    def __init__(self, frame: pd.DataFrame, settings: dict[str, Any] | None = None) -> None:
        self.frame = frame
        self.settings = settings or {}
        self.writes: list[dict[str, Any]] = []

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SG_ML_DB_URL", "postgresql://fake")
        monkeypatch.setattr(th, "load_real_overtime", lambda _db, _d: self.frame)
        monkeypatch.setattr(th, "current_settings", lambda _db, _d: self.settings)
        monkeypatch.setattr(th, "write_settings", lambda _db, _d, v: self.writes.append(v))


def test_cli_is_a_dry_run_by_default(
    gamma_days: pd.DataFrame, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = FakeDb(gamma_days)
    db.install(monkeypatch)
    assert cli.main(["freeze-thresholds"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["written"] is False
    assert out["burden_thresholds"]["thresholds_source"] == "real"
    assert db.writes == []


def test_cli_apply_writes_once_and_refuses_to_refreeze(
    gamma_days: pd.DataFrame, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = FakeDb(gamma_days)
    db.install(monkeypatch)
    assert cli.main(["freeze-thresholds", "--apply"]) == 0
    assert len(db.writes) == 1
    db.settings = {"burden_thresholds": db.writes[0]}
    assert cli.main(["freeze-thresholds", "--apply"]) == 1
    assert "already frozen" in capsys.readouterr().err
    assert cli.main(["freeze-thresholds", "--apply", "--force"]) == 0
    assert len(db.writes) == 2


def test_cli_too_few_days(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    FakeDb(days(np.ones(5))).install(monkeypatch)
    assert cli.main(["freeze-thresholds"]) == 1
    assert "at least 30" in capsys.readouterr().err


def test_cli_needs_a_db_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SG_ML_DB_URL", raising=False)
    with pytest.raises(SystemExit, match="SG_ML_DB_URL"):
        cli.main(["freeze-thresholds"])


def test_skewness_matches_pandas(gamma_days: pd.DataFrame) -> None:
    y = gamma_days["ot_labor_hours"].to_numpy(dtype=float)
    assert th.sample_skewness(y) == pytest.approx(pd.Series(y).skew())
    assert np.isnan(th.sample_skewness(np.ones(5)))
