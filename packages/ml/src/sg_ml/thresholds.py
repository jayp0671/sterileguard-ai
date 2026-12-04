"""Freezing the burden thresholds on real days (SG-29, plan §10.0 rule 4, ADR-0016).

Low / Moderate / High cut points come from terciles of real ot_labor_hours once about 30 real
days exist, and are then frozen in departments.settings.burden_thresholds with
thresholds_source 'real'. Until then models use provisional terciles of simulated overtime
(sg_ml.models.burden_thresholds).

Methods:
  terciles    the default: the 1/3 and 2/3 quantiles (numpy linear interpolation), the same
              rule as the provisional thresholds, so the switch to real days changes the data,
              not the method.
  zero_split  the documented alternative for clearly heavy skew: when so many days have no
              overtime that the terciles collapse (upper minus lower < MIN_GAP hours, for
              example more than two thirds of days at 0 h), Low = no overtime (t1 = 0) and the
              overtime days are split at their median (t2), so Moderate and High are both
              populated. method='auto' picks it only in that case.

Pure functions except load_real_overtime / write_settings, which the CLI calls.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd

TARGET = "ot_labor_hours"
MIN_DAYS = 30
MIN_GAP = 0.5  # hours between t1 and t2 below which terciles count as collapsed
Method = Literal["auto", "terciles", "zero_split"]


class ThresholdError(ValueError):
    """Not enough (or unusable) real days to freeze thresholds."""


@dataclass(frozen=True)
class FrozenThresholds:
    values: tuple[float, float]
    method: str
    n: int
    date_from: str
    date_to: str
    share_zero: float
    skewness: float | None
    class_counts: dict[str, int]
    reason: str
    thresholds_source: str = "real"

    def to_settings(self, frozen_at: dt.datetime | None = None) -> dict[str, Any]:
        """The value stored at departments.settings.burden_thresholds."""
        d = asdict(self)
        d["values"] = [round(v, 2) for v in self.values]
        d["frozen_at"] = (frozen_at or dt.datetime.now(dt.UTC)).isoformat(timespec="seconds")
        return d


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    if "date" not in df.columns or TARGET not in df.columns:
        raise ThresholdError(f"need date and {TARGET} columns")
    out = df[["date", TARGET]].copy()
    out["date"] = pd.to_datetime(out["date"])
    out[TARGET] = pd.to_numeric(out[TARGET], errors="coerce")
    out = out.dropna()
    if out["date"].duplicated().any():
        raise ThresholdError("one value per date expected: deduplicate the real days first")
    if (out[TARGET] < 0).any():
        raise ThresholdError("overtime cannot be negative")
    return out.sort_values("date")


def sample_skewness(y: np.ndarray) -> float:
    """Adjusted Fisher-Pearson skewness (the same as pandas Series.skew); NaN if undefined."""
    n = len(y)
    sd = float(np.std(y))
    if n < 3 or sd == 0:
        return float("nan")
    g1 = float(np.mean((y - y.mean()) ** 3)) / sd**3
    return float(g1 * np.sqrt(n * (n - 1)) / (n - 2))


def terciles(y: np.ndarray) -> tuple[float, float]:
    t1, t2 = np.quantile(y, [1 / 3, 2 / 3])
    return float(t1), float(t2)


def zero_split(y: np.ndarray) -> tuple[float, float]:
    pos = y[y > 0]
    if pos.size == 0:
        raise ThresholdError("no day has overtime: thresholds would be meaningless")
    return 0.0, float(np.median(pos))


def freeze_thresholds(
    df: pd.DataFrame, *, method: Method = "auto", min_days: int = MIN_DAYS
) -> FrozenThresholds:
    """Thresholds from real days (one row per date with ot_labor_hours)."""
    clean = _clean(df)
    n = len(clean)
    if n < min_days:
        raise ThresholdError(f"{n} real days; at least {min_days} are needed to freeze")
    y = clean[TARGET].to_numpy(dtype=float)
    t = terciles(y)
    collapsed = t[1] - t[0] < MIN_GAP
    if method == "terciles":
        chosen, reason = "terciles", "requested"
    elif method == "zero_split":
        chosen, reason = "zero_split", "requested"
    elif collapsed:
        chosen = "zero_split"
        reason = (
            f"terciles collapse ({t[0]:.2f} h and {t[1]:.2f} h, gap under {MIN_GAP} h): "
            "heavy skew from days without overtime"
        )
    else:
        chosen, reason = "terciles", "default"
    values = zero_split(y) if chosen == "zero_split" else t
    if values[1] <= values[0] and chosen == "terciles":
        raise ThresholdError("terciles are equal: use method zero_split or wait for more days")
    from sg_ml.models import CLASSES, burden_class

    cls = burden_class(y, values)
    skew = sample_skewness(y)
    return FrozenThresholds(
        values=(round(values[0], 4), round(values[1], 4)),
        method=chosen,
        n=n,
        date_from=clean["date"].iloc[0].date().isoformat(),
        date_to=clean["date"].iloc[-1].date().isoformat(),
        share_zero=round(float((y == 0).mean()), 4),
        skewness=None if np.isnan(skew) else round(skew, 4),
        class_counts={c: int((cls == c).sum()) for c in CLASSES},
        reason=reason,
    )


# ---------------------------------------------------------------------------
# Database (called by `sg ml freeze-thresholds`; never by tests or agents)
# ---------------------------------------------------------------------------

REAL_OT_SQL = (
    "select a.shift_date as date, a.ot_labor_hours from public.shift_actuals a "
    "join public.departments d on d.id = a.department_id "
    "where d.slug = %s and a.source = 'real' and a.status = 'approved' order by a.shift_date"
)


def load_real_overtime(db_url: str, department: str) -> pd.DataFrame:
    """Approved real days: date and overtime only (no notes, no user ids)."""
    import psycopg

    with psycopg.connect(db_url) as conn:
        rows = conn.execute(REAL_OT_SQL, (department,)).fetchall()
    return pd.DataFrame(rows, columns=["date", TARGET]).astype({TARGET: float})


def current_settings(db_url: str, department: str) -> dict[str, Any]:
    import psycopg

    with psycopg.connect(db_url) as conn:
        row = conn.execute(
            "select settings from public.departments where slug = %s", (department,)
        ).fetchone()
    if row is None:
        raise ThresholdError(f"no department {department!r}")
    return dict(row[0] or {})


def already_frozen(settings: dict[str, Any]) -> bool:
    bt = settings.get("burden_thresholds")
    return isinstance(bt, dict) and bt.get("thresholds_source") == "real"


def write_settings(db_url: str, department: str, value: dict[str, Any]) -> None:
    """Set departments.settings.burden_thresholds; other settings keys are kept."""
    import psycopg

    with psycopg.connect(db_url) as conn:
        conn.execute(
            "update public.departments set settings = jsonb_set(settings, "
            "'{burden_thresholds}', %s::jsonb, true), updated_at = now() where slug = %s",
            (json.dumps(value), department),
        )
        conn.commit()
