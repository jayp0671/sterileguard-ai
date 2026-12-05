"""sg ops and sg docs (SG-34 gap fill: they were stubs). No network."""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter
from pathlib import Path

import httpx

from sg_cli.commands import docs, ops

ROOT = Path(__file__).resolve().parents[3]
WEB = "https://web.example"
API = "https://api.example"


def _client(ready_status: str = "ready") -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == f"{API}/health":
            return httpx.Response(200, json={"status": "ok"})
        if url == f"{API}/ready":
            return httpx.Response(
                200, json={"status": ready_status, "models": {"full": "20261026-0105-de605a9"}}
            )
        if url == f"{WEB}/sign-in":
            return httpx.Response(200, text="<html></html>")
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_health_rows_pass_and_name_the_model() -> None:
    with _client() as client:
        checks = ops.health_rows(client, WEB, API, wake_s=0)
    assert checks.ok
    assert "20261026-0105-de605a9" in checks.table()


def test_health_rows_fail_when_not_ready() -> None:
    with _client("not_ready") as client:
        checks = ops.health_rows(client, WEB, API, wake_s=0)
    assert not checks.ok


def test_ticket_summary_counts_and_lists_open_items() -> None:
    tasks = "\n".join(
        [
            "| SG-01 | Repo | Jay | done |  |",
            "| SG-23 | NIM | Jay | in progress: needs key | #33 |",
            "| SG-24 | UI | Jay | done; screenshots pending | #32 |",
        ]
    )
    counts, open_rows = ops.ticket_summary(tasks)
    assert counts == Counter({"done": 2, "in progress": 1})
    assert [t for t, _, _ in open_rows] == ["SG-23", "SG-24"]


def test_weekly_markdown_is_honest() -> None:
    body = ops.weekly_markdown(
        dt.date(2026, 11, 28),
        [{"number": 75, "title": "[SG-34] Release tooling"}],
        Counter({"done": 30}),
        [],
        [("ci.yml", "success")],
        "v1",
    )
    assert "#75 [SG-34] Release tooling" in body
    assert "HIPAA-style safeguards" in body and "HIPAA compliant" not in body


def test_api_reference_groups_by_tag() -> None:
    spec = json.loads((ROOT / "packages" / "contracts" / "openapi.json").read_text("utf-8"))
    doc = docs.api_reference(spec)
    assert "| GET | `/health` |" in doc
    assert doc.count("## ") >= 3


def test_committed_docs_are_current() -> None:
    spec = json.loads((ROOT / "packages" / "contracts" / "openapi.json").read_text("utf-8"))
    assert (ROOT / docs.API_DOC).read_text(encoding="utf-8") == docs.api_reference(spec), (
        "docs/api-reference.md is stale: run `uv run sg docs api`"
    )
    assert (ROOT / docs.SCHEMA_DOC).read_text(encoding="utf-8") == docs.schema_doc(ROOT), (
        "docs/diagrams/schema.md is stale: run `uv run sg docs diagrams`"
    )


def test_schema_diagram_has_tables_and_relations() -> None:
    sql = [
        "create table public.departments (\n  id uuid primary key\n);",
        "create table public.forecasts (\n  id uuid primary key,\n"
        "  department_id uuid not null references public.departments (id)\n);",
        "alter table public.forecasts add column version text;",
    ]
    out = docs.schema_mermaid(sql)
    assert "departments ||--o{ forecasts" in out
    assert "text version" in out


def test_plan_sync_finds_no_drift_in_the_repo() -> None:
    plan = (ROOT / "docs" / "PLAN.md").read_text(encoding="utf-8")
    workflows = {p.name for p in (ROOT / ".github" / "workflows").glob("*.yml")}
    assert docs.plan_drift(plan, docs._cli_commands(), workflows) == []


def test_plan_sync_reports_a_missing_command_and_workflow() -> None:
    plan = (
        "## 16. Scripts\n\n| Group | Commands |\n| --- | --- |\n| Ops | `keepalive`, `nope` |\n"
        "\n## 17. CI\n\n### 17.2 Workflows\n\n| Workflow | Trigger | What |\n| --- | --- | --- |\n"
        "| `ghost.yml` | x | y |\n\n### 17.3 Obs\n"
    )
    issues = docs.plan_drift(plan, {"ops": {"keepalive"}}, set())
    assert issues == [
        "plan §16 lists `sg ops nope`: not in the CLI",
        "plan §17.2 lists ghost.yml: no such workflow",
    ]
