"""sg ml freeze-thresholds (SG-29): the wrapper never writes unless --apply is given, and a
global --dry-run still computes but never writes. No database: core.run and db_url are faked."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from sg_cli import core
from sg_cli.commands import db
from sg_cli.main import app

runner = CliRunner()


@pytest.fixture
def calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[list[dict[str, Any]]]:
    monkeypatch.setenv("SG_ROOT", str(tmp_path))
    core.OPTIONS.dry_run = False
    core.OPTIONS.json = False
    seen: list[dict[str, Any]] = []

    def fake_run(
        cmd: Sequence[str], cwd: Path | None = None, env: Mapping[str, str] | None = None, **_: Any
    ) -> int:
        seen.append({"cmd": list(cmd), "env": dict(env or {}), "dry": core.OPTIONS.dry_run})
        return 0

    monkeypatch.setattr(core, "run", fake_run)
    monkeypatch.setattr(db, "db_url", lambda env: f"postgresql://fake-{env}")
    yield seen
    core.OPTIONS.dry_run = False
    core.OPTIONS.json = False


def test_default_is_a_dry_run(calls: list[dict[str, Any]]) -> None:
    res = runner.invoke(app, ["ml", "freeze-thresholds", "--env", "staging"])
    assert res.exit_code == 0, res.output
    (call,) = calls
    assert call["cmd"][-1] != "--apply" and "--apply" not in call["cmd"]
    assert call["env"]["SG_ML_DB_URL"] == "postgresql://fake-staging"
    assert "nothing written" in res.output


def test_global_dry_run_computes_but_never_writes(calls: list[dict[str, Any]]) -> None:
    res = runner.invoke(app, ["--dry-run", "ml", "freeze-thresholds", "--apply"])
    assert res.exit_code == 0, res.output
    (call,) = calls
    assert "--apply" not in call["cmd"]
    assert call["dry"] is False  # the read-only computation runs
    assert core.OPTIONS.dry_run is True  # and the flag is restored


def test_apply_passes_through(calls: list[dict[str, Any]]) -> None:
    res = runner.invoke(app, ["ml", "freeze-thresholds", "--apply", "--method", "terciles"])
    assert res.exit_code == 0, res.output
    assert calls[0]["cmd"][-1] == "--apply"
    assert "terciles" in calls[0]["cmd"]


@pytest.mark.parametrize("args", [["--env", "prod"], ["--method", "deciles"]])
def test_bad_options(calls: list[dict[str, Any]], args: list[str]) -> None:
    res = runner.invoke(app, ["ml", "freeze-thresholds", *args])
    assert res.exit_code != 0
    assert calls == []
