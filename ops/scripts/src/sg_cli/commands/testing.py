"""sg test: one entry point per test layer. Every run writes JUnit XML and a JSON summary
(ops/reports/test/latest.json) that sg memory sync reads."""

from __future__ import annotations

import datetime as dt
import json
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import typer

from sg_cli import core

STAGING_API = "https://sterileguard-api.onrender.com"

app = typer.Typer(no_args_is_help=True)

PY_MEMBERS = {
    "apps/api": "apps/api/tests",
    "packages/data": "packages/data/tests",
    "packages/sim": "packages/sim/tests",
    "packages/ml": "packages/ml/tests",
    "packages/agents": "packages/agents/tests",
    "ops/scripts": "ops/scripts/tests",
}
JS_PACKAGES = {"apps/web": "@sg/web", "packages/contracts": "@sg/contracts"}


def report_dir() -> Path:
    path = core.repo_root() / "ops" / "reports" / "test"
    path.mkdir(parents=True, exist_ok=True)
    return path


def junit_counts(path: Path) -> dict[str, int]:
    """Sum tests, failures+errors and skipped across every <testsuite> in a JUnit file."""
    if not path.exists():
        return {"passed": 0, "failed": 0, "skipped": 0}
    # The file is our own pytest/vitest JUnit output, never user input (findings.md F-007).
    root = ET.parse(path).getroot()  # nosemgrep
    suites = [root] if root.tag == "testsuite" else root.iter("testsuite")
    tests = failed = skipped = 0
    for s in suites:
        tests += int(s.get("tests", 0))
        failed += int(s.get("failures", 0)) + int(s.get("errors", 0))
        skipped += int(s.get("skipped", 0))
    return {"passed": tests - failed - skipped, "failed": failed, "skipped": skipped}


def record(
    suite: str, counts: dict[str, int], duration_s: float, now: datetime | None = None
) -> None:
    """Upsert one suite's summary into latest.json (keyed by suite name)."""
    path = report_dir() / "latest.json"
    data: dict[str, Any] = {"suites": []}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    code, sha = core.capture(["git", "rev-parse", "--short", "HEAD"])
    entry = {
        "suite": suite,
        **counts,
        "duration_s": round(duration_s, 2),
        "timestamp": (now or datetime.now(UTC)).isoformat(timespec="seconds"),
        "commit": sha if code == 0 else "unknown",
    }
    suites = [s for s in data.get("suites", []) if s.get("suite") != suite] + [entry]
    data["suites"] = sorted(suites, key=lambda s: str(s["suite"]))
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _run_suite(result: core.Result, suite: str, cmd: list[str], junit: Path) -> bool:
    result.add(f"- {suite}: {' '.join(cmd)}")
    if core.OPTIONS.dry_run:
        core.run(cmd)
        return True
    junit.unlink(missing_ok=True)
    start = time.perf_counter()
    code = core.run(cmd, check=False)
    counts = junit_counts(junit)
    if code != 0 and counts["failed"] == 0:
        counts["failed"] = 1  # runner crashed before writing results
    record(suite, counts, time.perf_counter() - start)
    result.add(
        f"  {counts['passed']} passed, {counts['failed']} failed, {counts['skipped']} skipped"
    )
    return code == 0


def pytest_suite(result: core.Result, suite: str, paths: list[str], extra: list[str]) -> bool:
    junit = report_dir() / f"junit-{suite}.xml"
    cmd = ["uv", "run", "python", "-m", "pytest", *paths, f"--junitxml={junit}", *extra]
    return _run_suite(result, suite, cmd, junit)


def vitest_suite(result: core.Result, suite: str, package: str) -> bool:
    junit = report_dir() / f"junit-{suite}.xml"
    cmd = [
        "pnpm",
        "--filter",
        package,
        "exec",
        "vitest",
        "run",
        "--reporter=default",
        "--reporter=junit",
        f"--outputFile.junit={junit}",
    ]
    return _run_suite(result, suite, cmd, junit)


