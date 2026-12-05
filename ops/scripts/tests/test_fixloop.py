"""SG-31 Part A: fix-loop guardrails, parsing and verification. Synthetic inputs only."""

from __future__ import annotations

from pathlib import Path

import pytest

from sg_cli import fixloop

JUNIT = """<?xml version="1.0"?>
<testsuites>
  <testsuite name="pytest">
    <testcase classname="packages.ml.tests.test_monitoring" name="test_ok" />
    <testcase classname="packages.ml.tests.test_monitoring" name="test_bad">
      <failure message="assert 1 == 2">Traceback line 1
AssertionError</failure>
    </testcase>
    <testcase classname="x" name="skipped"><skipped /></testcase>
  </testsuite>
</testsuites>
"""


@pytest.mark.parametrize(
    "path",
    [
        "supabase/migrations/0017_monitoring.sql",
        "supabase/tests/0010_rls_matrix.test.sql",
        "apps/api/src/sg_api/deps.py",
        "apps/api/src/sg_api/core/auth.py",
        "apps/web/src/proxy.ts",
        ".github/workflows/ci.yml",
        "apps/web/src/content/legal/privacy.md",
        "packages/ml/tests/test_monitoring.py",
        "apps/web/src/app/(app)/app/model/model-performance.test.tsx",
        "apps/web/e2e/journeys/helpers.ts",
        "conftest.py",
    ],
)
def test_protected_paths(path: str) -> None:
    assert fixloop.is_protected(path)


@pytest.mark.parametrize(
    "path",
    [
        "packages/ml/src/sg_ml/monitoring.py",
        "apps/api/src/sg_api/routers/models.py",
        "apps/web/src/app/(app)/app/model/monitoring-panel.tsx",
    ],
)
def test_source_paths_are_not_protected(path: str) -> None:
    assert not fixloop.is_protected(path)


def test_parse_junit() -> None:
    failures, passed = fixloop.parse_junit(JUNIT)
    assert [f.test for f in failures] == ["packages.ml.tests.test_monitoring::test_bad"]
    assert failures[0].file == "packages/ml/tests/test_monitoring.py"
    assert "AssertionError" in failures[0].message
    assert passed == {"packages.ml.tests.test_monitoring::test_ok"}


def test_parse_log_finds_located_errors() -> None:
    log = "\n".join(
        [
            "web\tTypecheck\t2026-12-04T10:00:00.0000000Z src/lib/a.ts(12,5): error TS2322: "
            "Type 'string' is not assignable to type 'number'.",
            "api\tTest\t2026-12-04T10:00:00.0000000Z FAILED apps/api/tests/test_x.py::test_y - "
            "AssertionError",
            "py\tLint\t2026-12-04T10:00:00.0000000Z packages/ml/src/sg_ml/a.py:3:1: F401 unused",
            "noise without a location",
        ]
    )
    got = fixloop.parse_log(log)
    assert [f.file for f in got] == [
        "src/lib/a.ts",
        "apps/api/tests/test_x.py",
        "packages/ml/src/sg_ml/a.py",
    ]
    assert fixloop.resolve_web_path("src/lib/a.ts") == "apps/web/src/lib/a.ts"


def _report(*failures: fixloop.Failure, related: list[str] | None = None) -> fixloop.Report:
    return fixloop.Report(
        run_id="1", branch="b", pr=7, url="u", failures=list(failures), related=related or []
    )


def test_type_error_in_source_may_be_attempted() -> None:
    rep = _report(fixloop.Failure("TS2322", "apps/web/src/lib/a.ts", "error TS2322"))
    assert rep.blocked() == []
    assert rep.edit_candidates == ["apps/web/src/lib/a.ts"]


def test_failure_in_protected_path_is_refused() -> None:
    rep = _report(fixloop.Failure("matrix", "supabase/tests/0010_rls_matrix.test.sql", "not ok 12"))
    assert any("protected" in r for r in rep.blocked())
    assert "## Guardrail" in rep.markdown()


def test_failing_test_without_related_source_is_refused() -> None:
    rep = _report(fixloop.Failure("t", "packages/ml/tests/test_x.py", "assert"))
    assert rep.blocked()
    rep = _report(
        fixloop.Failure("t", "packages/ml/tests/test_x.py", "assert"),
        related=["packages/ml/src/sg_ml/x.py"],
    )
    assert rep.blocked() == []


def test_report_excerpts_are_capped() -> None:
    long = "\n".join(f"line {i}" for i in range(500))
    rep = _report(*[fixloop.Failure(f"t{i}", "apps/web/src/a.ts", long) for i in range(30)])
    body = rep.markdown()
    assert body.count("line ") <= fixloop.MAX_EXCERPT_LINES
    assert "truncated" in body


def test_verify_diff() -> None:
    assert fixloop.verify_diff("3\t1\tapps/web/src/lib/a.ts\n") == []
    assert fixloop.verify_diff("") == ["the attempt changed nothing"]
    big = fixloop.verify_diff("150\t60\tapps/web/src/lib/a.ts\n")
    assert big == ["diff is 210 changed lines (max 200)"]
    bad = fixloop.verify_diff("1\t0\tsupabase/migrations/0001_tenancy.sql\n1\t1\ta/tests/t.py\n")
    assert len(bad) == 2


def test_regressions() -> None:
    before = {"a::t1", "a::t2"}
    after = [fixloop.Failure("a::t2", None, ""), fixloop.Failure("a::t3", None, "")]
    assert fixloop.regressions(before, after) == ["a::t2"]


def test_imports_of_python_and_ts(tmp_path: Path) -> None:
    (tmp_path / "packages/ml/src/sg_ml").mkdir(parents=True)
    (tmp_path / "packages/ml/src/sg_ml/monitoring.py").write_text("")
    (tmp_path / "apps/web/src/lib").mkdir(parents=True)
    (tmp_path / "apps/web/src/lib/utils.ts").write_text("")
    (tmp_path / "apps/web/src/app").mkdir(parents=True)
    (tmp_path / "apps/web/src/app/panel.tsx").write_text("")
    py = fixloop.imports_of(
        "packages/ml/tests/test_m.py",
        "from sg_ml import x\nfrom sg_ml.monitoring import y\n",
        tmp_path,
    )
    assert py == ["packages/ml/src/sg_ml/monitoring.py"]
    ts = fixloop.imports_of(
        "apps/web/src/app/panel.test.tsx",
        'import { cn } from "@/lib/utils";\nimport { P } from "./panel";\nimport x from "react";\n',
        tmp_path,
    )
    assert ts == ["apps/web/src/app/panel.tsx", "apps/web/src/lib/utils.ts"]


def test_instructions_list_protected_paths() -> None:
    text = fixloop.instructions()
    assert "supabase/migrations/**" in text and "any test file" in text


def test_parse_log_biome_and_unlocated_errors() -> None:
    log = "\n".join(
        [
            "lint\tX\t2026-12-04T06:07:02.0Z pnpm-lock.yaml format ━━━━━━━━━━",
            "lint\tX\t2026-12-04T06:07:02.1Z ##[error]File content differs from formatting output",
            "lint\tX\t2026-12-04T06:07:04.5Z ##[error]Process completed with exit code 1.",
            "contracts\tX\t2026-12-04T06:08:41.0Z ##[error]TypeError: boom",
        ]
    )
    got = fixloop.parse_log(log)
    assert got[0].file == "pnpm-lock.yaml"
    assert [f.test for f in got[1:]] == [
        "lint: File content differs from formatting output",
        "contracts: TypeError: boom",
    ]
    rep = _report(*got[1:])
    assert "no failing test or located error found in the run" in rep.blocked()
