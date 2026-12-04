"""Data quality report (SG-29, plan §10.3): `sg data report`.

quality_report() takes a frame of shift days (plan inputs joined to actuals, one row per date)
and returns aggregates only: counts, date coverage, duplicate dates, missingness per field, IQR
outliers, the weekday pattern, the overtime distribution and correlations of overtime with
patients and staffing. It never returns or prints a row, so the report is safe to share even
when the frame holds real days. Pure: no database, no files; the CLI does the loading.
"""

from __future__ import annotations

import datetime as dt
import math
from typing import Any

import pandas as pd

from sg_data.schema import BY_NAME, FIELDS

TARGET = "ot_labor_hours"
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
# Fields reported on: every Tier 1-3 input and outcome except the date itself.
REPORT_FIELDS = tuple(f.name for f in FIELDS if f.role in ("input", "outcome") and f.name != "date")
NUMERIC_FIELDS = tuple(n for n in REPORT_FIELDS if BY_NAME[n].dtype in ("int", "float"))
# Overtime is correlated with these (engineered ones are computed when their inputs exist).
CORRELATES = (
    "regular_patients",
    "morning_staff_present",
    "patients_per_morning_staff",
    "total_afternoon_staff",
    "outside_support_staff",
    "ot_available_staff",
    "mf_cases",
    "student_clinic_sessions",
)
OT_BINS = (0.0, 1e-9, 2.0, 4.0, 8.0, 12.0, math.inf)
OT_BIN_LABELS = ("0 h", "0-2 h", "2-4 h", "4-8 h", "8-12 h", "12+ h")
MIN_STABLE_DAYS = 30


def _r(x: Any, nd: int = 3) -> float | None:
    if x is None:
        return None
    v = float(x)
    return None if math.isnan(v) else round(v, nd)


def _numeric(df: pd.DataFrame, col: str) -> pd.Series:
    return pd.Series(pd.to_numeric(df[col], errors="coerce"), index=df.index, dtype=float)


def coverage(dates: pd.Series) -> dict[str, Any]:
    """Distinct dates against the weekdays between the first and last date."""
    d = pd.to_datetime(dates.dropna()).dt.normalize()
    if d.empty:
        return {"date_from": None, "date_to": None, "distinct_dates": 0}
    first, last = d.min(), d.max()
    distinct = d.drop_duplicates()
    weekdays = pd.bdate_range(first, last)
    present = set(distinct)
    missing = [w for w in weekdays if w not in present]
    longest, run = 0, 0
    for w in weekdays:
        run = run + 1 if w not in present else 0
        longest = max(longest, run)
    return {
        "date_from": first.date().isoformat(),
        "date_to": last.date().isoformat(),
        "distinct_dates": len(distinct),
        "weekdays_in_range": len(weekdays),
        "weekday_coverage": _r(len(set(weekdays) & present) / len(weekdays))
        if len(weekdays)
        else None,
        "missing_weekdays": len(missing),
        "longest_weekday_gap": longest,
        "weekend_days": int((distinct.dt.day_of_week >= 5).sum()),
    }


def duplicates(dates: pd.Series) -> dict[str, int]:
    counts = pd.to_datetime(dates.dropna()).dt.normalize().value_counts()
    dup = counts[counts > 1]
    return {"duplicate_dates": len(dup), "extra_rows": int((dup - 1).sum())}


