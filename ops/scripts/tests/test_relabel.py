"""sg db relabel-demo (ADR-0021): SQL shape, run bookkeeping, restore path, dry run."""

from __future__ import annotations

import json
import re
from typing import Any

from typer.testing import CliRunner

from sg_cli.commands import relabel
from sg_cli.main import app


class FakeCursor:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self.rows = rows

    def __iter__(self) -> Any:
        return iter(self.rows)

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows

    def fetchone(self) -> tuple[Any, ...]:
        return self.rows[0]


class FakeConn:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def execute(self, sql: str, params: dict[str, Any] | None = None) -> FakeCursor:
        self.calls.append((sql, params or {}))
        if "set_config" in sql:
            return FakeCursor([("",)])
        if sql.startswith("update public.departments"):
            return FakeCursor([("dept",)])
        if sql.startswith("delete from public.shift_actuals"):
            return FakeCursor([("a1", "2019-01-01")])
        if sql.startswith("update public.shift_actuals"):
            return FakeCursor([("a2", "2026-12-05")])
        if sql.startswith(("delete from public.shift_plans", "update public.shift_plans")):
            return FakeCursor([])
        if sql.startswith("select (select count(*)"):
            return FakeCursor([(0,)])
        if "from public.audit_log" in sql:
            return FakeCursor([(11,), (12,), (13,)])
        raise AssertionError(sql)


def test_run_tags_every_change_and_reports_it() -> None:
    conn = FakeConn()
    out = relabel.run(conn, relabel.DEMO_DEPARTMENT, "relabel-demo-x")
    first_sql, first_params = conn.calls[0]
    assert "set_config('request.headers'" in first_sql
    assert json.loads(first_params["h"]) == {"x-request-id": "relabel-demo-x"}
    assert out.setting_changed is True
    assert out.deleted == {"shift_actuals": ["2019-01-01"], "shift_plans": []}
    assert out.relabelled == {"shift_actuals": ["2026-12-05"], "shift_plans": []}
    assert out.real_left == 0 and out.audit_ids == [11, 12, 13]
    # Duplicates are removed before relabelling, so the unique key never collides.
    order = [
        f"{sql.split()[0]} {re.search(r'public\.shift_\w+', sql).group(0)}"  # type: ignore[union-attr]
        for sql, _ in conn.calls[2:6]
    ]
    assert order == [
        "delete public.shift_actuals",
        "update public.shift_actuals",
        "delete public.shift_plans",
        "update public.shift_plans",
    ]
    assert all(p.get("dept") == relabel.DEMO_DEPARTMENT for _, p in conn.calls[1:7])


def test_sql_only_touches_real_rows_of_the_department() -> None:
    for table, col in relabel.TABLES:
        dup = relabel.delete_duplicates_sql(table, col)
        assert "r.department_id = %(dept)s and r.source = 'real'" in dup
        assert f"s.{col} = r.{col}" in dup and "s.source = 'simulated'" in dup
        upd = relabel.relabel_sql(table, col)
        assert "department_id = %(dept)s and source = 'real'" in upd
    assert "coalesce(settings ->> 'data_source', '') <> 'simulated'" in relabel.SET_SETTING


def test_restore_undoes_only_the_tagged_run() -> None:
    stmts = relabel.restore_sql()
    assert len(stmts) == 5
    assert all("request_id = %(tag)s" in s for s in stmts)
    assert any("jsonb_populate_record(null::public.shift_actuals" in s for s in stmts)
    assert any("set source = 'real'" in s and "shift_plans" in s for s in stmts)


def test_dry_run_touches_nothing(monkeypatch: Any) -> None:
    monkeypatch.setenv("SUPABASE_DB_URL_STAGING", "postgresql://u:p@db.example.test:5432/postgres")
    res = CliRunner().invoke(app, ["--dry-run", "db", "relabel-demo", "--env", "staging"])
    assert res.exit_code == 0, res.output
    assert "trial (rolled back)" in res.output
    assert "u:p@" not in res.output
