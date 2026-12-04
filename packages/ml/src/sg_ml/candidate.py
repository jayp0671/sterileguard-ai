"""Weekly retrain report (SG-30 Part B): a Markdown issue body comparing candidate runs with the
active model. Metrics, gates and SHAP feature names only: no data rows. Activation stays manual.
"""

from __future__ import annotations

from typing import Any

Metrics = dict[str, Any]


def _num(value: Any, digits: int = 3) -> str:
    if value is None:
        return "n/a"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def summary(metrics: Metrics) -> dict[str, Any]:
    """The headline numbers from a run's or a model card's metrics."""
    reg = metrics.get("regression", {})
    p50 = reg.get("hgb_p50", {})
    cls = metrics.get("classification", {}).get("hgb_classifier", {})
    return {
        "mae": p50.get("mae"),
        "rmse": p50.get("rmse"),
        "coverage_80": p50.get("coverage_80"),
        "macro_f1": cls.get("macro_f1"),
        "recall_high": cls.get("recall_high"),
    }


COLUMNS = ("mae", "rmse", "coverage_80", "macro_f1", "recall_high")


def metrics_table(runs: list[Metrics], active: dict[str, Metrics]) -> str:
    """One row per candidate run and, under it, the active model of the same feature set."""
    head = "| Model | Feature set | MAE | RMSE | 80% coverage | Macro F1 | Recall (high) |"
    lines = [head, "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for run in runs:
        fs = run["feature_set"]
        s = summary(run["metrics"])
        lines.append(
            f"| candidate `{run['run_id']}` | {fs} | "
            + " | ".join(_num(s[c]) for c in COLUMNS)
            + " |"
        )
        if fs in active:
            a = summary(active[fs].get("metrics", {}))
            lines.append(
                f"| active `{active[fs].get('version', '?')}` | {fs} | "
                + " | ".join(_num(a[c]) for c in COLUMNS)
                + " |"
            )
    return "\n".join(lines)


def gates_table(run: Metrics) -> str:
    gates = run.get("gates") or []
    if not gates:
        return "_Gates not evaluated._"
    lines = ["| Gate | Required | Result | Value | Threshold |", "| --- | --- | --- | --- | --- |"]
    for g in gates:
        lines.append(
            f"| {g['name']} | {'yes' if g.get('required') else 'no'} | "
            f"{'pass' if g.get('passed') else 'FAIL'} | {_num(g.get('value'))} | "
            f"{g.get('threshold')} |"
        )
    return "\n".join(lines)


def shap_diff(candidate: list[dict[str, Any]], active: list[dict[str, Any]]) -> str:
    """Top 10 features by mean |SHAP| with their rank in the active model."""
    old_rank = {f["feature"]: i + 1 for i, f in enumerate(active[:10])}
    lines = ["| Rank | Feature | Mean abs SHAP (h) | Active rank |", "| ---: | --- | ---: | ---: |"]
    for i, f in enumerate(candidate[:10], start=1):
        was = old_rank.get(f["feature"])
        lines.append(
            f"| {i} | {f['feature']} | {_num(f.get('mean_abs_shap'))} | "
            f"{was if was is not None else 'new'} |"
        )
    dropped = [f for f in old_rank if f not in {c["feature"] for c in candidate[:10]}]
    if dropped:
        lines.append("")
        lines.append(f"Left the top 10: {', '.join(sorted(dropped))}.")
    return "\n".join(lines)


def issue_body(runs: list[Metrics], active: dict[str, Metrics], registered: dict[str, str]) -> str:
    """registered: run_id -> registered version (only runs whose gates passed)."""
    out = [
        "Weekly retrain (SG-30). **Nothing was activated.** A platform admin reviews this and "
        "activates in the app (Model page) or with `sg ml activate --version <v> --env staging`.",
        "",
        "Model estimate, not a guarantee. Metrics are on the simulated holdout; real-day "
        "metrics appear once enough real days are imported (SG-29).",
        "",
        "## Metrics vs the active model",
        "",
        metrics_table(runs, active),
    ]
    for run in runs:
        version = registered.get(run["run_id"])
        state = f"registered as candidate `{version}`" if version else "not registered"
        out += [
            "",
            f"## `{run['run_id']}` ({run['feature_set']}): {state}",
            "",
            "### Activation gates",
            "",
            gates_table(run),
            "",
            "### SHAP top 10",
            "",
            shap_diff(
                run.get("shap_global") or [],
                (active.get(run["feature_set"], {}).get("shap_global_top10") or []),
            ),
        ]
    return "\n".join(out) + "\n"


def active_cards(db_url: str) -> dict[str, Metrics]:
    """The active version per feature set with its metrics and SHAP top 10 (service DB URL)."""
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(db_url, row_factory=dict_row, connect_timeout=15) as conn:
        rows = conn.execute(
            "select version, feature_set, metrics, card -> 'shap_global_top10' as shap "
            "from public.model_versions where status = 'active'"
        ).fetchall()
    return {
        r["feature_set"]: {
            "version": r["version"],
            "metrics": r["metrics"] or {},
            "shap_global_top10": r["shap"] or [],
        }
        for r in rows
    }
