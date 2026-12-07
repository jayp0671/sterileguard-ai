"""sg release (SG-34): smoke checks, secret scan, migration plan, preflight, notes. No network."""

from __future__ import annotations

import base64
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx
import pytest
import typer

from sg_cli import core
from sg_cli.commands import db, ml, release

WEB = "https://web.example"
API = "https://api.example"
ROOT = Path(__file__).resolve().parents[3]

WEB_HDRS = {
    "content-type": "text/html; charset=utf-8",
    "strict-transport-security": "max-age=63072000; includeSubDomains",
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "strict-origin-when-cross-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
    "content-security-policy": "frame-ancestors 'none'; base-uri 'self'",
    "content-security-policy-report-only": "default-src 'self'; script-src 'self'",
}
API_HDRS = {
    "content-type": "application/json",
    "strict-transport-security": "max-age=63072000",
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
}


def _jwt(role: str) -> str:
    def seg(obj: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")

    head = seg({"alg": "HS256", "typ": "JWT"})
    body = seg({"role": role, "iss": "supabase"})
    return f"{head}.{body}.c2lnbmF0dXJlc2ln"


def _site(overrides: dict[str, httpx.Response] | None = None) -> httpx.MockTransport:
    anon = _jwt("anon")
    pages: dict[str, httpx.Response] = {
        f"{WEB}/sign-in": httpx.Response(
            200,
            headers=WEB_HDRS,
            text=f'<html><script src="/_next/static/chunks/a.js"></script>{anon}</html>',
        ),
        f"{WEB}/_next/static/chunks/a.js": httpx.Response(
            200, headers={"content-type": "application/javascript"}, text=f"var k='{anon}'"
        ),
        f"{WEB}/app": httpx.Response(307, headers={"location": "/sign-in?next=%2Fapp"}),
        f"{WEB}/sw.js": httpx.Response(
            200, headers={"content-type": "application/javascript"}, text="self.x=1"
        ),
        f"{WEB}/manifest.webmanifest": httpx.Response(
            200,
            headers={"content-type": "application/manifest+json"},
            json={"name": "SterileGuard AI", "start_url": "/app"},
        ),
        f"{WEB}/offline": httpx.Response(200, headers={"content-type": "text/html"}, text="off"),
        f"{WEB}/trust": httpx.Response(200, headers={"content-type": "text/html"}, text="trust"),
        f"{WEB}/robots.txt": httpx.Response(
            200, headers={"content-type": "text/plain"}, text="User-agent: *\nDisallow: /"
        ),
        f"{WEB}/.well-known/security.txt": httpx.Response(
            200,
            headers={"content-type": "text/plain"},
            text="Contact: mailto:security@example.edu\nExpires: 2099-06-30T23:59:59Z\n",
        ),
        f"{API}/health": httpx.Response(200, headers=API_HDRS, json={"status": "ok"}),
        f"{API}/ready": httpx.Response(
            200,
            headers=API_HDRS,
            json={"status": "ready", "models": {"full": "20261026-0105-de605a9"}},
        ),
        f"{API}/v1/me": httpx.Response(401, headers=API_HDRS, json={"detail": "unauthorized"}),
    }
    pages.update(overrides or {})

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url).split("?")[0]
        resp = pages.get(url, httpx.Response(404))
        if url == f"{API}/health":
            origin = request.headers.get("origin")
            headers = dict(resp.headers)
            if origin == WEB:
                headers["access-control-allow-origin"] = WEB
            return httpx.Response(resp.status_code, headers=headers, content=resp.content)
        return httpx.Response(resp.status_code, headers=resp.headers, content=resp.content)

    return httpx.MockTransport(handler)


def _run(overrides: dict[str, httpx.Response] | None = None) -> release.Checks:
    with httpx.Client(transport=_site(overrides)) as client:
        return release.smoke_checks(client, WEB, API, wake_s=0, sleep=lambda _: None)


def _status(checks: release.Checks, name: str) -> str:
    return next(c.status for c in checks.items if c.name == name)


def test_smoke_all_pass_on_a_healthy_site() -> None:
    checks = _run()
    assert checks.ok, checks.table()
    assert checks.counts()["fail"] == 0


