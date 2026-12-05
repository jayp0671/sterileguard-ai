"""Drift and accuracy monitoring (SG-33, plan §12.7).

Two weekly checks of each active model:
- drift: population stability index (PSI) of key inputs over the last 4 weeks of real plans
  against the training distribution. Bins come from training quantiles and are stored in the
  model card (`feature_bins`); cards registered before SG-33 fall back to bins computed from a
  reference simulated dataset.
- accuracy: rolling 14-day real MAE and 80% coverage (latest forecast per department and day
  joined with approved real shift logs) against the holdout values in the active model card.

Status: "degraded" when real MAE is more than 30% above the card value or coverage is below
0.65; otherwise "drift" when any PSI is above 0.2 and the shift is significant (chi-square
p < 0.01, ADR-0018: with about 20 real workdays, PSI alone flags noise on 8 inputs most weeks);
otherwise "ok". A check with too few real days says so in `details` and never raises an alarm
on its own.

Aggregates only: the stored row and the issue body carry feature names, PSI values, metrics and
day counts, never data rows. Model estimate, not a guarantee.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike

from sg_ml.features import F

Status = Literal["ok", "drift", "degraded"]

# Names come from the schema namespace (sg_data.schema via sg_ml.features.F), never literals.
MONITORED: tuple[str, ...] = (
    F.regular_patients,
    F.mf_cases,
    F.morning_staff_present,
    F.aft_11_staff,
    F.aft_13_staff,
    F.aft_15_staff,
    F.outside_support_staff,
    F.carryover_backlog_estimate,
)
PSI_DRIFT = 0.2
# Significance guard on top of PSI (ADR-0018): ~3% false alarms over 8 inputs at 20-28 days.
DRIFT_P_VALUE = 0.01
# Laplace smoothing of real bin counts so one empty bin does not dominate PSI on small samples.
SMOOTHING = 0.5
MAE_DEGRADED_RATIO = 1.3
COVERAGE_DEGRADED = 0.65
PLAN_WINDOW_DAYS = 28
METRIC_WINDOW_DAYS = 14
MIN_PSI_DAYS = 10
MIN_METRIC_DAYS = 7
QUANTILES = tuple(i / 10 for i in range(1, 10))
EPS = 1e-4


# ---------------------------------------------------------------------------
# Bins and PSI
# ---------------------------------------------------------------------------


def feature_bins(
    df: pd.DataFrame, features: Sequence[str] = MONITORED
) -> dict[str, dict[str, list[float]]]:
    """Per feature: inner bin edges (training deciles, de-duplicated) and the expected share of
    training rows in each bin. Bins are right-closed: (-inf, e1], (e1, e2], ..., (ek, inf)."""
    out: dict[str, dict[str, list[float]]] = {}
    for name in features:
        if name not in df:
            continue
        values = pd.to_numeric(df[name], errors="coerce").dropna().to_numpy(dtype=float)
        if values.size == 0:
            continue
        edges = sorted({round(float(q), 6) for q in np.quantile(values, QUANTILES)})
        counts = _counts(values, edges)
        total = counts.sum()
        out[name] = {
            "edges": edges,
            "expected": [round(float(c / total), 6) for c in counts],
        }
    return out


def _counts(values: np.ndarray, edges: Sequence[float]) -> np.ndarray:
    idx = np.searchsorted(np.asarray(edges, dtype=float), values, side="left")
    return np.bincount(idx, minlength=len(edges) + 1).astype(float)


def psi(expected: ArrayLike, actual: ArrayLike) -> float:
    """PSI = sum((a - e) * ln(a / e)) over bins, shares floored at a small epsilon."""
    e = np.clip(np.asarray(expected, dtype=float), EPS, None)
    a = np.clip(np.asarray(actual, dtype=float), EPS, None)
    e, a = e / e.sum(), a / a.sum()
    return float(np.sum((a - e) * np.log(a / e)))


def chi_square_p(expected: Sequence[float], counts: np.ndarray) -> float:
    """Goodness-of-fit p-value of the real bin counts against the training shares."""
    from scipy.stats import chisquare

    e = np.clip(np.asarray(expected, dtype=float), EPS, None)
    e = e / e.sum() * counts.sum()
    return float(chisquare(counts, e).pvalue)


def psi_by_feature(
    bins: Mapping[str, Mapping[str, Sequence[float]]],
    plans: pd.DataFrame,
    min_days: int = MIN_PSI_DAYS,
) -> tuple[dict[str, float], dict[str, int], dict[str, float]]:
    """PSI per monitored feature with enough non-missing real values, the counts used, and the
    chi-square p-value of each shift."""
    scores: dict[str, float] = {}
    used: dict[str, int] = {}
    pvalues: dict[str, float] = {}
    for name, spec in bins.items():
        if name not in plans:
            continue
        values = pd.to_numeric(plans[name], errors="coerce").dropna().to_numpy(dtype=float)
        used[name] = int(values.size)
        if values.size < min_days:
            continue
        counts = _counts(values, spec["edges"])
        smoothed = counts + SMOOTHING
        scores[name] = round(psi(spec["expected"], smoothed / smoothed.sum()), 4)
        pvalues[name] = round(chi_square_p(spec["expected"], counts), 6)
    return scores, used, pvalues


# ---------------------------------------------------------------------------
# Rolling real accuracy
# ---------------------------------------------------------------------------


def _f(v: Any) -> float | None:
    if v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def rolling_accuracy(
    forecasts: Iterable[Mapping[str, Any]], actuals: Iterable[Mapping[str, Any]]
) -> dict[str, Any]:
    """MAE and 80% coverage of the latest forecast per (department, day) against approved real
    actuals. Callers pass only rows inside the window."""
    latest: dict[tuple[str, str], Mapping[str, Any]] = {}
    for f in forecasts:
        key = (str(f.get("department_id", "")), str(f["target_date"]))
        if key not in latest or str(f.get("created_at", "")) > str(
            latest[key].get("created_at", "")
        ):
            latest[key] = f
    errors: list[float] = []
    covered = 0
    for a in actuals:
        key = (str(a.get("department_id", "")), str(a["shift_date"]))
        match = latest.get(key)
        actual = _f(a.get("ot_labor_hours"))
        if match is None or actual is None:
            continue
        p10, p50, p90 = (_f(match.get(k)) for k in ("ot_p10", "ot_p50", "ot_p90"))
        if p10 is None or p50 is None or p90 is None:
            continue
        errors.append(abs(actual - p50))
        covered += int(p10 <= actual <= p90)
    n = len(errors)
    return {
        "days": n,
        "mae": round(sum(errors) / n, 3) if n else None,
        "coverage_80": round(covered / n, 3) if n else None,
    }


# ---------------------------------------------------------------------------
# One check
# ---------------------------------------------------------------------------


def card_holdout(card: Mapping[str, Any]) -> dict[str, float | None]:
    """MAE and coverage the card promises for its own feature set (holdout, simulated)."""
    metrics = card.get("metrics") or {}
    fs = card.get("feature_set", "full")
    sets = metrics.get("feature_sets") or {}
    holdout = sets.get(fs) or (metrics.get("regression") or {}).get("hgb_p50") or {}
    return {"mae": _f(holdout.get("mae")), "coverage_80": _f(holdout.get("coverage_80"))}


@dataclass
class Check:
    model_version: str
    feature_set: str
    status: Status
    psi: dict[str, float]
    real_mae: float | None
    real_coverage: float | None
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def reasons(self) -> list[str]:
        return list(self.details.get("reasons", []))

    def row(self) -> dict[str, Any]:
        return {
            "model_version": self.model_version,
            "feature_set": self.feature_set,
            "status": self.status,
            "psi": self.psi,
            "real_mae": self.real_mae,
            "real_coverage": self.real_coverage,
            "details": self.details,
        }


def run_check(
    *,
    model_version: str,
    feature_set: str,
    card: Mapping[str, Any],
    bins: Mapping[str, Mapping[str, Sequence[float]]],
    plans: pd.DataFrame,
    forecasts: Iterable[Mapping[str, Any]],
    actuals: Iterable[Mapping[str, Any]],
    bins_source: str = "card",
) -> Check:
    scores, used, pvalues = psi_by_feature(bins, plans)
    acc = rolling_accuracy(forecasts, actuals)
    ref = card_holdout(card)
    reasons: list[str] = []

    drifted = sorted(
        k for k, v in scores.items() if v > PSI_DRIFT and pvalues.get(k, 1.0) < DRIFT_P_VALUE
    )
    for name in drifted:
        reasons.append(
            f"PSI of {name} is {scores[name]:.3f} (above {PSI_DRIFT}, p = {pvalues[name]:.4f})"
        )

    degraded = False
    mae, cov = acc["mae"], acc["coverage_80"]
    if acc["days"] >= MIN_METRIC_DAYS:
        if mae is not None and ref["mae"] and mae > MAE_DEGRADED_RATIO * ref["mae"]:
            degraded = True
            reasons.append(
                f"real MAE {mae:.2f} h is more than {round((MAE_DEGRADED_RATIO - 1) * 100)}% "
                f"above the card value {ref['mae']:.2f} h"
            )
        if cov is not None and cov < COVERAGE_DEGRADED:
            degraded = True
            reasons.append(f"real 80% coverage {cov:.2f} is below {COVERAGE_DEGRADED}")

    notes: list[str] = []
    plan_days = len(plans)
    if not scores:
        notes.append(
            f"PSI not computed: {plan_days} real plan days in the last {PLAN_WINDOW_DAYS} "
            f"(needs {MIN_PSI_DAYS})"
        )
    if acc["days"] < MIN_METRIC_DAYS:
        notes.append(
            f"Rolling accuracy not judged: {acc['days']} real days with a forecast and an "
            f"approved log in the last {METRIC_WINDOW_DAYS} (needs {MIN_METRIC_DAYS})"
        )

    status: Status = "degraded" if degraded else "drift" if drifted else "ok"
    details = {
        "reasons": reasons,
        "notes": notes,
        "plan_days": plan_days,
        "plan_values": used,
        "psi_p_values": pvalues,
        "metric_days": acc["days"],
        "card_mae": ref["mae"],
        "card_coverage": ref["coverage_80"],
        "bins_source": bins_source,
        "thresholds": {
            "psi_drift": PSI_DRIFT,
            "drift_p_value": DRIFT_P_VALUE,
            "mae_ratio": MAE_DEGRADED_RATIO,
            "coverage_min": COVERAGE_DEGRADED,
        },
        "windows": {"plans_days": PLAN_WINDOW_DAYS, "metrics_days": METRIC_WINDOW_DAYS},
    }
    return Check(
        model_version=model_version,
        feature_set=feature_set,
        status=status,
        psi=scores,
        real_mae=mae,
        real_coverage=cov,
        details=details,
    )


# ---------------------------------------------------------------------------
# Synthetic drift (acceptance test and workflow dry run): never real data
# ---------------------------------------------------------------------------


def synthetic_plans(
    reference: pd.DataFrame,
    *,
    days: int = PLAN_WINDOW_DAYS,
    shift: Mapping[str, float] | None = None,
    seed: int = 7,
) -> pd.DataFrame:
    """Plans sampled from a simulated reference dataset, with monitored columns multiplied by
    `shift` (e.g. {"regular_patients": 1.4} for a shifted patient distribution)."""
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(reference), size=days, replace=len(reference) < days)
    out = reference.iloc[pick][[c for c in MONITORED if c in reference]].reset_index(drop=True)
    for name, factor in (shift or {}).items():
        if name in out:
            out[name] = np.round(pd.to_numeric(out[name], errors="coerce") * factor)
    return out


# ---------------------------------------------------------------------------
# Issue body
# ---------------------------------------------------------------------------


def issue_body(checks: Sequence[Check], *, synthetic: bool = False) -> str:
    lines = [
        "Weekly drift and accuracy check (SG-33). Aggregates only; no data rows.",
        "",
    ]
    if synthetic:
        lines += [
            "**Synthetic drill:** the plans below were sampled from simulated data with a "
            "shifted patient distribution to prove the alert path. Nothing real changed.",
            "",
        ]
    lines += [
        f"Thresholds: PSI above {PSI_DRIFT} on any input, with a significant shift "
        f"(chi-square p < {DRIFT_P_VALUE}), is drift; real MAE more than "
        f"{round((MAE_DEGRADED_RATIO - 1) * 100)}% above the model card, or 80% coverage below "
        f"{COVERAGE_DEGRADED}, is degraded. Model estimate, not a guarantee.",
    ]
    for c in checks:
        lines += [
            "",
            f"## `{c.model_version}` ({c.feature_set}): **{c.status}**",
            "",
        ]
        for r in c.reasons:
            lines.append(f"- {r}")
        for n in c.details.get("notes", []):
            lines.append(f"- _{n}_")
        lines += ["", "| Input | PSI |", "| --- | ---: |"]
        for name in MONITORED:
            value = c.psi.get(name)
            lines.append(f"| {name} | {'n/a' if value is None else f'{value:.3f}'} |")
        lines += [
            "",
            f"Rolling {METRIC_WINDOW_DAYS}-day real MAE: "
            f"{'n/a' if c.real_mae is None else f'{c.real_mae:.2f} h'} "
            f"(card {c.details.get('card_mae') or 'n/a'}); coverage: "
            f"{'n/a' if c.real_coverage is None else f'{c.real_coverage:.2f}'} over "
            f"{c.details.get('metric_days', 0)} days.",
        ]
    lines += [
        "",
        "Next steps: look at the Monitoring panel on the Model page; if inputs really changed, "
        "retrain on recent days (SG-29) and compare the candidate before activating anything.",
    ]
    return "\n".join(lines) + "\n"


def window_starts(today: dt.date) -> tuple[dt.date, dt.date]:
    return today - dt.timedelta(days=PLAN_WINDOW_DAYS), today - dt.timedelta(
        days=METRIC_WINDOW_DAYS
    )


# ---------------------------------------------------------------------------
# Database (service role through `sg ml monitor --env local|staging`)
# ---------------------------------------------------------------------------


def load_active(db_url: str) -> list[dict[str, Any]]:
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(db_url, row_factory=dict_row, connect_timeout=15) as conn:
        rows = conn.execute(
            "select version, feature_set, card from public.model_versions "
            "where status = 'active' order by feature_set"
        ).fetchall()
    return [dict(r) for r in rows]


def load_real(
    db_url: str, today: dt.date
) -> tuple[pd.DataFrame, list[dict[str, Any]], list[dict[str, Any]]]:
    """Real plans (last 4 weeks), forecasts and approved real actuals (last 14 days). Only the
    monitored columns and the numbers needed for MAE are read."""
    import psycopg
    from psycopg.rows import dict_row

    plans_since, metric_since = window_starts(today)
    cols = ", ".join(MONITORED)
    with psycopg.connect(db_url, row_factory=dict_row, connect_timeout=15) as conn:
        plans = conn.execute(
            f"select {cols} from public.shift_plans where source = 'real' "
            "and plan_date > %s and plan_date <= %s",
            (plans_since, today),
        ).fetchall()
        forecasts = conn.execute(
            "select department_id::text, target_date::text, ot_p10, ot_p50, ot_p90, "
            "created_at::text from public.forecasts where target_date > %s and target_date <= %s",
            (metric_since, today),
        ).fetchall()
        actuals = conn.execute(
            "select department_id::text, shift_date::text, ot_labor_hours "
            "from public.shift_actuals where source = 'real' and status = 'approved' "
            "and shift_date > %s and shift_date <= %s",
            (metric_since, today),
        ).fetchall()
    return (
        pd.DataFrame([dict(r) for r in plans], columns=list(MONITORED)),
        [dict(r) for r in forecasts],
        [dict(r) for r in actuals],
    )


def store(db_url: str, check: Check) -> str:
    import psycopg
    from psycopg.types.json import Jsonb

    row = check.row()
    with psycopg.connect(db_url, connect_timeout=15) as conn:
        got = conn.execute(
            "insert into public.model_monitoring (model_version, feature_set, psi, real_mae, "
            "real_coverage, status, details) values (%s, %s, %s, %s, %s, %s, %s) "
            "returning id::text",
            (
                row["model_version"],
                row["feature_set"],
                Jsonb(row["psi"]),
                row["real_mae"],
                row["real_coverage"],
                row["status"],
                Jsonb(row["details"]),
            ),
        ).fetchone()
        conn.commit()
    return str(got[0]) if got else ""
