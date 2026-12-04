"""Sim-to-real evaluation (SG-29, plan §10.0 and §12.3).

Three ways to forecast real days, all scored on the same time-ordered holdout of real days:

  a. sim only: the production recipe (monotone gradient boosting with an 80% band) trained on
     simulated days only.
  b. real only: Ridge and a shallow, regularized gradient boosting model trained on the earlier
     real days. Hyperparameters are chosen by time-series cross-validation on those days, and
     the 80% band comes from the out-of-fold residual quantiles.
  c. sim + real: the production recipe trained on simulated days plus the earlier real days
     with weight w; w is chosen by time-series cross-validation on the real training days.

Metrics: MAE, RMSE, 80% coverage, mean band width, bias (mean predicted minus actual) and
residuals (actual minus predicted) by weekday, for the full and the core feature sets.

Everything here is a pure function of dataframes: no database, no files. With no real data
the notebook uses synthetic_standin(), a later slice of simulated days with added noise, and
says so. Never commit outputs computed on real days.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline

from sg_ml import evaluate
from sg_ml.features import (
    FEATURE_SETS,
    TARGET,
    WEEKDAYS,
    FeatureContext,
    add_features,
    build_matrix,
    monotone_constraints,
)
from sg_ml.models import (
    DEFAULT_PARAMS,
    QUANTILES,
    _tree_order,
    combine_quantiles,
    hgb_regressor,
    jitter_target,
    linear_preprocessor,
    tree_preprocessor,
)

HOLDOUT_SHARE = 0.2
MIN_HOLDOUT = 5
CV_SPLITS = 3
RIDGE_ALPHAS = tuple(float(a) for a in np.logspace(-2, 3, 11))
# Shallow, regularized boosting for ~30 real days: depth-2 trees, few iterations, strong L2.
SHALLOW_GRID: tuple[dict[str, Any], ...] = tuple(
    {"max_iter": it, "learning_rate": 0.05, "l2_regularization": l2}
    for it in (25, 50, 100)
    for l2 in (1.0, 10.0)
)
REAL_WEIGHTS = (1.0, 5.0, 20.0, 50.0, 200.0)
STANDIN_LABEL = "SYNTHETIC STAND-IN (simulated days with added noise), not real data"


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------


def synthetic_standin(
    sim: pd.DataFrame,
    n_days: int = 40,
    *,
    noise_sd: float = 1.5,
    bias: float = 1.0,
    seed: int = 29,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(simulated days before the slice, stand-in 'real' days).

    The stand-in is the last n_days simulated dates, relabelled source = 'real', with
    overtime = max(0, simulated + bias + N(0, noise_sd)). The simulated part keeps only the
    earlier dates, so no stand-in day (or its carryover sequence tail) is ever trained on as
    simulated. Synthetic only: this is not, and must never be presented as, real data."""
    sim = sim.copy()
    sim["date"] = pd.to_datetime(sim["date"])
    dates = np.sort(sim["date"].unique())
    if len(dates) <= n_days:
        raise ValueError(f"need more than {n_days} simulated dates for a stand-in")
    cut = dates[-n_days]
    before = sim[sim["date"] < cut].reset_index(drop=True)
    stand = sim[sim["date"] >= cut].sort_values("date").reset_index(drop=True)
    rng = np.random.default_rng(seed)
    y = stand[TARGET].astype(float).to_numpy()
    stand[TARGET] = np.round(np.clip(y + bias + rng.normal(0, noise_sd, len(y)), 0, None), 2)
    stand["source"] = "real"
    stand["dataset_id"] = None
    return before, stand


def load_real_csv(path: Path, settings: dict[str, Any] | None = None) -> pd.DataFrame:
    """A private CSV of real days (never committed), validated by the canonical schema."""
    from sg_sim.calibrate import load_real

    df = load_real(path, None, settings or {})
    if df.empty:
        raise ValueError(f"{path.name} has no rows")
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df["source"] = "real"
    if "department_id" not in df.columns:
        df["department_id"] = "real"
    return df.sort_values("date").reset_index(drop=True)


@dataclass
class Prepared:
    sim: pd.DataFrame  # featurized simulated days with a target
    real_train: pd.DataFrame  # earlier real days
    real_holdout: pd.DataFrame  # later real days, never seen by any fit or CV