def run_unit(result: core.Result, python: bool, web: bool, cov: bool, fast: bool = False) -> bool:
    ok = True
    if python:
        extra = ["--cov", "--cov-report=xml:ops/reports/test/coverage-py.xml"] if cov else []
        markers = "not e2e and not integration" + (" and not slow" if fast else "")
        extra += ["-m", markers]
        ok &= pytest_suite(result, "python", list(PY_MEMBERS.values()), extra)
    if web:
        for path, package in JS_PACKAGES.items():
            ok &= vitest_suite(result, f"web-{Path(path).name}", package)
    return ok


@app.command("unit", help="Python (pytest) and web (Vitest) unit tests.")
def unit(
    python_only: bool = typer.Option(False, "--python-only"),
    web_only: bool = typer.Option(False, "--web-only"),
    cov: bool = typer.Option(True, "--cov/--no-cov", help="Collect Python coverage."),
    fast: bool = typer.Option(False, "--fast", help="Skip tests marked slow."),
) -> None:
    result = core.Result("test", "unit")
    result.ok = run_unit(result, python=not web_only, web=not python_only, cov=cov, fast=fast)
    result.finish()


@app.command("agents", help="Agent tests and evals in replay mode (zero live NIM calls).")
def agents() -> None:
    import os

    result = core.Result("test", "agents")
    os.environ["NIM_MODE"] = "replay"
    ok = pytest_suite(result, "agents", [PY_MEMBERS["packages/agents"]], [])
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    report = report_dir() / f"agents-{stamp}.md"
    cmd = ["uv", "run", "python", "packages/agents/tests/evals.py", str(report)]
    if core.OPTIONS.dry_run:
        core.run(cmd)
    else:
        ok &= core.run(cmd, check=False) == 0
        result.add(f"- eval report: {report.relative_to(core.repo_root())}")
    result.ok = ok
    result.finish()


@app.command("api", help="API tests (apps/api).")
def api() -> None:
    result = core.Result("test", "api")
    result.ok = pytest_suite(result, "api", [PY_MEMBERS["apps/api"]], [])
    result.finish()


def changed_paths(base: str) -> list[str]:
    code, out = core.capture(["git", "diff", "--name-only", f"{base}...HEAD"])
    if code != 0:
        code, out = core.capture(["git", "diff", "--name-only", base])
    _, staged = core.capture(["git", "diff", "--name-only", "HEAD"])
    return sorted({*out.splitlines(), *staged.splitlines()} - {""})


def affected_members(paths: list[str]) -> tuple[list[str], bool]:
    """Python members touched by `paths`, and whether shared config forces running everything."""
    shared = {"pyproject.toml", "uv.lock"}
    if any(p in shared for p in paths):
        return list(PY_MEMBERS), True
    return [m for m in PY_MEMBERS if any(p.startswith(m + "/") for p in paths)], False


@app.command("affected", help="Only tests for packages changed since origin/main.")
def affected(base: str = typer.Option("origin/main", "--base")) -> None:
    result = core.Result("test", "affected")
    paths = changed_paths(base)
    members, everything = affected_members(paths)
    result.data["python_members"] = members
    ok = True
    if members:
        reason = " (shared config changed)" if everything else ""
        result.add(f"python members{reason}: {', '.join(members)}")
        ok &= pytest_suite(result, "affected-python", [PY_MEMBERS[m] for m in members], [])
    else:
        result.add("no python members changed")
    ok &= (
        core.run(["pnpm", "exec", "turbo", "run", "test", f"--filter=...[{base}]"], check=False)
        == 0
    )
    result.ok = ok
    result.finish()


def playwright_suite(result: core.Result, suite: str, args: list[str]) -> bool:
    junit = report_dir() / "junit-e2e.xml"
    cmd = ["pnpm", "--filter", "@sg/web", "exec", "playwright", "test", *args]
    ok = _run_suite(result, suite, cmd, junit)
    return ok


@app.command("e2e", help="Playwright end-to-end tests (chromium, firefox, webkit, tablet).")
def e2e(
    project: list[str] = typer.Option([], "--project", help="Repeatable; default all projects."),
    headed: bool = typer.Option(False, "--headed"),
    grep: str = typer.Option("", "--grep"),
) -> None:
    result = core.Result("test", "e2e")
    args = [f"--project={p}" for p in project]
    args += ["--headed"] if headed else []
    args += [f"--grep={grep}"] if grep else []
    result.ok = playwright_suite(result, "e2e", args)
    result.finish()


