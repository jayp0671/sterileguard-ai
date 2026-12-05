"""sg demo helpers (SG-16). No network: only the pure helpers and the safety guard."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest
import typer

from sg_cli.commands import demo


def test_totp_matches_rfc6238_vector() -> None:
    # RFC 6238 appendix B, SHA-1, T = 59 s -> 94287082 (8 digits).
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert demo.totp(secret, at=59, digits=8) == "94287082"
    assert demo.totp(secret, at=1111111109, digits=8) == "07081804"


def test_plus_address() -> None:
    assert demo.plus_address("team@example.edu", "dept_admin") == "team+dept-admin@example.edu"
    with pytest.raises(typer.BadParameter):
        demo.plus_address("not-an-email", "supervisor")


def test_prod_needs_the_explicit_flag() -> None:
    with pytest.raises(SystemExit, match="allow-prod-demo"):
        demo.target("prod", allow_prod=False)
    with pytest.raises(typer.BadParameter):
        demo.target("dev", allow_prod=False)


def test_prod_demo_users_get_their_own_secrets_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # SG-34 bug bash: seeding prod must not overwrite the staging logins and TOTP secrets.
    monkeypatch.setattr(demo, "db_url", lambda env: "postgresql://x")
    for name in ("SUPABASE_URL_PROD", "SUPABASE_SERVICE_ROLE_KEY_PROD"):
        monkeypatch.setenv(name, "x")
    for name in ("SUPABASE_URL_STAGING", "SUPABASE_SERVICE_ROLE_KEY_STAGING"):
        monkeypatch.setenv(name, "x")
    demo.target("staging", allow_prod=False)
    demo.save_secrets(tmp_path, {"supervisor": {"user_id": "staging-user"}})
    demo.target("prod", allow_prod=True)
    assert demo.SECRETS_FILE == demo.PROD_SECRETS_FILE
    demo.save_secrets(tmp_path, {"supervisor": {"user_id": "prod-user"}})
    assert demo.load_secrets(tmp_path)["supervisor"]["user_id"] == "prod-user"
    demo.target("staging", allow_prod=False)
    assert demo.load_secrets(tmp_path)["supervisor"]["user_id"] == "staging-user"


def test_no_history_seeds_users_only(monkeypatch: pytest.MonkeyPatch) -> None:
    # The local-stack CI job has no trained model: --no-history must not need one.
    monkeypatch.setattr(demo, "target", lambda env, allow: {"db": "", "url": "", "key": ""})
    monkeypatch.setattr(demo, "seed_users", lambda t, root: {"supervisor": {"user_id": "u"}})

    def no_history(*args: object) -> None:
        raise AssertionError("history must not be seeded")

    monkeypatch.setattr(demo, "reseed_data", no_history)
    demo.seed_demo(
        env="local", allow_prod_demo=False, users=True, days=14, today=None, history=False
    )
