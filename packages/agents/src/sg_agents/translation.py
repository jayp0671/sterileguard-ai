"""Translation agent (SG-27): shift notes between English and Spanish on request.

The API runs the PHI guard on the source text before anything reaches this module, so no
identifiers ever leave. The LLM only translates. A guardrail rejects an answer that is empty,
more than three times as long as the source, adds a number the source does not have, adds a
link, or looks like it names a person or holds contact details. Without NIM (no NIM_API_KEY, or
NIM_MODE=off), or when the answer is rejected, the result is `unavailable` and carries the
original text, so the caller shows the note as written.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cache
from typing import Any, Literal

import yaml

from sg_agents.briefing import URL
from sg_agents.nim import NimClient, NimError, cache_key, canonical, load_prompt, prompts_dir

AGENT = "translation"
PROMPT_VERSION = "v1"
MAX_INPUT_CHARS = 1000
Locale = Literal["en", "es"]
LANGUAGE_NAMES = {"en": "English", "es": "Spanish"}


@cache
def glossary_pairs() -> dict[str, str]:
    """English -> Spanish terms from ops/prompts/i18n/glossary.yaml (the UI glossary)."""
    path = prompts_dir() / "i18n" / "glossary.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {str(k): str(v) for k, v in (data.get("es") or {}).items()}


def glossary_for(target: Locale) -> dict[str, str]:
    pairs = glossary_pairs()
    return pairs if target == "es" else {v: k for k, v in pairs.items()}


def build_input(text: str, target: Locale) -> dict[str, Any]:
    """The only thing the LLM sees: the guarded source text, the target and the glossary."""
    return {"target": target, "text": " ".join(text.split()), "glossary": glossary_for(target)}


# User text is scanned, so no lookarounds that backtrack (CodeQL py/polynomial-redos): split
# into word-like tokens in one linear pass, then match each short token whole.
TOKEN = re.compile(r"[\w.,]+")
NUMERIC = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(text: str) -> set[float]:
    out: set[float] = set()
    for token in TOKEN.findall(text[: 4 * MAX_INPUT_CHARS]):
        token = token.strip(".,")
        if NUMERIC.fullmatch(token):
            out.add(round(float(token.replace(",", ".")), 6))
    return out


@dataclass
class Check:
    ok: bool
    reasons: list[str] = field(default_factory=list)


def check(
    answer: str,
    payload: Mapping[str, Any],
    identity_check: Callable[[str, str], bool] | None = None,
) -> Check:
    """Every rule the answer must pass; reasons name the rule, never echo the text."""
    source = str(payload["text"])
    target = str(payload["target"])
    reasons: list[str] = []
    if not answer.strip():
        reasons.append("empty")
    if len(answer) > max(3 * len(source), 60):
        reasons.append("too_long")
    if _numbers(answer) - _numbers(source):
        reasons.append("number_not_in_input")
    if URL.search(answer) and not URL.search(source):
        reasons.append("url")
    if identity_check is not None and identity_check(answer, target):
        reasons.append("identifier")
    return Check(ok=not reasons, reasons=reasons)


@dataclass
class Translation:
    text: str
    source: Literal["llm", "unavailable"]
    model: str | None
    prompt_version: str
    rejected: list[str] = field(default_factory=list)


def input_hash(client: NimClient, payload: Mapping[str, Any]) -> str:
    return cache_key(
        AGENT, PROMPT_VERSION, client.config.model(AGENT), payload, str(payload["target"])
    )


def messages(payload: Mapping[str, Any]) -> list[dict[str, str]]:
    target = str(payload["target"])
    prompt = (
        load_prompt(AGENT, PROMPT_VERSION)
        .replace("{target_name}", LANGUAGE_NAMES[target])
        .replace("{input_json}", canonical(payload))
    )
    return [{"role": "user", "content": prompt}]


async def translate(
    client: NimClient,
    payload: Mapping[str, Any],
    identity_check: Callable[[str, str], bool] | None = None,
) -> Translation:
    """LLM translation if it passes every rule, else `unavailable` with the original text.
    Never raises for NIM trouble."""
    original = str(payload["text"])
    if not client.available:
        return Translation(original, "unavailable", None, PROMPT_VERSION, ["nim_unavailable"])
    try:
        result = await client.chat(
            AGENT,
            PROMPT_VERSION,
            messages(payload),
            input_hash=input_hash(client, payload),
            temperature=0.0,
            max_tokens=600,
        )
    except NimError:
        return Translation(original, "unavailable", None, PROMPT_VERSION, ["nim_error"])
    answer = " ".join(result.text.strip().strip('"').split())
    verdict = check(answer, payload, identity_check)
    if not verdict.ok:
        return Translation(original, "unavailable", result.model, PROMPT_VERSION, verdict.reasons)
    return Translation(answer, "llm", result.model, PROMPT_VERSION)