@pytest.mark.parametrize(
    ("override", "check"),
    [
        (
            {f"{WEB}/app": httpx.Response(200, text="app")},
            "web /app redirects signed-out visitors to /sign-in",
        ),
        (
            {f"{WEB}/robots.txt": httpx.Response(307, headers={"location": "/sign-in"})},
            "web /robots.txt",
        ),
        ({f"{API}/v1/me": httpx.Response(200, json={})}, "API refuses /v1/me without a token"),
        (
            {
                f"{API}/ready": httpx.Response(
                    200, headers=API_HDRS, json={"status": "ready", "models": {}}
                )
            },
            "API /ready with an active model",
        ),
        (
            {
                f"{WEB}/sign-in": httpx.Response(
                    200, headers={**WEB_HDRS, "x-frame-options": "SAMEORIGIN"}, text="x"
                )
            },
            "web security headers",
        ),
        (
            {
                f"{WEB}/.well-known/security.txt": httpx.Response(
                    200, text="Contact: x\nExpires: 2020-01-01T00:00:00Z\n"
                )
            },
            "web /.well-known/security.txt",
        ),
    ],
)
def test_smoke_flags_each_broken_check(override: dict[str, httpx.Response], check: str) -> None:
    checks = _run(override)
    assert _status(checks, check) == "fail"
    assert not checks.ok


def test_smoke_reports_a_leaked_service_role_key_by_kind_only() -> None:
    leaked = _jwt("service_role")
    checks = _run(
        {
            f"{WEB}/_next/static/chunks/a.js": httpx.Response(
                200, headers={"content-type": "application/javascript"}, text=f"k='{leaked}'"
            )
        }
    )
    item = next(c for c in checks.items if c.name == "no secrets in responses")
    assert item.status == "fail"
    assert "service_role" in item.detail
    assert leaked not in checks.table()


def test_wake_api_retries_until_healthy() -> None:
    answers = iter(
        [httpx.Response(502), httpx.Response(502), httpx.Response(200, json={"status": "ok"})]
    )
    transport = httpx.MockTransport(lambda _: next(answers))
    slept: list[float] = []
    with httpx.Client(transport=transport) as client:
        resp = release.wake_api(client, API, wait_s=60, sleep=slept.append)
    assert resp is not None and resp.status_code == 200
    assert slept == [10.0, 10.0]


@pytest.mark.parametrize(
    ("text", "kinds"),
    [
        (_jwt("anon"), []),
        (_jwt("service_role"), ["JWT with role service_role"]),
        (
            "postgresql://postgres.abc:hunter2@aws.pooler.supabase.com:5432/postgres",
            ["database URL with password"],
        ),
        ("postgresql://postgres.abc:<url-encoded-password>@host:5432/postgres", []),
        ("nvapi-" + "a" * 40, ["NVIDIA NIM key"]),
        ("-----BEGIN PRIVATE KEY-----", ["private key"]),
        ("sb_secret_" + "x" * 30, ["supabase secret key"]),
        ("sb_publishable_" + "x" * 30, []),
    ],
)
def test_find_secrets(text: str, kinds: list[str]) -> None:
    assert release.find_secrets(text) == kinds


def test_read_migrations_lists_every_file_in_order() -> None:
    migrations = release.read_migrations(ROOT)
    files = sorted(p.stem for p in (ROOT / "supabase" / "migrations").glob("*.sql"))
    assert [f"{m.version}_{m.name}" for m in migrations] == files
    first = migrations[0]
    assert first.version == "0001" and first.ticket == "SG-03"
    assert "organizations" in first.tables


def test_migration_plan_doc_is_current() -> None:
    doc = (ROOT / release.PLAN_DOC).read_text(encoding="utf-8")
    assert release.render_plan(doc, release.read_migrations(ROOT)) == doc, (
        "docs/release/migration-plan.md is stale: run `uv run sg release plan`"
    )


def test_render_plan_replaces_only_the_generated_block() -> None:
    migrations = release.read_migrations(ROOT)[:2]
    doc = (
        f"# Plan\n\nintro\n\n{release.PLAN_BEGIN}\nold\n{release.PLAN_END}\n\n## Rollback\nnotes\n"
    )
    out = release.render_plan(doc, migrations)
    assert out.startswith("# Plan\n\nintro\n\n")
    assert out.endswith("\n\n## Rollback\nnotes\n")
    assert "`0002_invites.sql`" in out and "old" not in out


def test_migration_status() -> None:
    assert release.migration_status(["0001", "0002", "0003"], ["0001", "0002"]) == (["0003"], [])
    assert release.migration_status(["0001"], ["0001", "0099"]) == ([], ["0099"])


