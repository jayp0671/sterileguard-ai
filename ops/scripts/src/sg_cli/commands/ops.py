"""sg ops (plan §16, §17.3): health, keepalive, status, and the weekly progress report.

Read-only: GETs against the deployed web and API, a read-only database session, and the GitHub
CLI. Nothing here writes to a hosted service. Secrets are never printed (database URLs are
redacted).
"""

from __future__ import annotations

import datetime as dt
import json
import re
from collections import Counter
from collections.abc import Sequence
from typing import Any

import httpx
import typer

from sg_cli import core
from sg_cli.commands import release

app = typer.Typer(no_args_is_help=True)

WATCHED_WORKFLOWS = ("ci.yml", "e2e.yml", "nightly.yml", "keepalive.yml", "security.yml")


def health_rows(client: httpx.Client, web: str, api: str, wake_s: float) -> release.Checks:
    """API /health (waiting for a sleeping instance), /ready, and the web sign-in page."""
    import time

    checks = release.Checks()
    health = release.wake_api(client, api, wake_s, time.sleep)
    checks.add("API /health", health is not None and health.status_code == 200, _code(health))
    ready = release._get(client, f"{api}/ready")
    detail = _code(ready)
    ok = False
    if ready is not None and ready.status_code == 200:
        try:
            body = ready.json()
            ok = body.get("status") == "ready"
            detail = f"{body.get('status')}, model {(body.get('models') or {}).get('full', '-')}"
        except ValueError:
            detail = "not JSON"
    checks.add("API /ready", ok, detail)
    web_resp = release._get(client, f"{web}/sign-in")
    checks.add(
        "web /sign-in", web_resp is not None and web_resp.status_code == 200, _code(web_resp)
    )
    return checks


def _code(resp: httpx.Response | None) -> str:
    return f"status {resp.status_code}" if resp is not None else "no answer"


@app.command("health", help="Is the deployed app up? API /health and /ready, web sign-in.")
def health(
    env: str = typer.Option("staging", "--env", help="staging | prod"),
    wake: int = typer.Option(120, "--wake", help="Seconds to wait for a sleeping API."),
) -> None:
    web, api = release._urls(env, "", "")
    result = core.Result("ops", "health")
    result.data.update(env=env, web=web, api=api)
    if core.OPTIONS.dry_run:
        result.add(f"would GET {api}/health, {api}/ready and {web}/sign-in")
        result.finish()
        return
    with httpx.Client(timeout=30.0, headers={"User-Agent": "sg-ops"}) as client:
        checks = health_rows(client, web, api, float(wake))
    result.add(checks.table())
    result.ok = checks.ok
    result.finish()


def ping_database(url: str) -> int:
    """One read-only query so a free Supabase project does not pause (same as keepalive.yml)."""
    import psycopg

    with psycopg.connect(url, connect_timeout=20) as conn:
        conn.read_only = True
        row = conn.execute("select count(*) from public.departments").fetchone()
    return int(row[0]) if row else 0


@app.command("keepalive", help="Wake the API and run one read-only database query.")
def keepalive(
    env: str = typer.Option("staging", "--env", help="staging | prod"),
    wake: int = typer.Option(240, "--wake", help="Seconds to wait for a sleeping API."),
) -> None:
    from sg_cli.commands.db import db_url

    _, api = release._urls(env, "", "")
    result = core.Result("ops", "keepalive")
    if core.OPTIONS.dry_run:
        result.add(f"would GET {api}/health and query public.departments on {env}")
        result.finish()
        return
    import time

    with httpx.Client(timeout=30.0, headers={"User-Agent": "sg-ops"}) as client:
        resp = release.wake_api(client, api, float(wake), time.sleep)
    api_ok = resp is not None and resp.status_code == 200
    result.add(f"API /health: {'awake' if api_ok else 'did not answer'}")
    try:
        departments = ping_database(db_url(env))
        result.add(f"database: ok ({departments} departments)")
    except SystemExit as exc:
        result.add(f"database: skipped ({exc})")
    except Exception as exc:
        result.ok = False
        result.add(f"database: failed ({core.redact_secrets(str(exc))[:160]})")
    result.ok = result.ok and api_ok
    result.finish()


def _last_runs(workflows: Sequence[str]) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for wf in workflows:
        data = release._gh_json(
            [
                "run",
                "list",
                "--workflow",
                wf,
                "--branch",
                "main",
                "--limit",
                "1",
                "--json",
                "conclusion,status,createdAt,headSha",
            ]
        )
        if not data:
            rows.append((wf, "no runs (or gh unavailable)"))
            continue
        r = data[0]
        state = r.get("conclusion") or r.get("status")
        rows.append((wf, f"{state} at {r.get('createdAt', '')[:16]} ({r.get('headSha', '')[:7]})"))
    return rows


