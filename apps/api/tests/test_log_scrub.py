from __future__ import annotations

from sg_api.core.logging import REDACTED, scrub_sensitive


def test_sensitive_keys_are_redacted_at_any_depth() -> None:
    out = scrub_sensitive(
        None,
        "info",
        {
            "event": "import_failed",
            "notes": "free text",
            "user_email": "someone@example.org",
            "access_token": "abc",
            "job_id": "j1",
            "payload": {"shift_notes": "x", "count": 3, "rows": [{"password": "p", "n": 1}]},
        },
    )
    assert out["event"] == "import_failed"
    assert out["notes"] == REDACTED
    assert out["user_email"] == REDACTED
    assert out["access_token"] == REDACTED
    assert out["job_id"] == "j1"
    assert out["payload"]["shift_notes"] == REDACTED
    assert out["payload"]["count"] == 3
    assert out["payload"]["rows"][0] == {"password": REDACTED, "n": 1}


def test_token_counts_are_kept() -> None:
    out = scrub_sensitive(None, "info", {"event": "nim_call", "prompt_tokens": 120})
    assert out["prompt_tokens"] == 120
