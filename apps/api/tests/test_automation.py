"""SG-30: nightly forecasts, alerts (once per department and date) and cleanup, with fakes only.
No real data, addresses are example.test."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from sg_api.core.config import Settings, get_settings
from sg_api.core.errors import ApiError
from sg_api.main import create_app
from sg_api.services import automation as auto
from sg_api.services import forecasts
from sg_api.services.models import ModelService

from .test_forecasts_api import NY, ForecastGateway, service  # noqa: F401  (fixture)
from .test_security_plans import DEPT

INTERNAL = "internal-test-token-0123456789"
# 6 PM in New York on a Wednesday: the next workday is Thursday.
EVENING = dt.datetime(2026, 12, 2, 18, 0, tzinfo=NY)
THURSDAY = dt.date(2026, 12, 3)


class NightGateway(ForecastGateway):
    def __init__(self, settings: dict[str, Any] | None = None) -> None:
        super().__init__()
        self.dept_settings = settings if settings is not None else {"alert_threshold_hours": 0}
        self.alert_log: dict[tuple[str, str], dict[str, Any]] = {}
        self.recipients = [
            {"email": "sup@example.test", "locale": "en"},
            {"email": "jefe@example.test", "locale": "es"},
        ]
        # SG-32: per-user preferences by email address (defaults when absent)
        self.prefs: dict[str, dict[str, Any]] = {}
        self.notifications: list[dict[str, Any]] = []
        self.purge: dict[str, Any] = {}
        self.deleted: list[str] = []
        self.updates: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    async def select(self, token_: str, table: str, params: dict[str, str]) -> list[dict[str, Any]]:
        if table == "departments" and "id" not in params:
            return [
                {
                    "id": DEPT,
                    "settings": self.dept_settings,
                    "facilities": {"timezone": "America/New_York"},
                }
            ]
        if table == "notifications":
            day = params.get("payload->>target_date", "").removeprefix("eq.")
            return [n for n in self.notifications if n["payload"]["target_date"] == day]
        if table == "shift_plans" and params.get("status") == "eq.final":
            row = self.plans.get((DEPT, params["plan_date"].removeprefix("eq.")))
            return [row] if row and row["status"] == "final" else []
        return await super().select(token_, table, params)

    async def insert(self, token_: str, table: str, row: dict[str, Any]) -> dict[str, Any]:
        if table == "alert_log":
            key = (row["department_id"], row["target_date"])
            if key in self.alert_log:
                raise ApiError(409, "conflict")
            self.alert_log[key] = {**row, "status": "pending"}
            return self.alert_log[key]
        return await super().insert(token_, table, row)

    async def insert_many(
        self, token_: str, table: str, rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        if table == "notifications":
            self.notifications += rows
            return rows
        return await super().insert_many(token_, table, rows)

    async def update(
        self, token_: str, table: str, params: dict[str, str], patch: dict[str, Any]
    ) -> list[dict[str, Any]]:
        self.updates.append((table, params, patch))
        if table == "alert_log":
            key = (
                params["department_id"].removeprefix("eq."),
                params["target_date"].removeprefix("eq."),
            )
            self.alert_log[key].update(patch)
        return []

    async def rpc(self, token_: str, fn: str, args: dict[str, Any] | None = None) -> Any:
        if fn == "alert_recipients":
            return self.recipients
        if fn == "alert_recipients_with_prefs":
            return [
                {
                    "user_id": f"u-{r['email']}",
                    **r,
                    "email_alerts": self.prefs.get(r["email"], {}).get("email_alerts", True),
                    "threshold_override": self.prefs.get(r["email"], {}).get("override"),
                }
                for r in self.recipients
            ]
        if fn == "purge_expired":
            return self.purge
        return await super().rpc(token_, fn, args)

    async def storage_delete(self, token_: str, bucket: str, path: str) -> None:
        if "broken" in path:
            raise ApiError(502, "file delete failed")
        self.deleted.append(f"{bucket}/{path}")


def make(gw: NightGateway, svc: ModelService, smtp: bool = True) -> auto.Automation:
    mailer = auto.Mailer("smtp.example.test" if smtp else None, 587, None, None, "sg@example.test")

    async def fake_send(to: str, subject: str, body: str) -> None:
        assert "Model estimate, not a guarantee" in body or "no una garantía" in body
        mailer.sent.append((to, subject))

    mailer.send = fake_send  # type: ignore[method-assign]

    async def briefing(forecast: dict[str, Any], locale: str) -> dict[str, Any]:
        return {"source": "template", "text": "x"}

    return auto.Automation(
        gw=gw,  # type: ignore[arg-type]
        models=svc,
        mailer=mailer,
        site_url="https://sg.example.test",
        briefing=briefing,
        now=lambda: EVENING,
    )


async def test_nightly_forecasts_only_final_plans(service: ModelService) -> None:  # noqa: F811
    gw = NightGateway()
    gw.plan(THURSDAY, status="draft")
    run = await make(gw, service).run_nightly()
    assert run.departments[0].status == "no_final_plan"
    assert run.forecasts == 0 and gw.rows["forecasts"] == []

    gw.plan(THURSDAY, status="final")
    run = await make(gw, service).run_nightly()
    dep = run.departments[0]
    assert (dep.status, dep.target_date, dep.briefing) == ("forecast", THURSDAY, "template")
    saved = gw.rows["forecasts"][0]
    assert saved["trigger"] == "scheduled" and saved["created_by"] is None
    assert saved["target_date"] == THURSDAY.isoformat()


async def test_alert_once_per_department_and_date(service: ModelService) -> None:  # noqa: F811
    gw = NightGateway({"alert_threshold_hours": 0})
    gw.plan(THURSDAY)
    a = make(gw, service)
    first = await a.run_nightly()
    assert first.departments[0].alert == "sent" and first.alerts_sent == 1
    assert sorted(to for to, _ in a.mailer.sent) == ["jefe@example.test", "sup@example.test"]
    subjects = dict(a.mailer.sent)
    assert "alerta" in subjects["jefe@example.test"]
    assert gw.alert_log[(DEPT, THURSDAY.isoformat())]["status"] == "sent"
    assert gw.alert_log[(DEPT, THURSDAY.isoformat())]["recipients"] == 2

    again = await a.run_nightly()
    assert again.departments[0].alert == "already_sent"
    assert len(a.mailer.sent) == 2


async def test_no_alert_below_threshold_or_without_smtp(service: ModelService) -> None:  # noqa: F811
    gw = NightGateway({"alert_threshold_hours": 59})
    gw.plan(THURSDAY)
    run = await make(gw, service).run_nightly()
    probs = gw.rows["forecasts"][0]["burden_probs"]
    expected = "sent" if probs.get("high", 0) >= 0.5 else "not_needed"
    assert run.departments[0].alert == expected

    gw = NightGateway({"alert_threshold_hours": 0})
    gw.plan(THURSDAY)
    run = await make(gw, service, smtp=False).run_nightly()
    assert run.departments[0].alert == "skipped"
    assert gw.alert_log == {}


async def test_alert_respects_preferences_and_notifies_in_app(
    service: ModelService,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # SG-32: the supervisor turned email off; the Spanish-speaking admin raised their own
    # threshold above any forecast. Only the supervisor gets an in-app notice and nobody an email.
    gw = NightGateway({"alert_threshold_hours": 0})
    gw.prefs = {
        "sup@example.test": {"email_alerts": False},
        "jefe@example.test": {"override": 99},
    }
    # Threshold only (this fixture's forecast also has P(High) >= 0.5, which alerts everyone).
    monkeypatch.setattr(
        auto, "needs_alert", lambda f, st: f.ot_p50 >= float(st["alert_threshold_hours"])
    )
    gw.plan(THURSDAY)
    a = make(gw, service)
    run = await a.run_nightly()
    assert [n["user_id"] for n in gw.notifications] == ["u-sup@example.test"]
    assert gw.notifications[0]["type"] == "high_overtime"
    assert set(gw.notifications[0]["payload"]) == {
        "forecast_id",
        "target_date",
        "ot_p50",
        "burden_class",
    }
    assert run.departments[0].alert == "no_recipients" and a.mailer.sent == []

    await a.run_nightly()
    assert len(gw.notifications) == 1, "one in-app notice per person and date"


async def test_in_app_notice_without_smtp(service: ModelService) -> None:  # noqa: F811
    gw = NightGateway({"alert_threshold_hours": 0})
    gw.plan(THURSDAY)
    run = await make(gw, service, smtp=False).run_nightly()
    assert run.departments[0].alert == "skipped"
    assert len(gw.notifications) == 2


def test_needs_alert_rules() -> None:
    def fc(p50: float, high: float) -> Any:
        return type("F", (), {"ot_p50": p50, "burden_probs": {"high": high}})()

    assert auto.needs_alert(fc(6.0, 0.1), {"alert_threshold_hours": 6})
    assert not auto.needs_alert(fc(5.9, 0.1), {"alert_threshold_hours": 6})
    assert auto.needs_alert(fc(1.0, 0.5), {})
    assert not auto.needs_alert(fc(1.0, 0.49), {"alert_threshold_hours": None})


def test_alert_email_has_range_drivers_link_and_label() -> None:
    drivers = [
        forecasts.DriverOut(
            rank=i,
            feature=f"f{i}",
            contribution_hours=1.0,
            text_key="k",
            text_params={},
            default_text=f"Driver {i}",
        )
        for i in (1, 2, 3)
    ]
    out = forecasts.ForecastOut(
        id="f-1",
        department_id=DEPT,
        target_date=THURSDAY,
        model_version="v",
        feature_set="full",
        ot_p10=2,
        ot_p50=5.5,
        ot_p90=9,
        burden_class="high",
        burden_probs={"low": 0.1, "moderate": 0.3, "high": 0.6},
        thresholds=forecasts.Thresholds(low_max=2, moderate_max=6, source="s"),
        trigger="scheduled",
        created_at=EVENING,
        drivers=drivers,
    )
    subject, body = auto.alert_email(out, "en", "https://sg.example.test/")
    assert THURSDAY.isoformat() in subject
    assert "5.5 h" in body and "2.0 to 9.0 h" in body and "60%" in body
    assert "Driver 1" in body and "Driver 2" in body and "Driver 3" not in body
    assert "Open the forecast: https://sg.example.test/app\n" in body
    assert "Model estimate, not a guarantee." in body
    _, es = auto.alert_email(out, "es", "https://sg.example.test")
    assert "Estimación del modelo, no una garantía." in es


async def test_cleanup_deletes_old_import_files(service: ModelService) -> None:  # noqa: F811
    gw = NightGateway()
    gw.purge = {
        "idempotency_keys": 3,
        "agent_cache": 1,
        "translations_cache": 4,
        "draft_plans": 2,
        "draft_actuals": 0,
        "import_files": [
            {"job_id": "j1", "path": f"{DEPT}/j1/a.xlsx"},
            {"job_id": "j2", "path": f"{DEPT}/j2/broken.xlsx"},
        ],
    }
    out = await make(gw, service).cleanup()
    assert out.model_dump() == {
        "idempotency_keys": 3,
        "agent_cache": 1,
        "translations_cache": 4,
        "draft_plans": 2,
        "draft_actuals": 0,
        "import_files": 1,
        "import_file_errors": 1,
    }
    assert gw.deleted == [f"imports/{DEPT}/j1/a.xlsx"]
    assert ("import_jobs", {"id": "eq.j1"}, {"storage_path": None}) in gw.updates


def test_service_gateway_uses_the_service_key() -> None:
    s = Settings(
        _env_file=None, env="test", supabase_anon_key="anon", supabase_service_role_key="svc"
    )
    headers = auto.ServiceGateway(s)._headers("ignored")
    assert headers["apikey"] == "svc" and headers["Authorization"] == "Bearer svc"
    with pytest.raises(ApiError):
        auto.ServiceGateway(Settings(_env_file=None, env="test"))._headers("x")


@pytest.fixture
def api() -> Iterator[TestClient]:
    settings = Settings(
        env="test",
        supabase_url="http://db.invalid:54321",
        internal_token=INTERNAL,
        supabase_service_role_key="svc",
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as client:
        yield client


def test_internal_routes_hidden_and_token_guarded(api: TestClient) -> None:
    for path in ("/v1/internal/forecasts/run", "/v1/internal/cleanup"):
        assert api.post(path).status_code == 404
        assert api.post(path, headers={"X-Internal-Token": "nope"}).status_code == 404
    paths = api.get("/openapi.json").json()["paths"]
    assert not any(p.startswith("/v1/internal") for p in paths)