@app.command("status", help="One page: health, active model, migrations, last workflow runs.")
def status(env: str = typer.Option("staging", "--env", help="staging | prod")) -> None:
    web, api = release._urls(env, "", "")
    result = core.Result("ops", "status")
    if core.OPTIONS.dry_run:
        result.add(f"would read {api}, the {env} database (read-only) and gh run list")
        result.finish()
        return
    with httpx.Client(timeout=30.0, headers={"User-Agent": "sg-ops"}) as client:
        checks = health_rows(client, web, api, 120.0)
    result.add(f"## {env}: {web} and {api}")
    result.add(checks.table())
    repo = [m.version for m in release.read_migrations(core.repo_root())]
    var = {"staging": "SUPABASE_DB_URL_STAGING", "prod": "SUPABASE_DB_URL_PROD"}[env]
    url = core.env_value(var)
    if url:
        try:
            applied, _ = release._db_facts(url)
            pending, unknown = release.migration_status(repo, applied)
            result.add(
                f"migrations: {len(applied)} applied of {len(repo)} in the repo; "
                f"pending {', '.join(pending) or 'none'}"
                + (f"; unknown {', '.join(unknown)}" if unknown else "")
            )
        except Exception as exc:
            result.add(
                f"migrations: database not reachable ({core.redact_secrets(str(exc))[:120]})"
            )
    else:
        result.add(f"migrations: {len(repo)} in the repo ({var} not set)")
    result.add("")
    result.add("| Workflow (main) | Last run |")
    result.add("| --- | --- |")
    for wf, state in _last_runs(WATCHED_WORKFLOWS):
        result.add(f"| {wf} | {state} |")
    result.ok = checks.ok
    result.finish()


# ---------------------------------------------------------------------------
# Weekly report
# ---------------------------------------------------------------------------

_TICKET_ROW = re.compile(r"^\| (SG-\d+) \| ([^|]+) \| [^|]* \| ([^|]+) \|")


def ticket_summary(tasks_md: str) -> tuple[Counter[str], list[tuple[str, str, str]]]:
    """Counts by status word (done, in progress, ...) and the rows that are not plain done."""
    counts: Counter[str] = Counter()
    open_rows: list[tuple[str, str, str]] = []
    for line in tasks_md.splitlines():
        m = _TICKET_ROW.match(line)
        if not m:
            continue
        ticket, title, state = (x.strip() for x in m.groups())
        head = state.split(":")[0].split(";")[0].strip()
        counts[head] += 1
        if head != "done" or ";" in state:
            open_rows.append((ticket, title, state))
    return counts, open_rows


def weekly_markdown(
    since: dt.date,
    merged: Sequence[dict[str, Any]],
    counts: Counter[str],
    open_rows: Sequence[tuple[str, str, str]],
    runs: Sequence[tuple[str, str]],
    model: str,
) -> str:
    out = [
        f"Week from {since.isoformat()} to {(since + dt.timedelta(days=7)).isoformat()}.",
        "",
        f"## Merged pull requests ({len(merged)})",
        "",
    ]
    out += [f"- #{p['number']} {p['title']}" for p in merged] or ["- none"]
    out += ["", "## Tickets", ""]
    out += [f"- {state}: {n}" for state, n in counts.most_common()]
    out += ["", "### Open items", ""]
    out += [f"- {t} {title}: {state}" for t, title, state in open_rows] or ["- none"]
    out += ["", "## Pipelines on main", "", "| Workflow | Last run |", "| --- | --- |"]
    out += [f"| {wf} | {state} |" for wf, state in runs]
    out += [
        "",
        f"Active model: {model}",
        "",
        "Academic prototype with HIPAA-style safeguards; simulated data only.",
    ]
    return "\n".join(out)


@app.command("report", help="`sg ops report weekly`: merged PRs, tickets, pipelines, model.")
def report(
    kind: str = typer.Argument("weekly", help="weekly"),
    days: int = typer.Option(7, "--days"),
) -> None:
    if kind != "weekly":
        raise typer.BadParameter("only `weekly` exists")
    root = core.repo_root()
    since = dt.date.today() - dt.timedelta(days=days)
    merged = (
        release._gh_json(
            [
                "pr",
                "list",
                "--state",
                "merged",
                "--search",
                f"merged:>={since.isoformat()}",
                "--limit",
                "100",
                "--json",
                "number,title",
            ]
        )
        or []
    )
    tasks = root / "ops" / "memory" / "TASKS.md"
    counts, open_rows = ticket_summary(tasks.read_text(encoding="utf-8") if tasks.exists() else "")
    envs = root / "ops" / "memory" / "ENVIRONMENTS.md"
    model = "unknown"
    if envs.exists():
        m = re.search(r"^- Active model: (.+)$", envs.read_text(encoding="utf-8"), re.M)
        model = m.group(1) if m else model
    body = weekly_markdown(since, merged, counts, open_rows, _last_runs(WATCHED_WORKFLOWS), model)
    result = core.Result("weekly", "report")
    result.add(body)
    result.data.update(since=since.isoformat(), merged=len(merged), tickets=dict(counts))
    result.finish()
    if not core.OPTIONS.json:
        core.console.print(json.dumps({"report": "ops/reports/weekly/"}))
