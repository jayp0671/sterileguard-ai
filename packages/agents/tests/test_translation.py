"""SG-27: translation agent guardrail and fallbacks. Scripted transports, no network."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from sg_agents import translation
from sg_agents.nim import Completion, NimClient, TransportError, load_config


class Scripted:
    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.messages: list[list[dict[str, str]]] = []

    async def complete(self, model: str, messages: list[dict[str, str]], **kw: Any) -> Completion:
        self.messages.append(messages)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return Completion(a)


def live(transport: Scripted) -> NimClient:
    return NimClient(load_config(), mode="live", api_key="k", transport=transport)  # type: ignore[arg-type]


def run(client: NimClient, text: str, target: str = "es") -> translation.Translation:
    payload = translation.build_input(text, target)  # type: ignore[arg-type]
    return asyncio.run(translation.translate(client, payload))


def test_off_mode_returns_the_original_without_calling() -> None:
    out = run(NimClient(load_config(), mode="off"), "Washer 2 down for 45 min")
    assert out.source == "unavailable" and out.rejected == ["nim_unavailable"]
    assert out.text == "Washer 2 down for 45 min"


def test_a_good_answer_is_used_and_the_prompt_has_the_glossary() -> None:
    t = Scripted("Lavadora 2 fuera de servicio durante 45 min")
    out = run(live(t), "Washer 2 down for 45 min")
    assert out.source == "llm" and out.text == "Lavadora 2 fuera de servicio durante 45 min"
    prompt = t.messages[0][0]["content"]
    assert "into Spanish" in prompt and '"overtime":"horas extra"' in prompt


def test_glossary_is_reversed_for_english() -> None:
    assert translation.glossary_for("en")["horas extra"] == "overtime"


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ("", "empty"),
        ("Lavadora 3 fuera de servicio durante 45 min", "number_not_in_input"),
        ("Lavadora 2 fuera de servicio, ver https://example.com", "url"),
        ("x " * 200, "too_long"),
    ],
)
def test_rejected_answers_fall_back_to_the_original(answer: str, reason: str) -> None:
    out = run(live(Scripted(answer)), "Washer 2 down for 45 min")
    assert out.source == "unavailable" and reason in out.rejected
    assert out.text == "Washer 2 down for 45 min"


def test_identifier_check_rejects_names_in_the_answer() -> None:
    payload = translation.build_input("Washer 2 down", "es")
    verdict = translation.check("Lavadora 2 fuera de servicio", payload, lambda t, loc: True)
    assert verdict.reasons == ["identifier"]


def test_nim_errors_fall_back() -> None:
    out = run(live(Scripted(*[TransportError(500)] * 4)), "Washer 2 down")
    assert out.source == "unavailable" and out.rejected == ["nim_error"]


def test_spanish_decimal_comma_is_the_same_number() -> None:
    out = run(live(Scripted("Stayed 2.5 h past 3 PM")), "Se quedó 2,5 h después de las 3 PM", "en")
    assert out.source == "llm"


def test_number_scan_is_linear_and_matches_the_old_rule() -> None:
    assert translation._numbers("Washer 2 down 45 min, stayed 2,5 h; 45min x9") == {2.0, 45.0, 2.5}
    assert translation._numbers("9" * 3000 + "a") == set()
