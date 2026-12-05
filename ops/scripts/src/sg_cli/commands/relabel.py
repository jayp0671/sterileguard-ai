"""ADR-0021: relabel app entries in a simulated (demo) department from 'real' to 'simulated'.

Every change goes through the tables' audit_row_change triggers. The run tags them with an
x-request-id (`relabel-demo-<stamp>`), so `restore_sql` can undo exactly that run from
audit_log. Without --apply the whole run happens in a transaction that is rolled back.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

DEMO_DEPARTMENT = "00000000-0000-4000-8000-000000000003"
TABLES = (("shift_actuals", "shift_date"), ("shift_plans", "plan_date"))


def request_tag(stamp: str) -> str:
    return f"relabel-demo-{stamp}"


def tag_sql(tag: str) -> tuple[str, dict[str, Any]]:
    """Transaction-local request headers, which audit_row_change copies into request_id."""
    return (
        "select set_config('request.headers', %(h)s, true)",
        {"h": json.dumps({"x-request-id": tag})},
    )


SET_SETTING = (
    'update public.departments set settings = settings || \'{"data_source": "simulated"}\''
    " where id = %(dept)s and coalesce(settings ->> 'data_source', '') <> 'simulated'"
    " returning id"
)


def delete_duplicates_sql(table: str, date_col: str) -> str:
    """A 'real' entry on a date the simulated history already has: the history row wins."""
    return (
        f"delete from public.{table} r using public.{table} s"
        f" where r.department_id = %(dept)s and r.source = 'real'"
        f" and s.department_id = r.department_id and s.{date_col} = r.{date_col}"
        f" and s.source = 'simulated' returning r.id, r.{date_col}"
    )


def relabel_sql(table: str, date_col: str) -> str:
    return (
        f"update public.{table} set source = 'simulated'"
        f" where department_id = %(dept)s and source = 'real' returning id, {date_col}"
    )


COUNT_REAL = (
    "select (select count(*) from public.shift_actuals where department_id = %(dept)s"
    " and source = 'real') + (select count(*) from public.shift_plans"
    " where department_id = %(dept)s and source = 'real')"
)

AUDIT_IDS = "select id from public.audit_log where request_id = %(tag)s order by id"


def restore_sql() -> list[str]:
    """Undo one run, newest change first: re-insert deleted rows, flip relabelled ones back."""
    out = []
    for table, _ in TABLES:
        out.append(
            f"insert into public.{table} select (jsonb_populate_record(null::public.{table},"
            f" before)).* from public.audit_log where request_id = %(tag)s"
            f" and entity = '{table}' and action = 'delete'"
        )
        out.append(
            f"update public.{table} t set source = 'real' from public.audit_log a"
            f" where a.request_id = %(tag)s and a.entity = '{table}' and a.action = 'update'"
            f" and t.id::text = a.entity_id and (a.before ->> 'source') = 'real'"
        )
    out.append(
        "update public.departments d set settings = d.settings - 'data_source'"
        " from public.audit_log a where a.request_id = %(tag)s and a.entity = 'departments'"
        " and a.action = 'update' and d.id::text = a.entity_id"
        " and (a.before -> 'settings' ->> 'data_source') is null"
    )
    return out


@dataclass
class RelabelRun:
    tag: str
    setting_changed: bool = False
    deleted: dict[str, list[str]] = field(default_factory=dict)
    relabelled: dict[str, list[str]] = field(default_factory=dict)
    real_left: int = -1
    audit_ids: list[int] = field(default_factory=list)


def run(conn: Any, dept: str, tag: str) -> RelabelRun:
    """All statements on one open connection inside the caller's transaction."""
    out = RelabelRun(tag=tag)
    q, p = tag_sql(tag)
    conn.execute(q, p)
    args = {"dept": dept}
    out.setting_changed = bool(conn.execute(SET_SETTING, args).fetchall())
    for table, col in TABLES:
        out.deleted[table] = [
            str(r[1]) for r in conn.execute(delete_duplicates_sql(table, col), args)
        ]
        out.relabelled[table] = [str(r[1]) for r in conn.execute(relabel_sql(table, col), args)]
    out.real_left = int(conn.execute(COUNT_REAL, args).fetchone()[0])
    out.audit_ids = [int(r[0]) for r in conn.execute(AUDIT_IDS, {"tag": tag})]
    return out