@app.command("a11y", help="Accessibility checks: Playwright specs tagged @a11y (axe in SG-28).")
def a11y(
    tokens: bool = typer.Option(
        False, "--tokens", help="Only the WCAG contrast check of the design tokens (SG-10)."
    ),
) -> None:
    result = core.Result("test", "a11y")
    if tokens:
        code = core.run(
            ["pnpm", "--filter", "@sg/web", "exec", "vitest", "run", "src/styles/tokens.test.ts"],
            check=False,
        )
        result.ok = code == 0
        result.add("token contrast: " + ("pass" if result.ok else "FAIL"))
    else:
        result.ok = playwright_suite(
            result, "a11y", ["--project=chromium", "--grep=@a11y", "--pass-with-no-tests"]
        )
    result.finish()


# SG-31 Part C: the visual build talks only to the mock backend (apps/web/e2e/visual).
VISUAL_MOCK = "http://127.0.0.1:54399"
VISUAL_ENV = {
    "NEXT_PUBLIC_SUPABASE_URL": VISUAL_MOCK,
    "NEXT_PUBLIC_SUPABASE_ANON_KEY": "visual-placeholder",
    "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY": "",
    "NEXT_PUBLIC_API_URL": VISUAL_MOCK,
    "NEXT_PUBLIC_APP_ENV": "development",
    "NEXT_PUBLIC_POSTHOG_KEY": "",
    "NEXT_PUBLIC_SENTRY_DSN": "",
}


def visual_args(update: bool) -> list[str]:
    args = ["-c", "playwright.visual.config.ts"]
    return args + (["--update-snapshots"] if update else [])


@app.command(
    "visual",
    help="Visual regression against the mock backend (SG-31). Baselines are Linux screenshots "
    "from CI: label a PR visual-baseline to make them (ops/runbooks/visual-tests.md).",
)
def visual(
    update: bool = typer.Option(False, "--update", help="Write new baselines for this OS."),
    build: bool = typer.Option(True, "--build/--no-build", help="Build the web app first."),
    rtl: str = typer.Option("", "--rtl", help="Also screenshot this right-to-left locale."),
) -> None:
    result = core.Result("test", "visual")
    root = core.repo_root()
    env = dict(VISUAL_ENV)
    if rtl:
        env["VISUAL_RTL_LOCALE"] = rtl
    if build:
        core.run(["uv", "run", "sg", "i18n", "pseudo"], cwd=root)
        core.run(["pnpm", "--filter", "@sg/web", "build"], cwd=root, env=env)
    junit = report_dir() / "junit-visual.xml"
    cmd = ["pnpm", "--filter", "@sg/web", "exec", "playwright", "test", *visual_args(update)]
    result.add(f"- visual: {' '.join(cmd)}")
    if core.OPTIONS.dry_run:
        core.run(cmd)
        result.ok = True
    else:
        junit.unlink(missing_ok=True)
        start = time.perf_counter()
        code = core.run(cmd, cwd=root, env=env, check=False)
        counts = junit_counts(junit)
        if code != 0 and counts["failed"] == 0:
            counts["failed"] = 1
        record("visual", counts, time.perf_counter() - start)
        result.add(f"  {counts['passed']} passed, {counts['failed']} failed")
        result.ok = code == 0
    result.finish()


@app.command("db", help="pgTAP database tests incl. the RLS matrix (alias of sg db rls-test).")
def db(
    env: str = typer.Option("local", "--env", help="local | staging"),
    runner: str = typer.Option("auto", "--runner", help="auto | cli | python"),
) -> None:
    from sg_cli.commands.db import rls_test

    rls_test(env=env, runner=runner)


LATER = {
    "security": ("SG-28", "ZAP, gitleaks, Semgrep and audits"),
    "i18n": ("SG-27", "missing keys and pseudo-locale"),
}


def _later(name: str, ticket: str, what: str) -> None:
    result = core.Result("test", name)
    result.data.update(implemented=False, ticket=ticket)
    result.add(f"sg test {name} ({what}): not implemented yet, see {ticket}")
    result.finish()


