"""SG-31 Part A: `sg fix run` end to end in a throwaway git repo, with a stand-in fixer instead
of Aider and NIM (no key in tests). A seeded type error is fixed and verified; a failure in a
protected path is refused with a report and no code change."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from sg_cli import core, fixloop
from sg_cli.commands import fix


def _clean_env() -> dict[str, str]:
    """Inside a git hook (pre-push) GIT_DIR and friends point at the real repository: never let
    them reach a git command run against the throwaway repo."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True, env=_clean_env()
    ).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Also for the git commands sg fix runs through sg_cli.core (they inherit os.environ).
    for var in [k for k in os.environ if k.startswith("GIT_")]:
        monkeypatch.delenv(var)
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@example.test")
    _git(tmp_path, "config", "user.name", "t")
    src = tmp_path / "apps/web/src/lib"
    src.mkdir(parents=True)
    (src / "a.ts").write_text('export const n: number = "seeded";\n', encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "seed")
    monkeypatch.setattr(core, "repo_root", lambda: tmp_path)
    monkeypatch.setenv("NIM_API_KEY", "test-not-a-key")
    monkeypatch.setattr(fix, "_installed", lambda name: True)
    return tmp_path


def _report(file: str) -> fixloop.Report:
    return fixloop.Report(
        run_id="42",
        branch="sg-99/x",
        pr=7,
        url="https://example.test/run/42",
        failures=[fixloop.Failure("TS2322", file, f"{file}(1,14): error TS2322")],
    )


def _run(repo: Path, out: Path) -> dict[str, Any]:
    fix.run_cmd(run="42", out=str(out))
    return dict(json.loads(out.read_text(encoding="utf-8")))


def test_seeded_type_error_is_fixed_and_verified(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fix, "build_report", lambda run: _report("apps/web/src/lib/a.ts"))
    calls: list[list[str]] = []

    def fake_fixer(prompt_path: Path, files: list[str]) -> int:
        calls.append(files)
        # The prompt carries the guardrail rules and the report.
        prompt = prompt_path.read_text(encoding="utf-8")
        assert "supabase/migrations/**" in prompt and "TS2322" in prompt
        (repo / "apps/web/src/lib/a.ts").write_text(
            "export const n: number = 1;\n", encoding="utf-8"
        )
        return 0

    monkeypatch.setattr(fix, "attempt_once", fake_fixer)
    monkeypatch.setattr(fix, "_affected", lambda junit: (True, {"a::t"}, []))
    result = _run(repo, repo / "result.json")
    assert result["status"] == "fixed"
    assert calls == [["apps/web/src/lib/a.ts"]]
    assert "+export const n: number = 1;" in _git(repo, "diff")


def test_protected_failure_is_refused_without_changes(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        fix, "build_report", lambda run: _report("supabase/tests/0010_rls_matrix.test.sql")
    )

    def never(*a: object, **k: object) -> int:
        raise AssertionError("the fixer must not run behind the guardrail")

    monkeypatch.setattr(fix, "attempt_once", never)
    result = _run(repo, repo / "result.json")
    assert result["status"] == "report"
    assert any("protected" in r for r in result["reasons"])
    note = Path(result["autofix_report"]).read_text(encoding="utf-8")
    assert "Root-cause hypothesis" in note and "Suggested fix" in note
    assert _git(repo, "status", "--porcelain", "--", "apps") == ""


def test_rejected_attempts_are_rolled_back(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fix, "build_report", lambda run: _report("apps/web/src/lib/a.ts"))
    attempts = 0

    def bad_fixer(prompt_path: Path, files: list[str]) -> int:
        nonlocal attempts
        attempts += 1
        if attempts > 1:
            assert "previous attempt was rejected" in prompt_path.read_text(encoding="utf-8")
        mig = repo / "supabase/migrations"
        mig.mkdir(parents=True, exist_ok=True)
        (repo / "apps/web/src/lib/a.ts").write_text("// touched\n", encoding="utf-8")
        return 0

    monkeypatch.setattr(fix, "attempt_once", bad_fixer)
    monkeypatch.setattr(fix, "_affected", lambda junit: (False, set(), []))
    result = _run(repo, repo / "result.json")
    assert attempts == fixloop.MAX_ATTEMPTS
    assert result["status"] == "report"
    assert "sg test affected still fails" in result["attempts"][0]["problems"]
    assert _git(repo, "status", "--porcelain", "--", "apps") == ""