def _preflight(
    *,
    git: dict[tuple[str, ...], str] | None = None,
    runs: Any = None,
    applied: Sequence[str] | None = None,
    real: dict[str, int] | None = None,
    env: dict[str, str] | None = None,
    version: str = "v1.0.0",
) -> release.Checks:
    head = "a" * 40
    answers = {
        ("rev-parse", "HEAD"): head,
        ("rev-parse", "origin/main"): head,
        ("status", "--porcelain", "--untracked-files=no"): "",
        ("tag", "--list", version): "",
    }
    answers.update(git or {})
    repo_versions = [m.version for m in release.read_migrations(ROOT)]
    values = {"SUPABASE_DB_URL_STAGING": "postgresql://x", **(env or {})}

    return release.preflight_checks(
        "staging",
        version,
        git=lambda *a: answers.get(a, ""),
        gh_json=lambda _: (
            runs
            if runs is not None
            else [{"headSha": head, "conclusion": "success", "status": "completed"}]
        ),
        db_facts=lambda _: (
            list(applied if applied is not None else repo_versions),
            real or {"shift_actuals": 0},
        ),
        env_value=values.get,
        root=ROOT,
    )


def test_preflight_passes_when_everything_lines_up() -> None:
    checks = _preflight()
    assert checks.ok, checks.table()


def test_preflight_fails_on_real_rows_and_names_the_table() -> None:
    checks = _preflight(real={"shift_actuals": 3, "datasets": 0})
    item = next(c for c in checks.items if c.name == "no source = 'real' rows")
    assert item.status == "fail" and item.detail == "shift_actuals 3"


def test_preflight_fails_on_red_ci_bad_tag_and_unknown_migration() -> None:
    head = "a" * 40
    checks = _preflight(
        runs=[{"headSha": head, "conclusion": "failure", "status": "completed"}],
        applied=["0001", "0999"],
        version="1.0",
    )
    failed = {c.name for c in checks.items if c.status == "fail"}
    assert {"CI green on main", "version tag format", "migrations applied vs repo"} <= failed


def test_preflight_skips_the_database_without_a_url() -> None:
    checks = _preflight(env={"SUPABASE_DB_URL_STAGING": ""})
    assert _status(checks, "migrations applied vs repo") == "skip"


def test_preflight_dry_run_touches_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(core.OPTIONS, "dry_run", True)
    monkeypatch.setattr(release, "preflight_checks", lambda *a, **k: pytest.fail("ran checks"))
    monkeypatch.setattr(core, "write_report", lambda *a, **k: Path("report.md"))
    release.preflight(env="staging", version="v1.0.0")


def test_release_notes_group_by_ticket() -> None:
    notes = release.release_notes(
        "v1.0.0",
        [
            "[SG-32] Part C: Microsoft and Google sign-in (invite-only, TOTP) (#68)",
            "fix(ops): public load mode stays under the per-IP rate limit [SG-31] (#67)",
            "[SG-3] Supabase tenancy (#1)",
            "Merge branch 'main'",
            "Bump vitest from 3 to 4",
        ],
    )
    assert notes.index("### SG-3") < notes.index("### SG-31") < notes.index("### SG-32")
    assert "- public load mode stays under the per-IP rate limit (#67)" in notes
    assert "### Dependencies" in notes and "Merge branch" not in notes
    assert "not HIPAA compliant" in notes and "HIPAA compliant." not in notes.replace(
        "not HIPAA compliant.", ""
    )


def test_rollback_steps_never_revert_a_migration() -> None:
    prod = " ".join(release.rollback_steps("prod", "v1.0.0", None))
    assert "never edit or revert a merged migration" in prod
    assert "refs/heads/release" in prod
    staging = " ".join(release.rollback_steps("staging", "v1.0.0", None))
    assert "refs/heads/release" not in staging


def test_db_seed_refuses_prod_without_the_flag() -> None:
    with pytest.raises(typer.BadParameter, match="allow-prod-demo"):
        db.seed(env="prod", allow_prod_demo=False)


def test_ml_register_refuses_prod_without_confirm() -> None:
    with pytest.raises(typer.BadParameter, match="--confirm"):
        ml.register(run="r1", env="prod", confirm=False)
    with pytest.raises(typer.BadParameter, match="never prod"):
        ml._registry_env("prod")


def _no_comments(text: str) -> list[str]:
    return [line for line in text.splitlines() if not line.startswith("#")]


def test_requirements_txt_is_current() -> None:
    """The course asks for requirements.txt (PLAN §20.8); it must match uv.lock."""
    import shutil
    import subprocess

    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv not on PATH")
    out = subprocess.run(
        [
            uv,
            "export",
            "--format",
            "requirements-txt",
            "--no-hashes",
            "--all-packages",
            "--no-dev",
            "--no-emit-workspace",
            "--frozen",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    current = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert _no_comments(out) == _no_comments(current), (
        "requirements.txt is stale: run `uv export --format requirements-txt --no-hashes "
        "--all-packages --no-dev --no-emit-workspace -o requirements.txt`"
    )