def missingness(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Per field: share empty, and share filled from department defaults (a __missing flag)."""
    out = []
    n = len(df)
    for name in REPORT_FIELDS:
        spec = BY_NAME[name]
        empty = int(df[name].isna().sum()) if name in df.columns else n
        flag = f"{name}__missing"
        defaulted = int(df[flag].fillna(False).astype(bool).sum()) if flag in df.columns else 0
        out.append(
            {
                "field": name,
                "tier": spec.tier,
                "present": name in df.columns,
                "empty_pct": _r(100 * empty / n, 1) if n else None,
                "defaulted_pct": _r(100 * defaulted / n, 1) if n else None,
            }
        )
    return out


def iqr_outliers(df: pd.DataFrame, k: float = 1.5) -> list[dict[str, Any]]:
    """Tukey fences per numeric field: counts below Q1 - k*IQR and above Q3 + k*IQR."""
    out = []
    for name in NUMERIC_FIELDS:
        if name not in df.columns:
            continue
        x = _numeric(df, name).dropna()
        if len(x) < 4:
            continue
        q1, q3 = float(x.quantile(0.25)), float(x.quantile(0.75))
        iqr = q3 - q1
        lo, hi = q1 - k * iqr, q3 + k * iqr
        out.append(
            {
                "field": name,
                "n": len(x),
                "q1": _r(q1),
                "q3": _r(q3),
                "low_fence": _r(lo),
                "high_fence": _r(hi),
                "below": int((x < lo).sum()),
                "above": int((x > hi).sum()),
            }
        )
    return out


def weekday_pattern(df: pd.DataFrame) -> list[dict[str, Any]]:
    d = pd.to_datetime(df["date"])
    out = []
    for i, label in enumerate(WEEKDAYS):
        m = (d.dt.day_of_week == i).to_numpy()
        if not m.any():
            continue
        row: dict[str, Any] = {"weekday": label, "n": int(m.sum())}
        if "regular_patients" in df.columns:
            row["mean_patients"] = _r(_numeric(df, "regular_patients")[m].mean(), 1)
        if TARGET in df.columns:
            ot = _numeric(df, TARGET)[m].dropna()
            row["mean_ot_hours"] = _r(ot.mean(), 2) if len(ot) else None
            row["share_with_ot"] = _r((ot > 0).mean(), 3) if len(ot) else None
        out.append(row)
    return out


def overtime_distribution(df: pd.DataFrame) -> dict[str, Any]:
    if TARGET not in df.columns:
        return {"n": 0}
    y = _numeric(df, TARGET).dropna()
    if y.empty:
        return {"n": 0}
    qs = y.quantile([0.1, 0.25, 0.5, 0.75, 0.9])
    hist = pd.cut(
        y, bins=list(OT_BINS), labels=list(OT_BIN_LABELS), right=True, include_lowest=True
    )
    counts = hist.value_counts().reindex(list(OT_BIN_LABELS), fill_value=0)
    return {
        "n": len(y),
        "mean": _r(y.mean()),
        "sd": _r(y.std(ddof=1)) if len(y) > 1 else None,
        "min": _r(y.min()),
        "p10": _r(qs.loc[0.1]),
        "p25": _r(qs.loc[0.25]),
        "median": _r(qs.loc[0.5]),
        "p75": _r(qs.loc[0.75]),
        "p90": _r(qs.loc[0.9]),
        "max": _r(y.max()),
        "share_zero": _r((y == 0).mean()),
        "skewness": _r(y.skew()) if len(y) > 2 else None,
        "histogram": {k: int(v) for k, v in counts.items()},
    }


def _derived(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    for name in CORRELATES:
        if name in df.columns:
            out[name] = _numeric(df, name)
    if {"regular_patients", "morning_staff_present"} <= set(df.columns):
        out["patients_per_morning_staff"] = _numeric(df, "regular_patients") / _numeric(
            df, "morning_staff_present"
        ).clip(lower=1)
    aft = [c for c in ("aft_11_staff", "aft_13_staff", "aft_15_staff") if c in df.columns]
    if aft:
        out["total_afternoon_staff"] = pd.concat([_numeric(df, c) for c in aft], axis=1).sum(
            axis=1, min_count=1
        )
    return out


def correlations(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Pearson and Spearman correlation of overtime with each driver (pairwise complete)."""
    if TARGET not in df.columns:
        return []
    y = _numeric(df, TARGET)
    X = _derived(df)
    out = []
    for name in CORRELATES:
        if name not in X.columns:
            continue
        pair = pd.concat([X[name], y], axis=1, keys=["x", "y"]).dropna()
        if len(pair) < 3 or pair["x"].nunique() < 2 or pair["y"].nunique() < 2:
            out.append({"field": name, "n": len(pair), "pearson": None, "spearman": None})
            continue
        out.append(
            {
                "field": name,
                "n": len(pair),
                "pearson": _r(pair["x"].corr(pair["y"], method="pearson")),
                "spearman": _r(pair["x"].rank().corr(pair["y"].rank(), method="pearson")),
            }
        )
    return out


def quality_report(df: pd.DataFrame, source: str) -> dict[str, Any]:
    """Aggregates for one source ('real' or 'simulated'). Never includes a row."""
    if "date" not in df.columns:
        raise ValueError("the frame needs a date column")
    warnings: list[str] = []
    cov = coverage(df["date"])
    dup = duplicates(df["date"])
    n_days = cov["distinct_dates"]
    if n_days < MIN_STABLE_DAYS:
        warnings.append(
            f"only {n_days} days: thresholds and model comparisons need about "
            f"{MIN_STABLE_DAYS} (plan §10.0)"
        )
    if dup["duplicate_dates"]:
        warnings.append(f"{dup['duplicate_dates']} dates appear more than once")
    if TARGET in df.columns and df[TARGET].isna().any():
        warnings.append(f"{int(df[TARGET].isna().sum())} days have no overtime value")
    return {
        "source": source,
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "rows": len(df),
        "coverage": cov,
        "duplicates": dup,
        "missingness": missingness(df),
        "outliers": iqr_outliers(df),
        "weekday": weekday_pattern(df),
        "overtime": overtime_distribution(df),
        "correlations": correlations(df),
        "warnings": warnings,
    }


def _fmt(v: Any) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def _table(rows: list[dict[str, Any]], cols: list[str]) -> list[str]:
    if not rows:
        return ["(none)"]
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    lines += ["| " + " | ".join(_fmt(r.get(c)) for c in cols) + " |" for r in rows]
    return lines


def to_markdown(rep: dict[str, Any]) -> str:
    cov, dup, ot = rep["coverage"], rep["duplicates"], rep["overtime"]
    lines = [
        f"# Data quality: {rep['source']} days",
        "",
        f"_Generated {rep['generated_at']}. Aggregates only: no row, date list or free text._",
        "",
        "## Summary",
        "",
        f"- Rows: {rep['rows']}; distinct dates: {cov['distinct_dates']}",
        f"- Range: {_fmt(cov.get('date_from'))} to {_fmt(cov.get('date_to'))}",
        f"- Weekday coverage: {_fmt(cov.get('weekday_coverage'))} "
        f"({_fmt(cov.get('missing_weekdays'))} weekdays missing, longest gap "
        f"{_fmt(cov.get('longest_weekday_gap'))}); weekend days: {_fmt(cov.get('weekend_days'))}",
        f"- Duplicate dates: {dup['duplicate_dates']} ({dup['extra_rows']} extra rows)",
    ]
    if rep["warnings"]:
        lines += ["", "## Warnings", "", *(f"- {w}" for w in rep["warnings"])]
    lines += ["", "## Overtime distribution (labor-hours)", ""]
    if ot.get("n"):
        lines += _table(
            [ot],
            ["n", "mean", "sd", "min", "p10", "p25", "median", "p75", "p90", "max"],
        )
        lines += [
            "",
            f"Share of days with no overtime: {_fmt(ot['share_zero'])}; "
            f"skewness: {_fmt(ot['skewness'])}",
            "",
        ]
        lines += _table([ot["histogram"]], list(OT_BIN_LABELS))
    else:
        lines.append("(no overtime values)")
    lines += ["", "## Weekday pattern", ""]
    lines += _table(
        rep["weekday"], ["weekday", "n", "mean_patients", "mean_ot_hours", "share_with_ot"]
    )
    lines += ["", "## Correlation with overtime", ""]
    lines += _table(rep["correlations"], ["field", "n", "pearson", "spearman"])
    lines += ["", "## Missingness per field (%)", ""]
    lines += _table(rep["missingness"], ["field", "tier", "present", "empty_pct", "defaulted_pct"])
    lines += ["", "## IQR outliers (Tukey fences, k = 1.5)", ""]
    lines += _table(
        rep["outliers"], ["field", "n", "q1", "q3", "low_fence", "high_fence", "below", "above"]
    )
    return "\n".join(lines) + "\n"
