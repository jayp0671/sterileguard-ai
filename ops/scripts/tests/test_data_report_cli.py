"""sg data report (SG-29): the thin CLI over sg_data.quality. Synthetic CSV only, no database."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from typer.testing import CliRunner

from sg_cli import core
from sg_cli.commands import data
from sg_cli.main import app

runner = CliRunner()


@pytest.fixture
def synthetic_csv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("SG_ROOT", str(tmp_path))
    core.OPTIONS.dry_run = False
    core.OPTIONS.json = False
    rng = np.random.default_rng(11)
    n = 35
    df = pd.DataFrame(
        {
            "date": pd.bdate_range("2030-02-04", periods=n).date,
            "regular_patients": rng.integers(250, 450, n),
            "morning_staff_present": rng.integers(2, 6, n),
            "ot_labor_hours": rng.gamma(2.0, 3.0, n).round(2),
        }
    )
    path = tmp_path / "synthetic.csv"
    df.to_csv(path, index=False)
    return path


def test_report_from_csv_writes_markdown(synthetic_csv: Path, tmp_path: Path) -> None:
    out = tmp_path / "out" / "real-quality.md"
    res = runner.invoke(app, ["data", "report", "--csv", str(synthetic_csv), "--out", str(out)])
    assert res.exit_code == 0, res.output
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# Data quality: real days")
    assert "| Mon |" in text or "| Mon | " in text
    assert "35 rows" in res.output


def test_default_output_path(synthetic_csv: Path, tmp_path: Path) -> None:
    res = runner.invoke(
        app, ["data", "report", "--source", "simulated", "--csv", str(synthetic_csv)]
    )
    assert res.exit_code == 0, res.output
    assert (tmp_path / "ops" / "reports" / "data" / "simulated-quality.md").exists()


def test_json_and_dry_run(synthetic_csv: Path, tmp_path: Path) -> None:
    res = runner.invoke(app, ["--json", "--dry-run", "data", "report", "--csv", str(synthetic_csv)])
    assert res.exit_code == 0, res.output
    payload = json.loads(res.stdout[res.stdout.index("{") :])
    assert payload["report"].endswith(".md")
    assert payload["dry_run"] is True
    assert not (tmp_path / "ops" / "reports" / "data" / "real-quality.md").exists()
    core.OPTIONS.dry_run = False
    core.OPTIONS.json = False


@pytest.mark.parametrize(
    ("args", "msg"),
    [(["--source", "fake"], "real or simulated"), (["--env", "prod"], "never prod")],
)
def test_bad_options(synthetic_csv: Path, args: list[str], msg: str) -> None:
    res = runner.invoke(app, ["data", "report", "--csv", str(synthetic_csv), *args])
    assert res.exit_code != 0
    assert msg in res.output


def test_sql_selects_no_identifiers_or_notes() -> None:
    sql = data.report_sql()
    assert "notes" not in sql
    assert "created_by" not in sql.split("from")[0]
    assert "%(source)s" in sql and "%(dept)s" in sql