def prepare(
    sim: pd.DataFrame,
    real: pd.DataFrame,
    ctx: FeatureContext,
    settings: dict[str, Any] | None = None,
    *,
    holdout_share: float = HOLDOUT_SHARE,
    min_holdout: int = MIN_HOLDOUT,
) -> Prepared:
    """Features for both sources and a strictly time-ordered split of the real days."""
    S = add_features(sim, ctx, settings).reset_index(drop=True)
    S = S[S[TARGET].notna()].reset_index(drop=True)
    if pd.to_datetime(real["date"]).duplicated().any():
        raise ValueError("real days must have one row per date")
    R = add_features(real.reset_index(drop=True), ctx, settings)
    R = R[R[TARGET].notna()].copy()
    R["date"] = pd.to_datetime(R["date"])
    R = R.sort_values("date", kind="stable").reset_index(drop=True)
    n_ho = max(min_holdout, math.ceil(len(R) * holdout_share))
    if len(R) - n_ho < 2 * CV_SPLITS:
        raise ValueError(
            f"{len(R)} real days leave too few for training after a {n_ho}-day holdout"
        )
    return Prepared(S, R.iloc[:-n_ho].reset_index(drop=True), R.iloc[-n_ho:].reset_index(drop=True))


def ts_folds(n: int, n_splits: int = CV_SPLITS) -> list[tuple[np.ndarray, np.ndarray]]:
    """TimeSeriesSplit over rows already sorted by date: every fold validates on later days."""
    k = max(2, min(n_splits, n // 4))
    return [(tr, va) for tr, va in TimeSeriesSplit(n_splits=k).split(np.arange(n))]


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def metrics(y: Sequence[float] | np.ndarray, band: np.ndarray) -> dict[str, float]:
    """MAE, RMSE, 80% coverage and width (from the shared evaluator) plus bias = mean(p50 - y):
    positive means the forecast runs high."""
    yv = np.asarray(y, dtype=float)
    out = evaluate.regression_metrics(yv, band[:, 1], band)
    keep = {k: out[k] for k in ("mae", "rmse", "coverage_80", "mean_width_80")}
    keep["bias"] = round(float((band[:, 1] - yv).mean()), 4)
    keep["n"] = len(yv)
    return keep


def residuals_by_weekday(
    dates: Sequence[Any] | pd.Series, y: np.ndarray, p50: np.ndarray
) -> pd.DataFrame:
    """Per weekday: days, mean residual (actual - predicted), MAE."""
    d = pd.to_datetime(pd.Series(dates)).dt.day_of_week.to_numpy()
    res = np.asarray(y, dtype=float) - np.asarray(p50, dtype=float)
    rows = []
    for i, name in enumerate(WEEKDAYS):
        m = d == i
        if m.any():
            rows.append(
                {
                    "weekday": name,
                    "n": int(m.sum()),
                    "mean_residual": round(float(res[m].mean()), 4),
                    "mae": round(float(np.abs(res[m]).mean()), 4),
                }
            )
    return pd.DataFrame(rows, columns=["weekday", "n", "mean_residual", "mae"])


@dataclass
class OptionResult:
    option: str  # a | b | c
    model: str
    feature_set: str
    metrics: dict[str, float]
    by_weekday: pd.DataFrame
    band: np.ndarray  # (n_holdout, 3): p10, p50, p90
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return f"{self.option}: {self.model}"


def _result(
    option: str,
    model: str,
    feature_set: str,
    P: Prepared,
    band: np.ndarray,
    details: dict[str, Any],
) -> OptionResult:
    y = P.real_holdout[TARGET].astype(float).to_numpy()
    return OptionResult(
        option,
        model,
        feature_set,
        metrics(y, band),
        residuals_by_weekday(P.real_holdout["date"], y, band[:, 1]),
        band,
        details,
    )


# ---------------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------------


def _weighted_band(
    X: pd.DataFrame,
    y: pd.Series,
    w: np.ndarray | None,
    names: Sequence[str],
    params: dict[str, Any],
    seed: int,
) -> list[Pipeline]:
    """p10, central (squared error), p90 pipelines, as in QuantileModel (ADR-0005), with
    optional sample weights."""
    yj = jitter_target(y, seed)
    pipes = []
    for q in QUANTILES:
        if q == 0.5:
            pipe = hgb_regressor(names, params, seed)
            target = y
        else:
            pipe = hgb_regressor(names, params, seed, quantile=q)
            target = yj
        fit_kw = {} if w is None else {"model__sample_weight": w}
        pipes.append(pipe.fit(X, target, **fit_kw))
    return pipes


def _predict_band(pipes: list[Pipeline], X: pd.DataFrame) -> np.ndarray:
    return combine_quantiles([p.predict(X) for p in pipes])


def option_a(
    P: Prepared, names: Sequence[str], params: dict[str, Any], seed: int
) -> tuple[np.ndarray, dict[str, Any]]:
    X, y = build_matrix(P.sim, names), P.sim[TARGET].astype(float)
    pipes = _weighted_band(X, y, None, names, params, seed)
    return _predict_band(pipes, build_matrix(P.real_holdout, names)), {"sim_rows": len(X)}


def _ridge(names: Sequence[str], alpha: float) -> Pipeline:
    return Pipeline([("pre", linear_preprocessor(names)), ("model", Ridge(alpha=alpha))])


def _shallow_gbm(names: Sequence[str], cfg: dict[str, Any], n: int, seed: int) -> Pipeline:
    order = _tree_order(names)
    model = HistGradientBoostingRegressor(
        loss="squared_error",
        max_depth=2,
        min_samples_leaf=max(3, n // 8),
        early_stopping=False,
        monotonic_cst=monotone_constraints(order),
        categorical_features=None,
        random_state=seed,
        **cfg,
    )
    return Pipeline([("pre", tree_preprocessor(names)), ("model", model)])


def _cv_select(
    build: Any, candidates: Sequence[Any], X: pd.DataFrame, y: pd.Series
) -> tuple[Any, float, np.ndarray]:
    """The candidate with the lowest time-series CV MAE, that MAE, and its out-of-fold
    residuals (actual - predicted) on the validation days."""
    folds = ts_folds(len(X))
    best: tuple[Any, float, np.ndarray] | None = None
    for cand in candidates:
        res: list[np.ndarray] = []
        for tr, va in folds:
            m = build(cand, len(tr)).fit(X.iloc[tr], y.iloc[tr])
            pred = np.clip(m.predict(X.iloc[va]), 0, None)
            res.append(y.iloc[va].to_numpy() - pred)
        r = np.concatenate(res)
        mae = float(np.abs(r).mean())
        if best is None or mae < best[1]:
            best = (cand, mae, r)
    assert best is not None
    return best


def _residual_band(p50: np.ndarray, residuals: np.ndarray) -> np.ndarray:
    lo, hi = np.quantile(residuals, [QUANTILES[0], QUANTILES[-1]])
    p50 = np.clip(p50, 0, None)
    return np.column_stack(
        [np.clip(np.minimum(p50 + lo, p50), 0, None), p50, np.maximum(p50 + hi, p50)]
    )


def option_b(
    P: Prepared, names: Sequence[str], seed: int
) -> dict[str, tuple[np.ndarray, dict[str, Any]]]:
    X, y = build_matrix(P.real_train, names), P.real_train[TARGET].astype(float)
    Xh = build_matrix(P.real_holdout, names)
    out: dict[str, tuple[np.ndarray, dict[str, Any]]] = {}

    alpha, cv_mae, res = _cv_select(lambda a, _n: _ridge(names, a), RIDGE_ALPHAS, X, y)
    ridge = _ridge(names, alpha).fit(X, y)
    out["ridge"] = (
        _residual_band(ridge.predict(Xh), res),
        {"alpha": alpha, "cv_mae": round(cv_mae, 4), "real_train_days": len(X)},
    )

    cfg, cv_mae, res = _cv_select(lambda c, n: _shallow_gbm(names, c, n, seed), SHALLOW_GRID, X, y)
    gbm = _shallow_gbm(names, cfg, len(X), seed).fit(X, y)
    out["shallow_gbm"] = (
        _residual_band(gbm.predict(Xh), res),
        {**cfg, "max_depth": 2, "cv_mae": round(cv_mae, 4), "real_train_days": len(X)},
    )
    return out


def option_c(
    P: Prepared,
    names: Sequence[str],
    params: dict[str, Any],
    seed: int,
    weights: Sequence[float] = REAL_WEIGHTS,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Simulated days (weight 1) plus earlier real days (weight w); w by time-series CV on the
    real training days, scored with the central estimate."""
    Xs, ys = build_matrix(P.sim, names), P.sim[TARGET].astype(float)
    Xr, yr = build_matrix(P.real_train, names), P.real_train[TARGET].astype(float)
    cv: dict[float, float] = {}
    for w in weights:
        errs: list[np.ndarray] = []
        for tr, va in ts_folds(len(Xr)):
            X = pd.concat([Xs, Xr.iloc[tr]], ignore_index=True)
            y = pd.concat([ys, yr.iloc[tr]], ignore_index=True)
            sw = np.concatenate([np.ones(len(Xs)), np.full(len(tr), float(w))])
            m = hgb_regressor(names, params, seed).fit(X, y, model__sample_weight=sw)
            errs.append(yr.iloc[va].to_numpy() - np.clip(m.predict(Xr.iloc[va]), 0, None))
        cv[float(w)] = round(float(np.abs(np.concatenate(errs)).mean()), 4)
    best_w = min(cv, key=lambda k: (cv[k], k))
    X = pd.concat([Xs, Xr], ignore_index=True)
    y = pd.concat([ys, yr], ignore_index=True)
    sw = np.concatenate([np.ones(len(Xs)), np.full(len(Xr), best_w)])
    pipes = _weighted_band(X, y, sw, names, params, seed)
    band = _predict_band(pipes, build_matrix(P.real_holdout, names))
    return band, {"w": best_w, "cv_mae_by_w": cv, "sim_rows": len(Xs), "real_train_days": len(Xr)}


def compare(
    sim: pd.DataFrame,
    real: pd.DataFrame,
    ctx: FeatureContext,
    *,
    settings: dict[str, Any] | None = None,
    feature_sets: Sequence[str] = ("full", "core"),
    params: dict[str, Any] | None = None,
    weights: Sequence[float] = REAL_WEIGHTS,
    seed: int = 42,
    holdout_share: float = HOLDOUT_SHARE,
) -> list[OptionResult]:
    """Options a, b (Ridge and shallow GBM) and c for each feature set, on one real holdout."""
    P = prepare(sim, real, ctx, settings, holdout_share=holdout_share)
    params = dict(params or DEFAULT_PARAMS)
    out: list[OptionResult] = []
    for fs in feature_sets:
        names = list(FEATURE_SETS[fs])
        band, det = option_a(P, names, params, seed)
        out.append(_result("a", "sim only (GBM band)", fs, P, band, det))
        for model, (band, det) in option_b(P, names, seed).items():
            label = "real only (Ridge)" if model == "ridge" else "real only (shallow GBM)"
            out.append(_result("b", label, fs, P, band, det))
        band, det = option_c(P, names, params, seed, weights)
        out.append(_result("c", "sim + real (weighted GBM band)", fs, P, band, det))
    return out


def holdout_range(sim: pd.DataFrame, real: pd.DataFrame, ctx: FeatureContext) -> dict[str, Any]:
    """Sizes and date range of the split compare() uses (for the notebook header)."""
    P = prepare(sim, real, ctx)
    return {
        "sim_days": len(P.sim),
        "real_train_days": len(P.real_train),
        "real_holdout_days": len(P.real_holdout),
        "holdout_from": P.real_holdout["date"].min().date().isoformat(),
        "holdout_to": P.real_holdout["date"].max().date().isoformat(),
    }


def summary(results: Sequence[OptionResult]) -> pd.DataFrame:
    """One row per option and feature set: the headline metrics."""
    rows = [
        {"option": r.option, "model": r.model, "feature_set": r.feature_set, **r.metrics}
        for r in results
    ]
    return pd.DataFrame(rows)


def weekday_table(results: Sequence[OptionResult]) -> pd.DataFrame:
    frames = [
        r.by_weekday.assign(option=r.option, model=r.model, feature_set=r.feature_set)
        for r in results
    ]
    return pd.concat(frames, ignore_index=True)[
        ["option", "model", "feature_set", "weekday", "n", "mean_residual", "mae"]
    ]
