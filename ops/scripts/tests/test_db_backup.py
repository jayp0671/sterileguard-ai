"""SG-30: sg db backup and restore guards. No database, no network."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from sg_cli.commands import db
from sg_cli.main import app

runner = CliRunner()


def test_backup_name_is_utc_stamped_ciphertext() -> None:
    now = datetime(2026, 12, 4, 22, 5, tzinfo=UTC)
    assert db.backup_name("staging", now) == "sg-staging-20261204T2205Z.dump.age"


def test_backup_needs_an_age_public_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BACKUP_AGE_RECIPIENT", raising=False)
    result = runner.invoke(app, ["--dry-run", "db", "backup", "--env", "local"])
    assert result.exit_code != 0
    assert "age public key" in result.output


def test_backup_dry_run_never_prints_the_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUPABASE_DB_URL", "postgresql://postgres:s3cret@127.0.0.1:54322/postgres")
    result = runner.invoke(
        app, ["--dry-run", "db", "backup", "--env", "local", "--recipient", "age1example"]
    )
    assert result.exit_code == 0, result.output
    assert "s3cret" not in result.output
    assert "age1example" in result.output and "would run pg_dump" in result.output


def test_restore_refuses_a_hosted_target(tmp_path: Path) -> None:
    f = tmp_path / "x.dump.age"
    key = tmp_path / "key.txt"
    f.write_bytes(b"x")
    key.write_text("x")
    result = runner.invoke(
        app,
        [
            "db",
            "restore",
            str(f),
            "--identity",
            str(key),
            "--target",
            "postgresql://u:p@db.example.supabase.co:5432/postgres",
        ],
    )
    assert result.exit_code != 0
    assert "local database" in result.output


def test_pipe_raises_and_removes_partial_output(tmp_path: Path) -> None:
    out = tmp_path / "out.bin"
    fail = [sys.executable, "-c", "import sys; sys.stdout.write('x'); sys.exit(3)"]
    cat = [sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read())"]
    with pytest.raises(SystemExit, match="exited 3"):
        db._pipe(fail, cat, out)
    assert not out.exists()
    ok = [sys.executable, "-c", "print('hello')"]
    db._pipe(ok, cat, out)
    assert out.read_text().strip() == "hello"


def test_pipe_can_tolerate_restore_warnings(tmp_path: Path) -> None:
    ok = [sys.executable, "-c", "print('x')"]
    warn = [sys.executable, "-c", "import sys; sys.stdin.read(); sys.exit(1)"]
    assert db._pipe(ok, warn, tolerate_second=True) == 1
    with pytest.raises(SystemExit):
        db._pipe(ok, warn)
