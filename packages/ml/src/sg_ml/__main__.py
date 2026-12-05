"""python -m sg_ml {train,compare,notebook,explain,model-card,...}. Called by `sg ml ...`."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from sg_ml.data import REPORTS_DIR, ROOT, RUNS_DIR, SIM_DIR

NL = chr(10)
NOTEBOOK_DIR = Path(__file__).resolve().parents[2] / "notebooks"


def _train(args: argparse.Namespace) -> int:
    from sg_ml.data import config_for, load_dataset
    from sg_ml.features import FeatureContext
    from sg_ml.train import save_run, train

    df, meta = load_dataset(args.dataset)
    ctx = FeatureContext.from_config(config_for(meta))
    t0 = time.time()
    result = train(
        df, meta, ctx, args.feature_set, args.seed, tune_trials=args.trials if args.tune else 0
    )
    out = save_run(result, Path(args.runs_dir))
    m = result.run["metrics"]
    print(
        json.dumps(
            {
                "run_id": result.run["run_id"],
                "run_dir": str(out.relative_to(ROOT) if out.is_relative_to(ROOT) else out),
                "seconds": round(time.time() - t0, 1),
                "mae": m["regression"]["hgb_p50"]["mae"],
                "coverage_80": m["regression"]["hgb_p50"]["coverage_80"],
                "vs_best_baseline": m["improvement_vs_best_baseline"],
                "feature_sets": {k: v["mae"] for k, v in m["feature_sets"].items()},
            }
        )
    )
    return 0


def _evaluate(args: argparse.Namespace) -> int:
    """Run the activation gates on a run; write them into metrics.json and the report."""
    import joblib

    from sg_ml import gates
    from sg_ml.data import load_dataset

    run_dir = Path(args.runs_dir) / args.run
    run = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    artifact = joblib.load(run_dir / "artifact.joblib")
    df, _ = load_dataset(run["dataset_ids"][0], Path(args.sim_dir))
    results = gates.run_gates(run, artifact, df)
    ok = gates.passed(results)
    run["gates"] = [r.to_dict() for r in results]
    run["gates_passed"] = ok
    (run_dir / "metrics.json").write_text(json.dumps(run, indent=2, default=str), encoding="utf-8")
    report = Path(args.reports_dir) / f"{run['run_id']}.md"
    if report.exists():
        text = report.read_text(encoding="utf-8").split("\n## Activation gates")[0]
        verdict = "PASSED" if ok else "FAILED"
        report.write_text(
            f"{text.rstrip()}\n\n## Activation gates: {verdict}\n\n{gates.table(results)}\n",
            encoding="utf-8",
        )
    if args.json:
        summary = {"run_id": run["run_id"], "gates_passed": ok, "gates": run["gates"]}
        print(json.dumps(summary, default=str))
    else:
        print(gates.table(results))
        print(f"\ngates {'passed' if ok else 'FAILED'} for {run['run_id']}")
    return 0 if ok else 1


def _compare(args: argparse.Namespace) -> int:
    from sg_ml.train import load_runs

    rows = []
    for run in load_runs(Path(args.runs_dir)):
        reg = run["metrics"]["regression"]
        rows.append(
            {
                "run_id": run["run_id"],
                "feature_set": run["feature_set"],
                "tuned": run["tuned"],
                "mae": reg["hgb_p50"]["mae"],
                "rmse": reg["hgb_p50"]["rmse"],
                "coverage_80": reg["hgb_p50"]["coverage_80"],
                "best_baseline_mae": min(
                    v["mae"] for k, v in reg.items() if k.startswith("baseline_")
                ),
                "macro_f1": run["metrics"]["classification"]["hgb_classifier"]["macro_f1"],
            }
        )
    if args.json:
        print(json.dumps(rows))
        return 0
    if not rows:
        print("no runs yet: sg ml train")
        return 0
    cols = list(rows[0])
    widths = {c: max(len(c), *(len(str(r[c])) for r in rows)) for c in cols}
    print("  ".join(c.ljust(widths[c]) for c in cols))
    for r in rows:
        print("  ".join(str(r[c]).ljust(widths[c]) for c in cols))
    return 0


def _notebook(args: argparse.Namespace) -> int:
    import nbformat
    from nbclient import NotebookClient

    matches = sorted(NOTEBOOK_DIR.glob(f"{args.run}*.ipynb"))
    if not matches:
        print(f"no notebook {args.run}* in {NOTEBOOK_DIR}", file=sys.stderr)
        return 1
    for path in matches:
        nb = nbformat.read(path, as_version=4)  # type: ignore[no-untyped-call]
        # Notebooks read SG_ML_DATASET / SG_ML_RUN from the environment (CI uses a fixture).
        NotebookClient(
            nb,
            timeout=args.timeout,
            kernel_name="python3",
            resources={"metadata": {"path": str(NOTEBOOK_DIR)}},
        ).execute()
        if args.save:
            nbformat.write(nb, path)  # type: ignore[no-untyped-call]
        print(json.dumps({"notebook": path.name, "cells": len(nb.cells), "ok": True}))
    return 0


def _freeze_thresholds(args: argparse.Namespace) -> int:
    """Freeze burden thresholds from approved real days (SG-29). Writes only with --apply."""
    from sg_ml import thresholds as th

    db = os.environ.get("SG_ML_DB_URL")
    if not db:
        raise SystemExit("missing SG_ML_DB_URL: run through `sg ml freeze-thresholds --env ...`")
    try:
        frozen = th.freeze_thresholds(
            th.load_real_overtime(db, args.department), method=args.method, min_days=args.min_days
        )
    except th.ThresholdError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    value = frozen.to_settings()
    out: dict[str, Any] = {"department": args.department, "burden_thresholds": value}
    if not args.apply:
        out["written"] = False
        out["note"] = "dry run: add --apply to write departments.settings.burden_thresholds"
    elif th.already_frozen(th.current_settings(db, args.department)) and not args.force:
        print(
            json.dumps({"error": "real thresholds are already frozen; --force replaces them"}),
            file=sys.stderr,
        )
        return 1
    else:
        th.write_settings(db, args.department, value)
        out["written"] = True
    print(json.dumps(out, default=str))
    return 0


def _backend() -> Any:
    """Service-role registry backend. `sg ml` sets these from the sg db guards (never prod)."""
    from sg_ml.registry import PostgresBackend

    missing = [
        v
        for v in ("SG_ML_DB_URL", "SG_ML_SUPABASE_URL", "SG_ML_SERVICE_KEY")
        if not os.environ.get(v)
    ]
    if missing:
        raise SystemExit(
            f"missing {', '.join(missing)}: run through `sg ml ... --env local|staging`"
        )
    return PostgresBackend(
        os.environ["SG_ML_DB_URL"],
        os.environ["SG_ML_SUPABASE_URL"],
        os.environ["SG_ML_SERVICE_KEY"],
        os.environ.get("SG_ML_BUCKET", "models"),
    )


def _register(args: argparse.Namespace) -> int:
    from sg_ml.registry import register

    reg = register(Path(args.runs_dir) / args.run, _backend())
    print(
        json.dumps(
            {"version": reg.version, "artifact_path": reg.artifact_path, **reg.row}, default=str
        )
    )
    return 0


def _activate(args: argparse.Namespace) -> int:
    from sg_ml.registry import RegistryError

    try:
        row = _backend().activate(args.version, os.environ.get("SG_ML_ACTOR") or None)
    except RegistryError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(row, default=str))
    return 0


def _rollback(args: argparse.Namespace) -> int:
    from sg_ml.registry import RegistryError

    try:
        row = _backend().rollback(args.feature_set, os.environ.get("SG_ML_ACTOR") or None)
    except RegistryError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(row, default=str))
    return 0


def _models(args: argparse.Namespace) -> int:
    print(json.dumps(_backend().list(), default=str))
    return 0


def _candidate_report(args: argparse.Namespace) -> int:
    """Markdown issue body for the weekly retrain (SG-30); never activates anything."""
    from sg_ml import candidate

    runs = [
        json.loads((Path(args.runs_dir) / r / "metrics.json").read_text(encoding="utf-8"))
        for r in args.run
    ]
    registered = dict(pair.split("=", 1) for pair in args.registered)
    db_url = os.environ.get("SG_ML_DB_URL")
    active = candidate.active_cards(db_url) if db_url else {}
    body = candidate.issue_body(runs, active, registered)
    Path(args.out).write_text(body, encoding="utf-8")
    print(json.dumps({"out": args.out, "runs": len(runs), "registered": len(registered)}))
    return 0


def _load_run(args: argparse.Namespace) -> tuple[Path, dict[str, Any]]:
    run_dir = Path(args.runs_dir) / args.run
    if not (run_dir / "metrics.json").exists():
        raise SystemExit(f"no run {args.run} under {args.runs_dir}")
    return run_dir, json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))


def _explain(args: argparse.Namespace) -> int:
    """SHAP drivers for one holdout day of a run, with the plain-language sentences (SG-14)."""
    import joblib

    from sg_ml.data import load_dataset
    from sg_ml.driver_text import sentence
    from sg_ml.explain import OTHER, Explainer
    from sg_ml.features import TARGET, FeatureContext, add_features, build_matrix
    from sg_ml.train import time_split

    run_dir, run = _load_run(args)
    artifact = joblib.load(run_dir / "artifact.joblib")
    df, _ = load_dataset(run["dataset_ids"][0], Path(args.sim_dir))
    ctx = FeatureContext.from_dict(artifact["context"])
    feats = add_features(df, ctx).reset_index(drop=True)
    feats = feats[feats[TARGET].notna()].reset_index(drop=True)
    _, ho, _ = time_split(feats)
    holdout = feats[ho].reset_index(drop=True)
    if not 0 <= args.row < len(holdout):
        raise SystemExit(f"--row must be 0..{len(holdout) - 1}")
    names = list(artifact["feature_list"])
    X = build_matrix(holdout.iloc[[args.row]], names)
    exp = Explainer(artifact["pipeline_p50"], names).explain(X, top_n=args.top)
    drivers = []
    for d in exp.drivers:
        text = None
        if d.feature != OTHER:
            try:
                text = sentence(d.feature, d.value, d.contribution_hours)[2]
            except KeyError:
                text = None
        drivers.append({**d.to_dict(), "sentence": text})
    row = holdout.iloc[args.row]
    print(
        json.dumps(
            {
                "run_id": run["run_id"],
                "row": args.row,
                "date": str(row.get("date", "")),
                "actual_ot_hours": round(float(row[TARGET]), 3),
                "expected_value": round(exp.expected_value, 3),
                "prediction": round(exp.prediction, 3),
                "drivers": drivers,
                "label": "Model estimate, not a guarantee.",
            },
            default=str,
        )
    )
    return 0


def _model_card(args: argparse.Namespace) -> int:
    """The registry card for a run (as `sg ml register` would store it), as JSON and Markdown."""
    import datetime as dt

    from sg_ml.registry import build_card

    run_dir, run = _load_run(args)
    now = dt.datetime.now(dt.UTC).isoformat()
    card = build_card(run, version="(not registered)", created_at=now)
    limitations = card["limitations"]
    limits = limitations if isinstance(limitations, list) else [limitations]
    card.pop("feature_bins", None)
    reg = card["metrics"]["regression"].get("hgb_p50", {})
    lines = [
        f"# Model card: run {run['run_id']}",
        "",
        f"- Feature set: {card['feature_set']} ({len(card['features'])} features known by 7:00 AM)",
        f"- Datasets: {', '.join(card['datasets'])} (simulated)",
        f"- Holdout MAE: {reg.get('mae')} h, 80% coverage: {reg.get('coverage_80')}",
        f"- Improvement vs best baseline: {card['metrics']['improvement_vs_best_baseline']}",
        f"- Thresholds ({card['thresholds_source']}): {card['thresholds']}",
        f"- Gates passed: {card['gates_passed']}",
        "",
        "## Intended use",
        "",
        str(card["intended_use"]),
        "",
        "## Limitations",
        "",
        *[f"- {x}" for x in limits],
        "",
        "## Top drivers (mean |SHAP|, hours)",
        "",
        *[f"- {d['feature']}: {d['mean_abs_shap']}" for d in card["shap_global_top10"]],
        "",
        "Model estimate, not a guarantee. Academic prototype with HIPAA-style safeguards.",
    ]
    (run_dir / "model_card.json").write_text(
        json.dumps(card, indent=2, default=str), encoding="utf-8"
    )
    (run_dir / "model_card.md").write_text(NL.join(lines) + NL, encoding="utf-8")
    summary = {"run_id": run["run_id"], "markdown": str(run_dir / "model_card.md")}
    print(json.dumps({**summary, "gates_passed": card["gates_passed"]}))
    return 0


def _monitor(args: argparse.Namespace) -> int:
    """Weekly drift and accuracy check (SG-33). Writes a Markdown issue body and prints the
    worst status; stores one row per active model unless --synthetic-drift or --no-store."""
    import datetime as dt

    import pandas as pd

    from sg_ml import monitoring as mon
    from sg_ml.data import load_dataset

    def reference_bins() -> dict[str, Any] | None:
        try:
            ref, _ = load_dataset(args.reference)
        except FileNotFoundError:
            return None
        return mon.feature_bins(ref)

    today = dt.date.fromisoformat(args.today) if args.today else dt.datetime.now(dt.UTC).date()
    checks: list[mon.Check] = []
    stored: list[str] = []
    skipped: list[str] = []
    if args.synthetic_drift:
        ref, _ = load_dataset(args.reference)
        drill_bins = mon.feature_bins(ref)
        plans = mon.synthetic_plans(ref, shift={"regular_patients": args.shift})
        checks.append(
            mon.run_check(
                model_version="synthetic-drill",
                feature_set="full",
                card={},
                bins=drill_bins,
                plans=plans,
                forecasts=[],
                actuals=[],
                bins_source="reference",
            )
        )
    else:
        db_url = os.environ.get("SG_ML_DB_URL")
        if not db_url:
            raise SystemExit(
                "missing SG_ML_DB_URL: run through `sg ml monitor --env local|staging`"
            )
        plans, forecasts, actuals = mon.load_real(db_url, today)
        fallback: dict[str, Any] | None = None
        for model in mon.load_active(db_url):
            card = model.get("card") or {}
            bins: dict[str, Any] = card.get("feature_bins") or {}
            source = "card"
            if not bins:
                fallback = fallback if fallback is not None else (reference_bins() or {})
                bins, source = fallback, "reference"
            if not bins:
                skipped.append(model["version"])
                continue
            check = mon.run_check(
                model_version=model["version"],
                feature_set=model["feature_set"],
                card=card,
                bins=bins,
                plans=pd.DataFrame(plans),
                forecasts=forecasts,
                actuals=actuals,
                bins_source=source,
            )
            checks.append(check)
            if not args.no_store:
                stored.append(mon.store(db_url, check))
    order = {"ok": 0, "drift": 1, "degraded": 2}
    worst = max((c.status for c in checks), key=order.__getitem__, default="ok")
    Path(args.out).write_text(
        mon.issue_body(checks, synthetic=args.synthetic_drift), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": worst,
                "checks": [
                    {"version": c.model_version, "status": c.status, "psi": c.psi} for c in checks
                ],
                "stored": len(stored),
                "skipped": skipped,
                "out": args.out,
            }
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="sg ml")
    sub = p.add_subparsers(dest="cmd", required=True)
    tr = sub.add_parser("train")
    tr.add_argument("--feature-set", choices=["full", "core"], default="full")
    tr.add_argument("--dataset", default=os.environ.get("SG_ML_DATASET", "latest"))
    tr.add_argument("--tune", action="store_true")
    tr.add_argument("--trials", type=int, default=100)
    tr.add_argument("--seed", type=int, default=42)
    tr.add_argument("--runs-dir", default=str(RUNS_DIR))
    cmp_ = sub.add_parser("compare")
    cmp_.add_argument("--runs-dir", default=str(RUNS_DIR))
    cmp_.add_argument("--json", action="store_true")
    nb = sub.add_parser("notebook")
    nb.add_argument("--run", required=True, help="notebook prefix, e.g. 01")
    nb.add_argument("--timeout", type=int, default=1200)
    nb.add_argument("--save", action="store_true", help="write outputs back into the notebook")
    fz = sub.add_parser("freeze-thresholds")
    fz.add_argument("--department", default="dental-cs")
    fz.add_argument("--method", choices=["auto", "terciles", "zero_split"], default="auto")
    fz.add_argument("--min-days", type=int, default=30)
    fz.add_argument("--apply", action="store_true", help="write the settings (default: dry run)")
    fz.add_argument("--force", action="store_true", help="replace already frozen real values")
    ev = sub.add_parser("evaluate")
    ev.add_argument("--run", required=True)
    ev.add_argument("--runs-dir", default=str(RUNS_DIR))
    ev.add_argument("--sim-dir", default=str(SIM_DIR))
    ev.add_argument("--reports-dir", default=str(REPORTS_DIR))
    ev.add_argument("--json", action="store_true")
    reg = sub.add_parser("register")
    reg.add_argument("--run", required=True)
    reg.add_argument("--runs-dir", default=str(RUNS_DIR))
    act = sub.add_parser("activate")
    act.add_argument("version")
    rb = sub.add_parser("rollback")
    rb.add_argument("--feature-set", choices=["full", "core"], default="full")
    sub.add_parser("models")
    cr = sub.add_parser("candidate-report")
    cr.add_argument("--run", action="append", required=True)
    cr.add_argument("--registered", action="append", default=[], help="run_id=version")
    cr.add_argument("--runs-dir", default=str(RUNS_DIR))
    cr.add_argument("--out", required=True)
    mo = sub.add_parser("monitor")
    mo.add_argument("--reference", default="latest", help="dataset for fallback bins and drills")
    mo.add_argument("--synthetic-drift", action="store_true", help="drill on simulated plans")
    mo.add_argument("--shift", type=float, default=1.4, help="patient factor for the drill")
    mo.add_argument("--today", default=None, help="YYYY-MM-DD (default: today, UTC)")
    mo.add_argument("--no-store", action="store_true")
    mo.add_argument("--out", default="monitoring-report.md")
    ex = sub.add_parser("explain")
    ex.add_argument("--run", required=True)
    ex.add_argument("--row", type=int, default=0, help="holdout row index")
    ex.add_argument("--top", type=int, default=5)
    ex.add_argument("--runs-dir", default=str(RUNS_DIR))
    ex.add_argument("--sim-dir", default=str(SIM_DIR))
    mc = sub.add_parser("model-card")
    mc.add_argument("--run", required=True)
    mc.add_argument("--runs-dir", default=str(RUNS_DIR))
    args = p.parse_args(argv)
    handlers = {
        "train": _train,
        "compare": _compare,
        "evaluate": _evaluate,
        "notebook": _notebook,
        "freeze-thresholds": _freeze_thresholds,
        "register": _register,
        "activate": _activate,
        "rollback": _rollback,
        "models": _models,
        "candidate-report": _candidate_report,
        "monitor": _monitor,
        "explain": _explain,
        "model-card": _model_card,
    }
    return handlers[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
