"""k6 load tests (SG-31 Part B, plan §15.3): tokens, k6 runs and the summary report.

Tokens: aal2 access tokens of the demo users (E2E_<ROLE>_EMAIL, _PASSWORD, _TOTP_SECRET from
`sg demo seed-demo`), minted through Supabase Auth (password, then a TOTP challenge). They go to
k6 through the environment only and are never written to a report. Without them the forecast
script measures the public /health and /ready routes (cold start and latency of the free API).
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

SCRIPTS = {"forecast": "forecast.js", "scenarios": "scenarios.js"}
THRESHOLDS = {"forecast": 1000.0, "scenarios": 2000.0}  # p95, ms
MAX_ERROR_RATE = 0.01
ROLES_FOR_LOAD = ("supervisor", "dept_admin")  # both may compute forecasts and scenarios
FREE_TIER_NOTES = (
    "API: one Render free instance (0.1 CPU, 512 MB, sleeps after 15 idle minutes; the first "
    "request after sleep takes about a minute and is excluded by the warm-up).",
    "Supabase free: shared CPU, 60 direct connections (PostgREST pools them); the API reaches "
    "Postgres through PostgREST, not direct connections.",
    "Per-user API limits (120/min, 30/min for forecast POST and scenarios) cap traffic per "
    "token; the scripts pace each user under them, so a 429 counts as an error.",
    "Agent endpoints (NIM) are never called, so no free NIM quota is spent.",
)


def mint_token(
    client: Any, url: str, anon_key: str, email: str, password: str, totp_secret: str
) -> str:
    """Password sign-in, then TOTP challenge and verify: an aal2 access token."""
    from sg_cli.commands.demo import totp

    base = url.rstrip("/")
    h = {"apikey": anon_key}
    r = client.post(
        f"{base}/auth/v1/token",
        params={"grant_type": "password"},
        json={"email": email, "password": password},
        headers=h,
    )
    if r.status_code >= 400:
        raise RuntimeError(f"sign-in failed ({r.status_code})")
    session = r.json()
    user_h = {**h, "Authorization": f"Bearer {session['access_token']}"}
    factors = [
        f
        for f in (session.get("user") or {}).get("factors") or []
        if f.get("factor_type") == "totp" and f.get("status") == "verified"
    ]
    if not factors:
        raise RuntimeError("the user has no verified TOTP factor")
    fid = factors[0]["id"]
    ch = client.post(f"{base}/auth/v1/factors/{fid}/challenge", headers=user_h)
    if ch.status_code >= 400:
        raise RuntimeError(f"TOTP challenge failed ({ch.status_code})")
    v = client.post(
        f"{base}/auth/v1/factors/{fid}/verify",
        json={"challenge_id": ch.json()["id"], "code": totp(totp_secret)},
        headers=user_h,
    )
    if v.status_code >= 400:
        raise RuntimeError(f"TOTP verify failed ({v.status_code})")
    return str(v.json()["access_token"])


def k6_command(script: Path, summary: Path) -> list[str] | None:
    """Local k6 binary, else Docker with the official image, else None."""
    if shutil.which("k6"):
        return ["k6", "run", "--quiet", f"--summary-export={summary}", str(script)]
    if shutil.which("docker"):
        folder = script.parent.resolve()
        return [
            "docker", "run", "--rm", "-i",
            "-e", "API_URL", "-e", "K6_TOKENS", "-e", "DEPARTMENT_ID", "-e", "TARGET_DATE",
            "-v", f"{folder}:/load", "-v", f"{summary.parent.resolve()}:/out",
            "grafana/k6", "run", "--quiet", f"--summary-export=/out/{summary.name}",
            f"/load/{script.name}",
        ]  # fmt: skip
    return None


def _metric(summary: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    metrics = summary.get("metrics") or {}
    m = metrics.get(name) or {}
    return dict(m.get("values") or m)


def evaluate(name: str, summary: Mapping[str, Any]) -> dict[str, Any]:
    """Pass/fail of one script's thresholds from k6's --summary-export JSON."""
    tagged = _metric(summary, f"http_req_duration{{kind:{name}}}")
    dur = tagged or _metric(summary, "http_req_duration")
    failed = _metric(summary, "http_req_failed")
    reqs = _metric(summary, "http_reqs")
    p95 = dur.get("p(95)")
    rate = failed.get("rate", failed.get("value"))
    out = {
        "script": name,
        "requests": reqs.get("count"),
        "rps": round(float(reqs.get("rate", 0) or 0), 2),
        "p50_ms": dur.get("med"),
        "p95_ms": p95,
        "max_ms": dur.get("max"),
        "error_rate": rate,
        "p95_limit_ms": THRESHOLDS[name],
    }
    out["passed"] = (
        p95 is not None
        and float(p95) < THRESHOLDS[name]
        and rate is not None
        and float(rate) < MAX_ERROR_RATE
    )
    return out


def _fmt(v: Any, digits: int = 0) -> str:
    if v is None:
        return "n/a"
    try:
        return f"{float(v):.{digits}f}"
    except (TypeError, ValueError):
        return str(v)


PROFILES = {
    "authenticated": "ramp to 20 virtual users over 30 s, hold 2 min (k6 ramping-vus)",
    "public": (
        "steady 100 requests a minute for 2.5 min (k6 constant-arrival-rate); the API allows "
        "one IP 120 a minute and every virtual user shares the runner's IP"
    ),
}


def report_markdown(
    results: list[dict[str, Any]], *, api_url: str, mode: str, now: dt.datetime | None = None
) -> str:
    when = (now or dt.datetime.now(dt.UTC)).isoformat(timespec="seconds")
    lines = [
        "# Load test report (SG-31 Part B)",
        "",
        f"- When: {when}",
        f"- Target: {api_url}",
        f"- Mode: {mode}",
        f"- Profile: {PROFILES.get(mode.split(' ')[0], PROFILES['authenticated'])}",
        f"- Thresholds: forecast p95 < {THRESHOLDS['forecast']:.0f} ms, scenarios p95 < "
        f"{THRESHOLDS['scenarios']:.0f} ms, error rate < {MAX_ERROR_RATE:.0%}",
        "",
        "| Script | Requests | Req/s | p50 ms | p95 ms | Max ms | Errors | Result |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for r in results:
        err = "n/a" if r.get("error_rate") is None else f"{float(r['error_rate']):.2%}"
        lines.append(
            f"| {r['script']} | {_fmt(r.get('requests'))} | {_fmt(r.get('rps'), 2)} | "
            f"{_fmt(r.get('p50_ms'))} | {_fmt(r.get('p95_ms'))} | {_fmt(r.get('max_ms'))} | "
            f"{err} | {'pass' if r.get('passed') else 'FAIL'} |"
        )
    lines += ["", "## Free-tier limits", "", *[f"- {n}" for n in FREE_TIER_NOTES], ""]
    return "\n".join(lines)


def load_summary(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))
