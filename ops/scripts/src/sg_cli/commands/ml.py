"""sg ml: training, comparison and notebooks (SG-13). Thin wrapper over `python -m sg_ml` so
sg-cli stays light."""

from __future__ import annotations

import typer

from sg_cli import core

app = typer.Typer(no_args_is_help=True)


def _ml(*args: str) -> list[str]:
    return ["uv", "run", "python", "-m", "sg_ml", *args]


@app.command("train", help="Train baselines and models; saves data/runs/<run_id>/.")
def train(
    feature_set: str = typer.Option("full", "--feature-set", help="full | core"),
    dataset: str = typer.Option("latest", "--dataset", help="dataset id, latest, or a .parquet"),
    tune: bool = typer.Option(False, "--tune", help="Optuna TPE, 100 trials"),
    trials: int = typer.Option(100, "--trials"),
    seed: int = typer.Option(42, "--seed"),
) -> None:
    if feature_set not in ("full", "core"):
        raise typer.BadParameter("--feature-set must be full or core")
    result = core.Result("ml", "train")
    cmd = _ml("train", "--feature-set", feature_set, "--dataset", dataset, "--seed", str(seed))
    if tune:
        cmd += ["--tune", "--trials", str(trials)]
    core.run(cmd)
    result.data.update(feature_set=feature_set, dataset=dataset, tune=tune, seed=seed)
    result.add(f"trained {feature_set} on {dataset}; report in ops/reports/models/")
    result.finish()


@app.command("evaluate", help="Run the activation gates on a run; exit 1 if a required gate fails.")
def evaluate(run: str = typer.Option(..., "--run", help="run id under data/runs/")) -> None:
    result = core.Result("ml", "evaluate")
    core.run(_ml("evaluate", "--run", run))
    result.data.update(run=run)
    result.add(f"gates passed for {run}; register it to make it activatable")
    result.finish()


@app.command("compare", help="Table of metrics across runs.")
def compare() -> None:
    result = core.Result("ml", "compare")
    core.run(_ml("compare"))
    result.finish()


@app.command("notebook", help="Execute a notebook top to bottom (nbclient).")
def notebook(
    run: str = typer.Option(..., "--run", help="notebook prefix, e.g. 01"),
    save: bool = typer.Option(False, "--save", help="keep outputs in the notebook"),
) -> None:
    result = core.Result("ml", "notebook")
    core.run(_ml("notebook", "--run", run, *(["--save"] if save else [])))
    result.add(f"notebook {run} executed")
    result.finish()


@app.command(
    "freeze-thresholds",
    help="Burden thresholds from approved real days (SG-29). Dry run unless --apply.",
)
def freeze_thresholds(
    env: str = typer.Option("staging", "--env", help="local | staging"),
    department: str = typer.Option("dental-cs", "--department"),
    method: str = typer.Option("auto", "--method", help="auto | terciles | zero_split"),
    min_days: int = typer.Option(30, "--min-days"),
    apply: bool = typer.Option(
        False, "--apply", help="Write departments.settings.burden_thresholds (Leo or Jay only)"
    ),
    force: bool = typer.Option(False, "--force", help="Replace already frozen real thresholds"),
) -> None:
    from sg_cli.commands.db import db_url

    if env not in ("local", "staging"):
        raise typer.BadParameter("--env must be local or staging (never prod)")
    if method not in ("auto", "terciles", "zero_split"):
        raise typer.BadParameter("--method must be auto, terciles or zero_split")
    write = apply and not core.OPTIONS.dry_run
    result = core.Result("ml", "freeze-thresholds")
    cmd = _ml(
        "freeze-thresholds",
        "--department",
        department,
        "--method",
        method,
        "--min-days",
        str(min_days),
    )
    if write:
        cmd.append("--apply")
    if force:
        cmd.append("--force")
    # Computing only reads, so `sg --dry-run` still shows the values; only --apply writes.
    dry = core.OPTIONS.dry_run
    core.OPTIONS.dry_run = False
    try:
        core.run(cmd, env={"SG_ML_DB_URL": db_url(env)})
    finally:
        core.OPTIONS.dry_run = dry
    result.data.update(env=env, department=department, method=method, written=write)
    result.add(
        f"burden thresholds for {department} on {env}: "
        + ("written (thresholds_source real)" if write else "dry run, nothing written")
    )
    result.finish()


# Registry (SG-14). Service-role credentials come from .env through the sg db guards. Prod is
# refused except for `register --env prod --confirm` (SG-34: upload the final model as a
# candidate); production activation goes through the API with re-authentication.
_ENV_VARS = {
    "local": ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"),
    "staging": ("SUPABASE_URL_STAGING", "SUPABASE_SERVICE_ROLE_KEY_STAGING"),
}
_PROD_VARS = ("SUPABASE_URL_PROD", "SUPABASE_SERVICE_ROLE_KEY_PROD")


def _registry_env(env: str, allow_prod: bool = False) -> dict[str, str]:
    from sg_cli.commands.db import db_url

    if env == "prod" and allow_prod:
        url_var, key_var = _PROD_VARS
    elif env not in _ENV_VARS:
        raise typer.BadParameter("--env must be local or staging (never prod)")
    else:
        url_var, key_var = _ENV_VARS[env]
    found = core.require_env(url_var, key_var)
    return {
        "SG_ML_DB_URL": db_url(env),
        "SG_ML_SUPABASE_URL": found[url_var],
        "SG_ML_SERVICE_KEY": found[key_var],
        "SG_ML_BUCKET": core.env_value("MODEL_BUCKET") or "models",
    }


