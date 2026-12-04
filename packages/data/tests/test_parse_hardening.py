"""SG-28 Part A upload hardening: zip bomb guard and parsing in a child process with a timeout."""

from __future__ import annotations

import io
import zipfile

import pytest
from openpyxl import Workbook

from sg_data.imports import parse
from sg_data.imports.parse import ParseError, check_zip_bomb, parse_bytes, parse_bytes_isolated


def _xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["date", "patients"])
    ws.append(["2026-11-02", 120])
    ws.append(["2026-11-03", 140])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, body in entries.items():
            zf.writestr(name, body)
    return buf.getvalue()


def test_zip_bomb_ratio_is_rejected() -> None:
    data = _zip({"xl/worksheets/sheet1.xml": b"0" * (2 * 1024 * 1024)})
    with pytest.raises(ParseError, match="100x"):
        check_zip_bomb(data)
    with pytest.raises(ParseError, match="100x"):
        parse_bytes(data, "bomb.xlsx")


def test_zip_bomb_total_size_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(parse, "MAX_UNCOMPRESSED_BYTES", 1000)
    monkeypatch.setattr(parse, "MAX_COMPRESSION_RATIO", 10**9)
    data = _zip({"a.xml": bytes(range(256)) * 8})
    with pytest.raises(ParseError, match="50 MB"):
        check_zip_bomb(data)


def test_not_a_zip_is_rejected() -> None:
    with pytest.raises(ParseError, match="not a valid workbook"):
        check_zip_bomb(b"PK\x03\x04 not really a zip")


def test_normal_workbook_passes() -> None:
    data = _xlsx()
    check_zip_bomb(data)
    df, report = parse_bytes(data, "ok.xlsx")
    assert report.rows == 2
    assert list(df.columns) == ["date", "patients"]


def test_isolated_parse_matches_in_process() -> None:
    data = _xlsx()
    df, report = parse_bytes_isolated(data, "ok.xlsx")
    expected, _ = parse_bytes(data, "ok.xlsx")
    assert report.rows == 2
    assert df.equals(expected)


def test_isolated_parse_returns_parse_errors() -> None:
    with pytest.raises(ParseError, match="unsupported file type"):
        parse_bytes_isolated(b"x", "notes.txt")


def test_isolated_parse_times_out() -> None:
    with pytest.raises(ParseError, match="longer than"):
        parse_bytes_isolated(_xlsx(), "ok.xlsx", timeout=0.001)
