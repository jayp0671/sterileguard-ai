"""SG-31 Part B: k6 summary evaluation, report and token minting. No network, no k6."""

from __future__ import annotations

from typing import Any

import httpx

from sg_cli import loadtest

# Shape of `k6 run --summary-export` (legacy summary: flat values, rate metrics as "value").
SUMMARY: dict[str, Any] = {
    "metrics": {
        "http_reqs": {"count": 2400, "rate": 15.9},
        "http_req_failed": {"value": 0.002, "passes": 5, "fails": 2395},
        "http_req_duration": {"med": 120.0, "p(95)": 2500.0, "max": 4000.0},
        "http_req_duration{kind:forecast}": {"med": 110.0, "p(95)": 640.0, "max": 900.0},
    }
}


def test_evaluate_uses_the_tagged_metric() -> None:
    r = loadtest.evaluate("forecast", SUMMARY)
    assert r["p95_ms"] == 640.0 and r["requests"] == 2400 and r["passed"] is True


def test_evaluate_fails_on_errors_or_latency() -> None:
    slow = {"metrics": {**SUMMARY["metrics"], "http_req_duration{kind:forecast}": {"p(95)": 1500}}}
    assert loadtest.evaluate("forecast", slow)["passed"] is False
    errs = {"metrics": {**SUMMARY["metrics"], "http_req_failed": {"value": 0.05}}}
    assert loadtest.evaluate("forecast", errs)["passed"] is False
    # Newer summary format nests values.
    nested = {
        "metrics": {
            "http_req_duration": {"values": {"p(95)": 1500.0}},
            "http_req_failed": {"values": {"rate": 0.0}},
        }
    }
    assert loadtest.evaluate("scenarios", nested)["passed"] is True


def test_report_lists_thresholds_and_free_tier_limits() -> None:
    body = loadtest.report_markdown(
        [loadtest.evaluate("forecast", SUMMARY)], api_url="https://api.example.test", mode="public"
    )
    assert "p95 < 1000 ms" in body and "| forecast | 2400 |" in body and "pass" in body
    assert "Render free instance" in body and "NIM" in body


def test_mint_token_password_then_totp() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(f"{req.method} {req.url.path}")
        if req.url.path == "/auth/v1/token":
            return httpx.Response(
                200,
                json={
                    "access_token": "aal1",
                    "user": {
                        "factors": [{"id": "f1", "factor_type": "totp", "status": "verified"}]
                    },
                },
            )
        if req.url.path.endswith("/challenge"):
            assert req.headers["Authorization"] == "Bearer aal1"
            return httpx.Response(200, json={"id": "c1"})
        body = req.read().decode()
        assert '"challenge_id":"c1"' in body.replace(" ", "")
        return httpx.Response(200, json={"access_token": "aal2"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    token = loadtest.mint_token(
        client, "https://db.example.test", "anon", "u@example.test", "pw", "JBSWY3DPEHPK3PXP"
    )
    assert token == "aal2"
    assert seen == [
        "POST /auth/v1/token",
        "POST /auth/v1/factors/f1/challenge",
        "POST /auth/v1/factors/f1/verify",
    ]


def test_report_profile_matches_the_mode() -> None:
    public = loadtest.report_markdown(
        [], api_url="https://api.example.test", mode="public (/health and /ready)"
    )
    authed = loadtest.report_markdown([], api_url="https://api.example.test", mode="authenticated")
    assert "100 requests a minute" in public
    assert "ramp to 20 virtual users" in authed