@app.command("register", help="Upload a run's artifact and card; insert a candidate version.")
def register(
    run: str = typer.Option(..., "--run", help="run id under data/runs/"),
    env: str = typer.Option("local", "--env", help="local | staging | prod (needs --confirm)"),
    confirm: bool = typer.Option(False, "--confirm", help="Required for prod (SG-34)."),
) -> None:
    result = core.Result("ml", "register")
    if env == "prod" and not confirm:
        raise typer.BadParameter("prod registers a candidate only with --confirm (SG-34)")
    core.run(_ml("register", "--run", run), env=_registry_env(env, allow_prod=confirm))
    result.data.update(run=run, env=env)
    result.add(f"registered {run} on {env} as a candidate")
    result.finish()


@app.command("activate", help="Activate a version (refused unless its gates passed).")
def activate(
    version: str = typer.Argument(...),
    env: str = typer.Option("local", "--env", help="local | staging"),
) -> None:
    result = core.Result("ml", "activate")
    core.run(_ml("activate", version), env=_registry_env(env))
    result.add(f"activated {version} on {env}")
    result.finish()


@app.command("rollback", help="Re-activate the most recent retired version.")
def rollback(
    feature_set: str = typer.Option("full", "--feature-set", help="full | core"),
    env: str = typer.Option("local", "--env", help="local | staging"),
) -> None:
    result = core.Result("ml", "rollback")
    core.run(_ml("rollback", "--feature-set", feature_set), env=_registry_env(env))
    result.add(f"rolled back {feature_set} on {env}")
    result.finish()


@app.command("models", help="List registered versions.")
def models(env: str = typer.Option("local", "--env", help="local | staging")) -> None:
    result = core.Result("ml", "models")
    core.run(_ml("models"), env=_registry_env(env))
    result.finish()


@app.command(
    "candidate-report",
    help="Markdown issue body: candidate runs vs the active model (SG-30). Never activates.",
)
def candidate_report(
    run: list[str] = typer.Option(..., "--run", help="run id under data/runs/ (repeat)"),
    registered: list[str] = typer.Option([], "--registered", help="run_id=version (repeat)"),
    out: str = typer.Option("candidate-report.md", "--out"),
    env: str = typer.Option("none", "--env", help="none | local | staging: read the active model"),
) -> None:
    result = core.Result("ml", "candidate-report")
    cmd = _ml("candidate-report", "--out", out)
    for r in run:
        cmd += ["--run", r]
    for pair in registered:
        cmd += ["--registered", pair]
    core.run(cmd, env=None if env == "none" else _registry_env(env))
    result.data.update(out=out, runs=len(run), env=env)
    result.add(f"wrote {out}")
    result.finish()


@app.command(
    "monitor",
    help="Weekly drift (PSI) and real-accuracy check of the active models (SG-33).",
)
def monitor(
    env: str = typer.Option("none", "--env", help="none | local | staging"),
    reference: str = typer.Option("latest", "--reference", help="dataset for fallback bins"),
    synthetic_drift: bool = typer.Option(
        False, "--synthetic-drift", help="drill: simulated plans with shifted patients"
    ),
    no_store: bool = typer.Option(False, "--no-store", help="do not write model_monitoring"),
    out: str = typer.Option("monitoring-report.md", "--out"),
) -> None:
    if env == "none" and not synthetic_drift:
        raise typer.BadParameter("--env none only works with --synthetic-drift")
    result = core.Result("ml", "monitor")
    cmd = _ml("monitor", "--reference", reference, "--out", out)
    if synthetic_drift:
        cmd.append("--synthetic-drift")
    if no_store:
        cmd.append("--no-store")
    core.run(cmd, env=None if env == "none" else _registry_env(env))
    result.data.update(env=env, out=out, synthetic=synthetic_drift)
    result.add(f"wrote {out}")
    result.finish()


@app.command("drift", help="Same as `sg ml monitor`: weekly drift (PSI) and accuracy check.")
def drift(
    env: str = typer.Option("none", "--env", help="none | local | staging"),
    reference: str = typer.Option("latest", "--reference", help="dataset for fallback bins"),
    synthetic_drift: bool = typer.Option(
        False, "--synthetic-drift", help="drill: simulated plans with shifted patients"
    ),
    no_store: bool = typer.Option(False, "--no-store", help="do not write model_monitoring"),
    out: str = typer.Option("monitoring-report.md", "--out"),
) -> None:
    monitor(env, reference, synthetic_drift, no_store, out)


@app.command("explain", help="SHAP drivers and plain-language sentences for one holdout day.")
def explain(
    run: str = typer.Option(..., "--run", help="run id under data/runs/"),
    row: int = typer.Option(0, "--row", help="holdout row index"),
    top: int = typer.Option(5, "--top"),
) -> None:
    result = core.Result("ml", "explain")
    core.run(_ml("explain", "--run", run, "--row", str(row), "--top", str(top)))
    result.data.update(run=run, row=row)
    result.add(f"explained holdout row {row} of {run} (Model estimate, not a guarantee.)")
    result.finish()


@app.command("model-card", help="Write model_card.md and model_card.json into a run folder.")
def model_card(run: str = typer.Option(..., "--run", help="run id under data/runs/")) -> None:
    result = core.Result("ml", "model-card")
    core.run(_ml("model-card", "--run", run))
    result.data.update(run=run)
    result.add(f"wrote data/runs/{run}/model_card.md")
    result.finish()