for _name, (_ticket, _what) in LATER.items():
    app.command(_name, help=f"{_what} (built by {_ticket}).")(
        lambda n=_name, t=_ticket, w=_what: _later(n, t, w)
    )


@app.command("load", help="k6 load tests against staging (SG-31): forecast and scenarios.")
def load(
    script: str = typer.Option("forecast", "--script", help="forecast | scenarios | all"),
    api_url: str = typer.Option(
        "", "--api-url", help="default: API_URL_STAGING or the staging API"
    ),
    target_date: str = typer.Option(
        "", "--target-date", help="YYYY-MM-DD with a saved plan (forecast POST and scenarios)"
    ),
    public: bool = typer.Option(False, "--public", help="no tokens: /health and /ready only"),
) -> None:
    import httpx

    from sg_cli import loadtest

    result = core.Result("test", "load")
    names = list(loadtest.SCRIPTS) if script == "all" else [script]
    if any(n not in loadtest.SCRIPTS for n in names):
        raise typer.BadParameter("--script must be forecast, scenarios or all")
    api = (api_url or core.env_value("API_URL_STAGING") or STAGING_API).rstrip("/")
    env = {"API_URL": api, "TARGET_DATE": target_date}
    tokens: list[str] = []
    if not public:
        url = core.env_value("SUPABASE_URL_STAGING")
        anon = core.env_value("SUPABASE_ANON_KEY_STAGING")
        with httpx.Client(timeout=30.0) as client:
            for role in loadtest.ROLES_FOR_LOAD:
                key = role.upper()
                creds = [
                    core.env_value(f"E2E_{key}_{p}") for p in ("EMAIL", "PASSWORD", "TOTP_SECRET")
                ]
                if url and anon and all(creds):
                    email, password, secret = (str(c) for c in creds)
                    tokens.append(loadtest.mint_token(client, url, anon, email, password, secret))
            if tokens:
                me = client.get(f"{api}/v1/me", headers={"Authorization": f"Bearer {tokens[0]}"})
                memberships = (me.json() or {}).get("memberships") or [] if me.is_success else []
                env["DEPARTMENT_ID"] = str(memberships[0]["department_id"]) if memberships else ""
    mode = "authenticated" if tokens else "public (/health and /ready; no E2E_* tokens)"
    if not tokens:
        names = [n for n in names if n == "forecast"]
        result.add("no demo-user tokens: running the public forecast profile only")
    env["K6_TOKENS"] = ",".join(tokens)
    out_dir = core.repo_root() / "ops" / "reports" / "load"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d-%H%M%S")
    results = []
    for name in names:
        summary = out_dir / f"{stamp}-{name}.json"
        cmd = loadtest.k6_command(
            core.repo_root() / "ops" / "load" / loadtest.SCRIPTS[name], summary
        )
        if cmd is None:
            result.ok = False
            result.add("k6 not found: install k6 or Docker, or run the load workflow on GitHub")
            break
        core.run(cmd, env=env, check=False)  # thresholds are judged from the summary below
        if summary.exists():
            results.append(loadtest.evaluate(name, loadtest.load_summary(summary)))
    if results:
        body = loadtest.report_markdown(results, api_url=api, mode=mode)
        md = out_dir / f"{stamp}-load.md"
        md.write_text(body, encoding="utf-8")
        result.add(body)
        result.data.update(report=str(md), results=results, mode=mode)
        result.ok = result.ok and all(r["passed"] for r in results)
    result.finish()


@app.command("all", help="unit + api + db + e2e (chromium). What CI runs on a release.")
def all_() -> None:
    result = core.Result("test", "all")
    ok = run_unit(result, python=True, web=True, cov=True)
    code = core.run(["pnpm", "exec", "supabase", "status"], check=False)
    if code == 0:
        ok &= core.run(["pnpm", "exec", "supabase", "test", "db"], check=False) == 0
    else:
        result.add("- db: skipped (local Supabase not running)")
    ok &= playwright_suite(result, "e2e", ["--project=chromium"])
    result.ok = ok
    result.finish()
