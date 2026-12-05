"""sg i18n: message files, hard-coded string lint, pseudo-locale and NIM translation (SG-27).

Message files live in apps/web/src/messages/<locale>.json (ICU syntax, next-intl). English is
the source. Other locales carry `_meta` (machine_translated, reviewed, source_hash per key).

- `check`: missing and stale keys per locale, ICU placeholder mismatches, and the JSX literal
  ratchet: no file may have more hard-coded UI strings than ops/i18n/literal-baseline.json
  allows (the baseline only goes down; `extract --update-baseline` rewrites it).
- `extract`: list hard-coded JSX strings per file.
- `pseudo`: build the `xx` pseudo-locale (accented, 30% longer, bracketed) for overflow checks.
- `translate --locale es` (or `--all`): send new or changed English keys to NIM in batches of
  50 with the glossary in ops/prompts/i18n/glossary.yaml, keep ICU placeholders, and mark the
  result machine translated and unreviewed.

A draft marked `_meta.partial: true` (SG-32, ADR-0019) may miss keys: they show in English, and
`check` reports its coverage instead of failing. Stale keys and placeholder errors still fail.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import typer

from sg_cli import core

app = typer.Typer(no_args_is_help=True)

SOURCE = "en"
META = "_meta"
# Prompt names for the target languages (SG-32 Part A); the code stays the file name.
LANGUAGES = {
    "es": "Spanish",
    "pt": "Portuguese (Brazil)",
    "ht": "Haitian Creole",
    "fr": "French",
    "zh-CN": "Simplified Chinese",
    "hi": "Hindi",
    "gu": "Gujarati",
    "tl": "Tagalog",
    "vi": "Vietnamese",
    "ko": "Korean",
    "ar": "Arabic",
    "pl": "Polish",
    "ru": "Russian",
}
BATCH = 50
# Text that may stay literal in JSX: brand, units and symbols.
ALLOW = re.compile(
    r"^(SterileGuard( AI)?|AI|h|hrs?|%|PM|AM|OK|CSV|TOTP|PHI|SHAP|ID|Ctrl K|v\d+|[\W\d_]+)$"
)
# Text between a tag's '>' and the next '<' (may span lines). A '>' that is part of '=>', '->'
# or '>=' is not a tag end.
JSX_TEXT = re.compile(r"(?<![=\-])>(?!=)\s*([^<>{}]*[A-Za-z][^<>{}]*?)\s*<")
# Matches that are code, not prose: ternaries, comparisons, arrows, member calls, generics.
CODE = re.compile(
    r"(\?\s*[(\"']|\)\s*:|\"\s*:|&&|\|\||[=!]==|=>|^[=)&|:;,.]|\w\.\w+\s*[(=!<>&|]|"
    r"\bas (?:number|string|const)\b|;\s*$|;\s*(?:const|let|return)\b|^\(|\w\s+\?\s+\w+\s+:)"
)
COMMENTS = re.compile(r"/\*.*?\*/|(?<![:\w\"'])//[^\n]*", re.S)
JSX_ATTR = re.compile(
    r"\b(?:aria-label|placeholder|title|alt|label|description)=\"([^\"]*[A-Za-z][^\"]*)\""
)


# -- files ---------------------------------------------------------------------------------
def web_dir(root: Path) -> Path:
    return root / "apps" / "web"


def messages_dir(root: Path) -> Path:
    return web_dir(root) / "src" / "messages"


def baseline_path(root: Path) -> Path:
    return root / "ops" / "i18n" / "literal-baseline.json"


def load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def dump(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def flatten(tree: dict[str, Any], prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in tree.items():
        if key == META:
            continue
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(flatten(value, path))
        else:
            out[path] = str(value)
    return out


def unflatten(flat: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for path, value in flat.items():
        node = out
        *parents, leaf = path.split(".")
        for p in parents:
            node = node.setdefault(p, {})
        node[leaf] = value
    return out


def source_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


# -- ICU -----------------------------------------------------------------------------------
def icu_arguments(message: str) -> set[str]:
    """Argument names in an ICU message, including plural/select arguments and nested ones.

    A small brace walker: `{name}`, `{n, number}`, `{n, plural, one {# day} other {# days}}`.
    Quoted literals ('{') are skipped as ICU does.
    """
    names: set[str] = set()
    i, n = 0, len(message)
    stack: list[str] = []  # "arg" for an argument body, "text" for a sub-message
    while i < n:
        c = message[i]
        if c == "'" and i + 1 < n and message[i + 1] in "{}'":
            end = message.find("'", i + 1)
            i = (end + 1) if end != -1 else n
            continue
        if c == "{":
            if stack and stack[-1] == "arg":
                stack.append("text")  # sub-message of plural/select
            else:
                m = re.match(r"\{\s*([A-Za-z_][\w]*)\s*([,}])", message[i:])
                if not m:
                    raise ValueError(f"bad ICU argument at {i}: {message!r}")
                names.add(m.group(1))
                stack.append("arg")
        elif c == "}":
            if not stack:
                raise ValueError(f"unbalanced '}}' in {message!r}")
            stack.pop()
        i += 1
    if stack:
        raise ValueError(f"unbalanced '{{' in {message!r}")
    return names


# -- JSX literals --------------------------------------------------------------------------
def source_files(root: Path) -> Iterator[Path]:
    src = web_dir(root) / "src"
    for path in sorted(src.rglob("*.tsx")):
        rel = path.relative_to(src).as_posix()
        if ".test." in rel or rel.startswith("components/ui/") or rel.startswith("test/"):
            continue
        if "/style/" in rel:  # dev-only style gallery
            continue
        yield path


def literals(text: str) -> list[str]:
    """Hard-coded UI strings: JSX text and user-facing attributes, comments and code skipped."""
    text = COMMENTS.sub("", text)
    found = [" ".join(m.split()) for m in JSX_TEXT.findall(text)]
    found = [s for s in found if not CODE.search(s)]
    found += JSX_ATTR.findall(text)
    return [s for s in found if re.search(r"[A-Za-z]{2}", s) and not ALLOW.match(s)]


def literal_counts(root: Path) -> dict[str, list[str]]:
    src = web_dir(root) / "src"
    out: dict[str, list[str]] = {}
    for path in source_files(root):
        found = literals(path.read_text(encoding="utf-8"))
        if found:
            out[path.relative_to(src).as_posix()] = found
    return out


# -- checks --------------------------------------------------------------------------------
def coverage(root: Path) -> dict[str, float]:
    """Share of English keys each locale translates (1.0 for complete files)."""
    folder = messages_dir(root)
    source = flatten(load(folder / f"{SOURCE}.json"))
    out: dict[str, float] = {}
    for path in sorted(folder.glob("*.json")):
        if path.stem in (SOURCE, "xx"):
            continue
        flat = flatten(load(path))
        out[path.stem] = round(len(set(source) & set(flat)) / max(len(source), 1), 3)
    return out


def check_messages(root: Path) -> list[str]:
    folder = messages_dir(root)
    source = flatten(load(folder / f"{SOURCE}.json"))
    problems: list[str] = []
    for key, msg in source.items():
        try:
            icu_arguments(msg)
        except ValueError as exc:
            problems.append(f"{SOURCE}: {key}: {exc}")
    for path in sorted(folder.glob("*.json")):
        locale = path.stem
        if locale in (SOURCE, "xx"):
            continue
        tree = load(path)
        flat = flatten(tree)
        partial = bool((tree.get(META) or {}).get("partial"))
        if not partial:
            for key in sorted(set(source) - set(flat)):
                problems.append(f"{locale}: missing key {key}")
        for key in sorted(set(flat) - set(source)):
            problems.append(f"{locale}: stale key {key} (not in {SOURCE}.json)")
        for key in sorted(set(source) & set(flat)):
            try:
                want, got = icu_arguments(source[key]), icu_arguments(flat[key])
            except ValueError as exc:
                problems.append(f"{locale}: {key}: {exc}")
                continue
            if want != got:
                problems.append(
                    f"{locale}: {key}: placeholders {sorted(got)} differ from {sorted(want)}"
                )
    return problems


def check_literals(root: Path) -> list[str]:
    path = baseline_path(root)
    baseline: dict[str, int] = load(path) if path.exists() else {}
    problems = []
    for rel, found in literal_counts(root).items():
        allowed = baseline.get(rel, 0)
        if len(found) > allowed:
            problems.append(
                f"{rel}: {len(found)} hard-coded UI strings (baseline {allowed}); "
                "move them to messages (sg i18n extract lists them)"
            )
    return problems


@app.command("check", help="Missing/stale keys, ICU placeholders, hard-coded JSX strings.")
def check() -> None:
    root = core.repo_root()
    result = core.Result("i18n", "check")
    problems = check_messages(root) + check_literals(root)
    for p in problems:
        result.add(f"- FAIL {p}")
    counts = literal_counts(root)
    remaining = sum(len(v) for v in counts.values())
    cov = coverage(root)
    for locale, share in cov.items():
        if share < 1:
            result.add(f"- {locale}: {share:.0%} translated (partial draft, rest shows in English)")
    if not problems:
        result.add(f"ok: message files agree; {remaining} hard-coded strings left (baseline)")
    result.ok = not problems
    result.data.update(problems=problems, hard_coded_remaining=remaining, coverage=cov)
    result.finish()


@app.command("extract", help="List hard-coded JSX strings per file.")
def extract(
    update_baseline: bool = typer.Option(
        False, "--update-baseline", help="Rewrite the ratchet baseline (it may only go down)."
    ),
) -> None:
    root = core.repo_root()
    result = core.Result("i18n", "extract")
    counts = literal_counts(root)
    for rel, found in sorted(counts.items(), key=lambda kv: -len(kv[1])):
        result.add(f"## {rel} ({len(found)})")
        for s in found:
            result.add(f"- {s}")
    total = sum(len(v) for v in counts.values())
    result.add(f"total: {total} in {len(counts)} files")
    if update_baseline and not core.OPTIONS.dry_run:
        path = baseline_path(root)
        old: dict[str, int] = load(path) if path.exists() else {}
        new = {rel: len(found) for rel, found in sorted(counts.items())}
        grew = [r for r, c in new.items() if c > old.get(r, 0)] if old else []
        if grew:
            result.ok = False
            result.add(f"baseline would grow for {', '.join(grew)}; extract those strings first")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            dump(path, new)
            result.add(f"baseline written: {path.relative_to(root).as_posix()}")
    result.data.update(total=total, files={k: len(v) for k, v in counts.items()})
    result.finish()


# -- pseudo-locale -------------------------------------------------------------------------
ACCENTS = str.maketrans(
    "aeiouyAEIOUYcCnN",
    "àéîõüýÀÉÎÕÜÝçÇñÑ",
)


def pseudo_text(message: str) -> str:
    """Accent the literal text, keep ICU syntax, pad by 30%, and bracket the result."""
    out: list[str] = []
    depth = 0
    i = 0
    while i < len(message):
        c = message[i]
        if c == "<":  # rich-text tags (<link>...</link>) stay as they are
            tag = re.match(r"</?[A-Za-z][\w-]*>", message[i:])
            if tag:
                out.append(tag.group(0))
                i += len(tag.group(0))
                continue
        if c == "{":
            # Keep the argument name and keywords; sub-messages after a comma are text again.
            m = re.match(r"\{\s*[A-Za-z_]\w*\s*(,\s*\w+\s*(,\s*)?)?", message[i:])
            if m:
                out.append(m.group(0))
                i += len(m.group(0))
                depth += 1
                continue
        if c == "}":
            depth = max(0, depth - 1)
            out.append(c)
            i += 1
            continue
        # plural/select selectors like "one " or "=0 " before a '{' stay as they are
        sel = re.match(r"(=?\w+)\s*\{", message[i:]) if depth else None
        if sel and (i == 0 or message[i - 1] in " }"):
            out.append(sel.group(1))
            i += len(sel.group(1))
            continue
        out.append(c.translate(ACCENTS))
        i += 1
    text = "".join(out)
    # Padding comes in word-sized chunks so it wraps like real text (no 60-char unbreakable run).
    n = max(1, round(len(message) * 0.3))
    pad = " ".join("~" * min(6, n - k) for k in range(0, n, 6))
    return f"[{text} {pad}]"


@app.command("pseudo", help="Build the xx pseudo-locale from en.json (layout and coverage).")
def pseudo() -> None:
    root = core.repo_root()
    result = core.Result("i18n", "pseudo")
    source = flatten(load(messages_dir(root) / f"{SOURCE}.json"))
    out = {k: pseudo_text(v) for k, v in source.items()}
    for k, v in out.items():
        if icu_arguments(v) != icu_arguments(source[k]):
            result.ok = False
            result.add(f"- FAIL pseudo broke placeholders in {k}")
    path = messages_dir(root) / "xx.json"
    if not core.OPTIONS.dry_run and result.ok:
        dump(path, unflatten(out))
    result.add(f"{len(out)} keys -> {path.relative_to(root).as_posix()}")
    result.finish()


# -- translation ---------------------------------------------------------------------------
def glossary(root: Path) -> dict[str, dict[str, str]]:
    import yaml

    path = root / "ops" / "prompts" / "i18n" / "glossary.yaml"
    data: dict[str, dict[str, str]] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data


def pending(source: dict[str, str], target_tree: dict[str, Any]) -> dict[str, str]:
    """Keys that are new, or whose English changed since they were translated."""
    target = flatten(target_tree)
    hashes: dict[str, str] = (target_tree.get(META) or {}).get("source_hash", {})
    return {k: v for k, v in source.items() if k not in target or hashes.get(k) != source_hash(v)}


def translation_prompt(locale: str, terms: dict[str, str], batch: dict[str, str]) -> str:
    rules = "\n".join(f'- "{en}" -> "{tr}"' for en, tr in terms.items())
    return (
        f"Translate the JSON values from English to {LANGUAGES.get(locale, locale)} for a "
        "hospital sterile processing "
        "staffing app. Keep every ICU placeholder and plural/select keyword exactly as it is "
        "(text inside {...} that names an argument, and keywords like plural, one, other). "
        "Keep the keys. Use these required terms:\n"
        f"{rules}\n"
        "Answer with one JSON object only.\n\n" + json.dumps(batch, ensure_ascii=False, indent=2)
    )


def merge_translations(
    target_tree: dict[str, Any], source: dict[str, str], done: dict[str, str]
) -> dict[str, Any]:
    flat = flatten(target_tree)
    flat.update(done)
    flat = {k: flat[k] for k in source if k in flat}  # source order; drop stale keys
    meta = dict(target_tree.get(META) or {})
    hashes = dict(meta.get("source_hash") or {})
    hashes.update({k: source_hash(source[k]) for k in done})
    meta.update(
        machine_translated=True,
        reviewed=False,
        note="Draft, needs human review. Machine translated from en.json.",
        source_hash={k: hashes[k] for k in flat if k in hashes},
    )
    if set(source) <= set(flat):
        meta.pop("partial", None)
    else:
        meta["partial"] = True
    tree = unflatten(flat)
    return {META: meta, **tree}


@app.command("translate", help="Translate new or changed English keys with NIM (needs key).")
def translate(
    locale: str = typer.Option("", "--locale", help="Target locale, e.g. es"),
    all_locales: bool = typer.Option(False, "--all", help="Every locale in LANGUAGES."),
) -> None:
    root = core.repo_root()
    result = core.Result("i18n", "translate")
    if not locale and not all_locales:
        result.ok = False
        result.add("pass --locale <code> or --all")
        result.finish()
        return
    targets = list(LANGUAGES) if all_locales else [locale]
    folder = messages_dir(root)
    source = flatten(load(folder / f"{SOURCE}.json"))
    plans = {}
    for loc in targets:
        path = folder / f"{loc}.json"
        tree = load(path) if path.exists() else {}
        plans[loc] = (path, tree, pending(source, tree))
        result.add(f"{len(plans[loc][2])} keys to translate into {loc} (batches of {BATCH})")
    result.data.update(pending={loc: len(p[2]) for loc, p in plans.items()})
    if core.OPTIONS.dry_run or not any(p[2] for p in plans.values()):
        result.finish()
        return
    key = os.environ.get("NIM_API_KEY") or core.env_value("NIM_API_KEY")
    if not key:
        result.ok = False
        result.add("NIM_API_KEY is not set (ops/runbooks/nim.md)")
        result.finish()
        return
    from sg_agents.nim import NimClient, load_config

    client = NimClient(load_config(), mode="live", api_key=key)
    for loc, (path, target_tree, todo) in plans.items():
        if not todo:
            continue
        done = _translate_locale(client, root, loc, todo, result)
        dump(path, merge_translations(target_tree, source, done))
        rel = path.relative_to(root).as_posix()
        result.add(f"wrote {len(done)} keys to {rel}; review the diff")
    result.finish()


def _translate_locale(
    client: Any, root: Path, locale: str, todo: dict[str, str], result: core.Result
) -> dict[str, str]:
    terms = glossary(root).get(locale, {})
    items = list(todo.items())
    done: dict[str, str] = {}

    async def run_batch(batch: dict[str, str]) -> dict[str, str]:
        out = await client.chat(
            "translation",
            "i18n/v1",
            [{"role": "user", "content": translation_prompt(locale, terms, batch)}],
            input_hash=hashlib.sha256(json.dumps(batch).encode()).hexdigest(),
            max_tokens=4000,
        )
        text = out.text.strip().removeprefix("```json").removesuffix("```").strip()
        parsed: dict[str, str] = json.loads(text)
        return parsed

    for start in range(0, len(items), BATCH):
        batch = dict(items[start : start + BATCH])
        try:
            got = asyncio.run(run_batch(batch))
        except Exception as exc:
            result.ok = False
            result.add(f"- FAIL {locale} batch {start // BATCH + 1}: {type(exc).__name__}")
            continue
        for k, v in got.items():
            if k not in batch:
                continue
            if icu_arguments(v) != icu_arguments(batch[k]):
                result.add(f"- skipped {locale} {k}: placeholders changed")
                continue
            done[k] = v
    return done
