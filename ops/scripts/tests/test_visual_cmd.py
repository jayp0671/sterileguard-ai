from __future__ import annotations

from typer.testing import CliRunner

from sg_cli import core
from sg_cli.commands import testing
from sg_cli.main import app

runner = CliRunner()


def test_visual_build_points_only_at_the_mock() -> None:
    env = testing.VISUAL_ENV
    assert env["NEXT_PUBLIC_SUPABASE_URL"] == env["NEXT_PUBLIC_API_URL"] == testing.VISUAL_MOCK
    assert env["NEXT_PUBLIC_APP_ENV"] != "production"  # /app/style and the pseudo-locale
    assert not env["NEXT_PUBLIC_POSTHOG_KEY"]


def test_visual_args_use_the_visual_config() -> None:
    assert testing.visual_args(False) == ["-c", "playwright.visual.config.ts"]
    assert testing.visual_args(True)[-1] == "--update-snapshots"


def test_visual_dry_run_builds_then_runs() -> None:
    core.OPTIONS.json = False
    result = runner.invoke(app, ["--dry-run", "test", "visual", "--rtl", "ar"])
    core.OPTIONS.dry_run = False
    assert result.exit_code == 0, result.output
    out = result.output.replace("\n", " ")
    assert "i18n pseudo" in out and "build" in out and "playwright.visual.config.ts" in out
