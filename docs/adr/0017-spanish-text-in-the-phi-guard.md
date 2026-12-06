# 0017. Spanish text in the PHI guard

- Status: proposed (needs a human reviewer, and Jay's OK to add a dependency)
- Date: 2026-12-04
- Deciders: Jay
- Ticket: SG-27 (revisits ADR-0011 item 5)

## Context and problem statement

The free-text PHI guard (`sg_data.phi.guard_text`, ADR-0009) uses Presidio with spaCy's small
English model plus pattern recognizers. Two places now see Spanish text:

1. Shift notes typed in Spanish, and the new translate endpoint (`POST /v1/agents/translate`),
   which guards the note before it is sent to NVIDIA NIM.
2. Spanish briefings. ADR-0011 already ignores spaCy's PERSON for them because the English
   model reads ordinary Spanish words as names.

Measured on 2026-12-04 (synthetic sentences, en_core_web_sm 3.8.0):

| Spanish note | English model finds |
| --- | --- |
| "La lavadora 2 se detuvo dos veces y nos quedamos hasta las 4." | nothing (correct) |
| "Mucho trabajo pendiente acumulado del turno anterior; el esterilizador 3 falló." | nothing (correct) |
| "Llegaron cajas de emergencia de cirugía oral a las 2, Marta se quedó tarde." | PERSON (correct) |
| "Se recibieron instrumentos de Periodoncia sin lavar; retrabajo de 40 minutos." | PERSON (**false positive**: a dental specialty) |
| "Contactar a Dra. García por las bandejas." | PERSON (correct, by luck; "Dra." was not a known title) |

So the English model errs on the safe side for Spanish: it blocks some harmless notes and
still catches most first names. The ticket asks to fix the limitation or document a decision.

## Considered options

1. **Add spaCy's small Spanish model** (`es_core_news_sm` 3.8.0, about 13 MB wheel, about
   40 MB in memory). Detect the note's language with a cheap stop-word check and run the
   Spanish pipeline for Spanish text, with the same pattern recognizers plus Spanish titles.
   This fixes the false positives without dropping name detection.
2. **Drop spaCy's PERSON for Spanish text** and rely on the pattern recognizers, as the
   briefing guardrail does. This removes the false positives, but "Marta se quedó tarde" would
   pass. That weakens a safety control.
3. **Keep the English model for everything** (stricter than needed) and add Spanish titles to
   the pattern recognizers.

## Decision outcome

Now: option 3. Proposed next step: option 1, once a human approves the new dependency.

- No change weakens the guard. A Spanish note is checked by the same analyzer as before. A
  false positive blocks the note with the usual 422 message, which asks the writer to remove
  names, so the cost is a reworded note, never a leak.
- `titled_name_es` adds Spanish titles before a surname (Dra., Sr., Sra., Srta., Lic., Enf.,
  Enfermera/Enfermero, Doña, Profa.), with accented capitals ("Dra. Núñez", "Sra. Ibáñez").
  The tests are in `packages/data/tests/test_imports.py`.
- The translate endpoint runs this guard before any text leaves the API (422, entity types
  only). The translation guardrail then rejects an answer that adds identifiers.
- Briefings keep the ADR-0011 rule (PERSON is ignored for Spanish answers, pattern recognizers
  still apply). Their input never holds free text, so names can only be invented by the model.
- Option 1 is not done here. Adding `es-core-news-sm` means downloading a new model wheel
  into `uv.lock` and the API image, and that needs Jay's approval. The plan, when approved:
  1. Add `es-core-news-sm` to `packages/data/pyproject.toml`, next to `en-core-web-sm`, from
     the official explosion/spacy-models 3.8.0 release.
  2. Change `analyzer()` to `analyzer(lang)`: one Presidio engine per language, each loaded
     lazily, with the custom recognizers registered for both languages.
  3. Add `detect_language(text)`, a stop-word and diacritic count that returns `en` or `es`.
     `guard_text(text, language=None)` detects the language when it is not given.
  4. Briefings: use `guard_text(answer, locale)` and stop ignoring PERSON for Spanish.
  5. Check memory on the Hugging Face Space (`sg doctor --api`), and re-run the false-positive
     table above.

### Consequences

- Good: the guard is no weaker anywhere; Spanish titled names are now caught; the remaining
  limitation is written down with a concrete, small fix.
- Bad: some harmless Spanish notes, such as ones naming "Periodoncia", are still blocked
  until option 1 lands. The Spanish title pattern can also flag an English note that writes
  "Sr" (senior) before a capitalized word.

## Update 2026-12-06: option 1 applied (Jay approved the dependency)

- `es-core-news-sm` 3.8.0 from the official explosion/spacy-models release, in
  `packages/data/pyproject.toml`. **License: GPL-3.0** (its training data, UD Spanish AnCora, is
  GPL), unlike `en_core_web_sm` (MIT). The model runs inside our API and is not shipped to anyone;
  the licenses page lists it.
- `analyzer(lang)` builds one engine per language, lazily; the custom recognizers are registered
  for both. `detect_language(text)` counts common words and Spanish letters and defaults to
  English for short or mixed notes. `guard_text(text, language=None)` detects when not told.
- Measured (same sentences as the table above): every row correct, and the "Periodoncia" false
  positive is gone. "Marta", "Dra. García", "Juan Pérez" plus a phone number are still caught.
- Briefings do **not** switch (step 4 dropped): the Spanish model reads the required ending
  "Estimación del modelo." as a person in 16 of 20 recorded Spanish briefings, so they keep the
  ADR-0011 rule (patterns only for Spanish). The agent evals stay at 40/40 accepted, 6/6 rejected.
- Memory: the Spanish model loads only on the first Spanish note (measured in the PR).

## Links

- ADR-0009 (PHI guard), ADR-0011 item 5 (Spanish briefings), ADR-0014 (locales)
- `packages/data/src/sg_data/phi.py`, `apps/api/src/sg_api/core/text_guard.py`,
  `packages/agents/src/sg_agents/translation.py`
