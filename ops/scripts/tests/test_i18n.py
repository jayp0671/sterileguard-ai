from __future__ import annotations

import json
from pathlib import Path

import pytest

from sg_cli.commands import i18n


def test_icu_arguments_simple_plural_and_quotes() -> None:
    assert i18n.icu_arguments("Hello {name}") == {"name"}
    assert i18n.icu_arguments("{n, plural, one {# day} other {# days of {what}}}") == {
        "n",
        "what",
    }
    assert i18n.icu_arguments("{v, number} h, '{literal}'") == {"v"}
    assert i18n.icu_arguments("No arguments") == set()


@pytest.mark.parametrize("bad", ["{open", "close}", "{ 1bad}"])
def test_icu_arguments_rejects_broken_messages(bad: str) -> None:
    with pytest.raises(ValueError):
        i18n.icu_arguments(bad)


def test_flatten_and_unflatten_skip_meta() -> None:
    tree = {"_meta": {"reviewed": False}, "a": {"b": "x", "c": {"d": "y"}}}
    flat = i18n.flatten(tree)
    assert flat == {"a.b": "x", "a.c.d": "y"}
    assert i18n.unflatten(flat) == {"a": {"b": "x", "c": {"d": "y"}}}


def test_pseudo_keeps_placeholders_and_pads() -> None:
    msg = "Most likely {p50} h, {n, plural, one {# day} other {# days}}"
    out = i18n.pseudo_text(msg)
    assert out.startswith("[") and out.endswith("]")
    assert i18n.icu_arguments(out) == {"p50", "n"}
    assert len(out) > len(msg) * 1.3
    assert "ò" in out or "é" in out or "à" in out


def test_literals_find_jsx_text_and_attributes() -> None:
    src = '<p>Plan tomorrow</p><Input placeholder="Search" /><span>{x}</span><b>%</b>'
    assert i18n.literals(src) == ["Plan tomorrow", "Search"]


def write_messages(root: Path, en: dict, es: dict) -> None:
    folder = root / "apps" / "web" / "src" / "messages"
    folder.mkdir(parents=True)
    (folder / "en.json").write_text(json.dumps(en), encoding="utf-8")
    (folder / "es.json").write_text(json.dumps(es), encoding="utf-8")


def test_check_messages_reports_missing_stale_and_placeholders(tmp_path: Path) -> None:
    write_messages(
        tmp_path,
        {"a": {"hi": "Hi {name}", "bye": "Bye"}},
        {"_meta": {}, "a": {"hi": "Hola {nombre}", "old": "Viejo"}},
    )
    problems = i18n.check_messages(tmp_path)
    assert any("missing key a.bye" in p for p in problems)
    assert any("stale key a.old" in p for p in problems)
    assert any("a.hi: placeholders" in p for p in problems)


def test_literal_ratchet(tmp_path: Path) -> None:
    src = tmp_path / "apps" / "web" / "src" / "app"
    src.mkdir(parents=True)
    (src / "page.tsx").write_text("<h1>Forecast</h1><p>Tomorrow</p>", encoding="utf-8")
    assert i18n.check_literals(tmp_path) == [
        "app/page.tsx: 2 hard-coded UI strings (baseline 0); "
        "move them to messages (sg i18n extract lists them)"
    ]
    base = tmp_path / "ops" / "i18n"
    base.mkdir(parents=True)
    (base / "literal-baseline.json").write_text('{"app/page.tsx": 2}', encoding="utf-8")
    assert i18n.check_literals(tmp_path) == []


def test_pending_and_merge_track_source_hashes() -> None:
    source = {"a.x": "One", "a.y": "Two"}
    target = {"_meta": {"source_hash": {"a.x": i18n.source_hash("One")}}, "a": {"x": "Uno"}}
    assert i18n.pending(source, target) == {"a.y": "Two"}
    merged = i18n.merge_translations(target, source, {"a.y": "Dos"})
    assert merged["a"] == {"x": "Uno", "y": "Dos"}
    assert merged["_meta"]["machine_translated"] is True
    assert merged["_meta"]["reviewed"] is False
    assert set(merged["_meta"]["source_hash"]) == {"a.x", "a.y"}
    changed = {"a.x": "One!", "a.y": "Two"}
    assert i18n.pending(changed, merged) == {"a.x": "One!"}


def test_translation_prompt_has_glossary_and_rules() -> None:
    text = i18n.translation_prompt("es", {"overtime": "horas extra"}, {"k": "Overtime {h}"})
    assert '"overtime" -> "horas extra"' in text
    assert "ICU placeholder" in text
    assert '"k": "Overtime {h}"' in text


def test_pseudo_keeps_rich_text_tags() -> None:
    out = i18n.pseudo_text("See the <link>Cookie Policy</link>.")
    assert "<link>" in out and "</link>" in out
