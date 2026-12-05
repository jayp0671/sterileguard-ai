from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from sg_api import deps
from sg_api.core import auth
from sg_api.core.config import Settings, get_settings
from sg_api.main import create_app

from .test_me import USER, FakeJWKS, make_token

N1 = "10000000-0000-4000-8000-000000000001"
N2 = "10000000-0000-4000-8000-000000000002"


class NotifGateway:
    def __init__(self) -> None:
        self.rows = [
            {
                "id": N1,
                "type": "high_overtime",
                "department_id": "d1",
                "payload": {"target_date": "2026-12-03", "ot_p50": 9.1},
                "read_at": None,
                "created_at": "2026-12-02T23:00:00Z",
            },
            {
                "id": N2,
                "type": "model_candidate",
                "department_id": None,
                "payload": {"version": "v-2"},
                "read_at": "2026-12-01T10:00:00Z",
                "created_at": "2026-12-01T09:00:00Z",
            },
        ]
        self.updates: list[tuple[dict[str, str], dict[str, Any]]] = []
        self.prefs: dict[str, Any] | None = None

    async def select(self, token: str, table: str, params: dict[str, str]) -> list[dict[str, Any]]:
        if table == "notification_prefs":
            return [self.prefs] if self.prefs else []
        rows = self.rows
        if params.get("read_at") == "is.null":
            rows = [r for r in rows if r["read_at"] is None]
        return rows[: int(params.get("limit", "100"))]

    async def rpc(self, token: str, fn: str, args: dict[str, Any] | None = None) -> Any:
        return 60  # session_age_seconds

    async def update(
        self, token: str, table: str, params: dict[str, str], patch: dict[str, Any]
    ) -> list[dict[str, Any]]:
        self.updates.append((params, patch))
        return [r for r in self.rows if r["read_at"] is None]

    async def upsert(self, token: str, table: str, row: dict[str, Any], on_conflict: str) -> Any:
        assert on_conflict == "user_id" and row["user_id"] == USER
        self.prefs = row
        return row


@pytest.fixture
def gw() -> NotifGateway:
    return NotifGateway()


@pytest.fixture
def api(gw: NotifGateway) -> Iterator[TestClient]:
    settings = Settings(env="test", supabase_url="http://db.invalid:54321")
    app = create_app(settings)
    verifier = auth.TokenVerifier(settings, FakeJWKS())  # type: ignore[arg-type]
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[auth.get_verifier] = lambda: verifier
    app.dependency_overrides[deps.get_gateway] = lambda: gw
    deps._session_cache.clear()
    with TestClient(app) as client:
        yield client


def headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(USER)}"}


def test_list_has_unread_count_and_items(api: TestClient) -> None:
    r = api.get("/v1/notifications", headers=headers())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["unread"] == 1
    assert [i["type"] for i in body["items"]] == ["high_overtime", "model_candidate"]


def test_mark_read_by_ids_or_all(api: TestClient, gw: NotifGateway) -> None:
    r = api.post("/v1/notifications/read", json={"ids": [N1]}, headers=headers())
    assert r.status_code == 200 and r.json() == {"updated": 1}
    params, patch = gw.updates[-1]
    assert params == {"read_at": "is.null", "id": f"in.({N1})"} and "read_at" in patch
    r = api.post("/v1/notifications/read", json={"all": True}, headers=headers())
    assert gw.updates[-1][0] == {"read_at": "is.null"}


def test_mark_read_rejects_non_uuid_and_ignores_empty(api: TestClient, gw: NotifGateway) -> None:
    bad = {"ids": ["1,2)&user_id=neq.x"]}
    assert api.post("/v1/notifications/read", json=bad, headers=headers()).status_code == 422
    r = api.post("/v1/notifications/read", json={}, headers=headers())
    assert r.json() == {"updated": 0} and gw.updates == []


def test_prefs_default_then_saved(api: TestClient, gw: NotifGateway) -> None:
    r = api.get("/v1/me/notification-prefs", headers=headers())
    assert r.json() == {"email_alerts": True, "alert_threshold_override": None}
    r = api.put(
        "/v1/me/notification-prefs",
        json={"email_alerts": False, "alert_threshold_override": 8.5},
        headers=headers(),
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"email_alerts": False, "alert_threshold_override": 8.5}
    assert (
        api.put(
            "/v1/me/notification-prefs", json={"alert_threshold_override": -1}, headers=headers()
        ).status_code
        == 422
    )


def test_requires_sign_in(api: TestClient) -> None:
    assert api.get("/v1/notifications").status_code == 401
