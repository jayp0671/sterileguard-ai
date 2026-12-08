# 0023. Briefing primary model: nemotron-3.5-lightning, prompt v2

- Status: proposed (Jay chose the switch on 2026-12-07; accept the text in docs/adr/REVIEW.md)
- Date: 2026-12-07
- Deciders: Jay; coding agent measured and drafted
- Ticket: SG-23

## Context and problem statement

The evening briefing (SG-23, ADR-0011) used `minimaxai/minimax-m3.1-flash` on NVIDIA NIM's free
hosted tier. On Dec 6 it took about 29 s per call (i18n.yml failed). On Dec 7 it hung for
most of the day: requests never came back, while other models on the same key answered
normally. NVIDIA does not publish why a hosted model slows down; shared free-tier capacity is
the likely cause, and we cannot fix it from our side.

#144 added a live-only fallback, `nvidia/nemotron-3.5-lightning-30b-a3b`, after 10 s. So, in
practice, nemotron wrote most English briefings, about 12 s after the request. In Spanish it
ended with the English "Model estimate.", the guardrail rejected it, and the page showed the
template. The demo is on Dec 10, before the Dec 9 to 11 code freeze ends.

## Considered options

1. Keep minimax as the primary and nemotron as the fallback (every fresh briefing waits 10 s
   while minimax hangs; Spanish shows the template).
2. Make nemotron the primary with the v1 prompt (Spanish shows the template; the golden replay
   test fails for Spanish unless its expectation is loosened, which rule 7 forbids without
   review).
3. Make nemotron the primary with a prompt v2 that names one language and one ending, and keep
   minimax as the fallback.
4. Another free NIM model (on Dec 5 the others were retired or returned empty answers; untested
   with thinking off).

## Decision outcome

Chosen option: 3.

Prompt v2 (`ops/prompts/briefing/v2.md`) differs from v1 in three ways, each found in live
runs on Dec 7:

- It names one language and one exact ending, filled in per locale by `briefing.messages`.
  Given both endings, nemotron ended 17 of 20 Spanish golden cases with the English one.
- It no longer contains the shift hours (7:00 AM to 3:00 PM). Nemotron copied them into a
  briefing, and the guardrail rejected them as numbers not in the forecast.
- It no longer gives an example number (11.8). Nemotron once wrote 11.8 as the forecast for a
  1.1 h day. The guardrail caught it.

Live first-try results with nemotron and prompt v2, all 40 golden cases (20 forecasts in
English and Spanish), 3 rounds, guardrail as in production: English 60 of 60, Spanish 58 of 60
(one answer added "50%" and was rejected, one call timed out). Median latency about 2 s.
With v1 the same cases scored English 19 of 20 and Spanish 3 of 20.

Minimax becomes the live-only fallback after 10 s, using the same prompt v2. The 46 briefing
cassettes were re-recorded live with nemotron (cassettes are keyed by agent, prompt version
and model). The recorder retries a rejected answer, so the cassettes show that every case can
pass; the first-try rates above are the honest reliability figure.

One test assertion changed, for rule 7 review: `apps/api/tests/test_agents_api.py` compared
the reported prompt version with the literal "v1"; it now compares with
`briefing.PROMPT_VERSION` (v2). It checks the same thing and is no looser. A new test checks
that each locale's prompt names one language and one ending. The golden replay test is
unchanged: all 40 golden cases still must pass the guardrail and end with the locale's ending.

The mapping and translation agents stay on minimax: this decision covers the briefing only.

### Consequences

- Good: a fresh briefing takes about 2 s instead of about 12 s, and Spanish briefings are
  AI-written again instead of falling back to the template.
- Good: the guardrail is unchanged. Any answer with a number not in the forecast, or the wrong
  ending, still falls back to the template, labeled "Summary".
- Bad: the cache key includes the model and prompt version, so cached briefings on staging miss
  once after the deploy. Compute the forecast once before the demo, as the checklist says.
- Bad: nemotron is also a free hosted model and can slow down or be retired like minimax. The
  fallback and the template still cover that, and `sg agents ping` checks it before a demo.
- Bad: mapping and translation still have no fallback model.

## Links

- Plan section: §13 (agents)
- ADR-0011 (NIM agents and guardrail), #144 (fallback model)
