"""Nightly automation (SG-30, plan §7.3, §17.2): scheduled forecasts, overtime alerts, cleanup.

Called only from the internal routes (X-Internal-Token) by the nightly workflow. There is no
user here, so these jobs use the service role, which bypasses row-level security: read this
module together with sg_api.db.service_client. They touch only what the job needs:

- forecasts: departments with a final real plan for their next workday;
- alerts: one email per department and date (alert_log), to supervisors and department admins
  who kept email alerts on, at their own threshold if set; plus an in-app notification each
  (SG-32);
- cleanup: public.purge_expired() and import files older than 24 hours.

Logs carry counts and department ids only: never addresses, plan values or forecast numbers.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import smtplib
import ssl
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Any, Literal
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel

from sg_api.core.config import Settings
from sg_api.core.errors import ApiError
from sg_api.core.logging import get_logger
from sg_api.services import forecasts, plans
from sg_api.services.models import ModelService
from sg_api.services.supabase import SupabaseGateway

log = get_logger("sg_api.automation")

IMPORTS_BUCKET = "imports"
HIGH_PROBABILITY = 0.5
Locale = Literal["en", "es"]


class ServiceGateway(SupabaseGateway):
    """The Gateway protocol with the service role instead of a user's token (RLS bypassed).

    For scheduled jobs only; never pass it to code that serves a user's request."""

    def _headers(self, token: str) -> dict[str, str]:
        key = self.settings.supabase_service_role_key
        if not key:
            raise ApiError(503, "service role key is not configured")
        headers = super()._headers(key)
        headers["apikey"] = key
        return headers


class DepartmentRun(BaseModel):
    department_id: str
    target_date: dt.date
    status: Literal["forecast", "no_final_plan", "failed"]
    forecast_id: str | None = None
    alert: Literal["sent", "not_needed", "already_sent", "no_recipients", "skipped", "failed"] = (
        "not_needed"
    )
    briefing: Literal["llm", "template", "failed", "none"] = "none"


class NightlyRun(BaseModel):
    departments: list[DepartmentRun]
    forecasts: int
    alerts_sent: int


class CleanupRun(BaseModel):
    idempotency_keys: int
    agent_cache: int
    translations_cache: int = 0
    draft_plans: int
    draft_actuals: int
    import_files: int
    import_file_errors: int


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------


def needs_alert(forecast: forecasts.ForecastOut, settings: dict[str, Any]) -> bool:
    """p50 at or above the department's alert threshold, or P(High) of at least 0.5."""
    threshold = settings.get("alert_threshold_hours")
    if threshold is not None and float(forecast.ot_p50) >= float(threshold):
        return True
    p_high = (forecast.burden_probs or {}).get("high")
    return p_high is not None and float(p_high) >= HIGH_PROBABILITY


EMAIL_TEXT: dict[Locale, dict[str, str]] = {
    "en": {
        "subject": "SterileGuard: overtime alert for {date}",
        "intro": "Tomorrow's forecast for {date} is above your department's alert level.",
        "range": "Overtime: most likely {p50} h (80% range {p10} to {p90} h).",
        "high": "Chance of a high-burden day: {p}%.",
        "drivers": "Main drivers:",
        "link": "Open the forecast: {url}",
        "disclaimer": "Model estimate, not a guarantee. Decision support only.",
        "footer": "You get this because you are a supervisor in SterileGuard AI.",
    },
    "es": {
        "subject": "SterileGuard: alerta de horas extra para el {date}",
        "intro": "El pronóstico para el {date} supera el nivel de alerta de su departamento.",
        "range": "Horas extra: lo más probable {p50} h (rango del 80 %: {p10} a {p90} h).",
        "high": "Probabilidad de un día de carga alta: {p} %.",
        "drivers": "Factores principales:",
        "link": "Abrir el pronóstico: {url}",
        "disclaimer": (
            "Estimación del modelo, no una garantía. Solo apoyo a la decisión. "
            "(Traducción automática pendiente de revisión.)"
        ),
        "footer": "Recibe este mensaje porque es supervisor en SterileGuard AI.",
    },
}


def _hours(value: float | None) -> str:
    return "?" if value is None else f"{float(value):.1f}"


def alert_email(forecast: forecasts.ForecastOut, locale: str, site_url: str) -> tuple[str, str]:
    """Subject and plain-text body: date, range, top two drivers, link, disclaimer."""
    lang: Locale = "es" if locale == "es" else "en"
    t = EMAIL_TEXT[lang]
    date = forecast.target_date.isoformat()
    lines = [
        t["intro"].format(date=date),
        "",
        t["range"].format(
            p50=_hours(forecast.ot_p50), p10=_hours(forecast.ot_p10), p90=_hours(forecast.ot_p90)
        ),
    ]
    p_high = (forecast.burden_probs or {}).get("high")
    if p_high is not None:
        lines.append(t["high"].format(p=round(float(p_high) * 100)))
    # Driver sentences are English (default_text); the web app localizes them from text_key.
    top = [d.default_text for d in forecast.drivers[:2] if d.default_text]
    if top:
        lines += ["", t["drivers"], *[f"- {text}" for text in top]]
    url = f"{site_url.rstrip('/')}/app"
    lines += ["", t["link"].format(url=url), "", t["disclaimer"], "", t["footer"]]
    return t["subject"].format(date=date), "\n".join(lines)


@dataclass
class Mailer:
    """SMTP sender. Without SMTP settings, alerts are recorded as skipped (nothing is sent)."""

    host: str | None
    port: int
    user: str | None
    password: str | None
    sender: str | None
    sent: list[tuple[str, str]] = field(default_factory=list)  # (to, subject), for tests

    @classmethod
    def from_settings(cls, s: Settings) -> Mailer:
        return cls(s.smtp_host, s.smtp_port, s.smtp_user, s.smtp_password, s.smtp_from)

    @property
    def configured(self) -> bool:
        return bool(self.host and self.sender)

    def _send_blocking(self, to: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"] = self.sender
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        assert self.host is not None
        with smtplib.SMTP(self.host, self.port, timeout=20) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if self.user and self.password:
                smtp.login(self.user, self.password)
            smtp.send_message(msg)

    async def send(self, to: str, subject: str, body: str) -> None:
        await asyncio.to_thread(self._send_blocking, to, subject, body)
        self.sent.append((to, subject))


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------

BriefingFn = Callable[[dict[str, Any], str], Awaitable[dict[str, Any]]]


@dataclass
class Automation:
    gw: SupabaseGateway
    models: ModelService
    mailer: Mailer
    site_url: str
    briefing: BriefingFn | None = None
    now: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.UTC)
    token: str = "service"  # ignored by ServiceGateway; kept for the Gateway protocol

    async def _departments(self) -> list[dict[str, Any]]:
        rows = await self.gw.select(
            self.token, "departments", {"select": "id,settings,facilities(timezone)"}
        )
        return rows

    async def _final_plan(self, dept: str, day: dt.date, source: str = "real") -> bool:
        rows = await self.gw.select(
            self.token,
            "shift_plans",
            {
                "select": "id",
                "department_id": f"eq.{dept}",
                "plan_date": f"eq.{day.isoformat()}",
                "source": f"eq.{source}",
                "status": "eq.final",
                "limit": "1",
            },
        )
        return bool(rows)

    async def run_nightly(self, alerts: bool = True) -> NightlyRun:
        out: list[DepartmentRun] = []
        for dept in await self._departments():
            out.append(await self._run_department(dept, alerts))
        sent = sum(1 for d in out if d.alert == "sent")
        made = sum(1 for d in out if d.status == "forecast")
        log.info("nightly_run", departments=len(out), forecasts=made, alerts_sent=sent)
        return NightlyRun(departments=out, forecasts=made, alerts_sent=sent)

    async def _run_department(self, dept: dict[str, Any], alerts: bool) -> DepartmentRun:
        dept_id = str(dept["id"])
        tz = ZoneInfo((dept.get("facilities") or {}).get("timezone") or "America/New_York")
        day = forecasts.next_workday(self.now().astimezone(tz).date())
        settings = dict(dept.get("settings") or {})
        if not await self._final_plan(dept_id, day, plans.entry_source(settings)):
            return DepartmentRun(department_id=dept_id, target_date=day, status="no_final_plan")
        try:
            forecast = await forecasts.compute(
                self.gw, self.token, None, dept_id, day, self.models, trigger="scheduled"
            )
        except ApiError as exc:
            log.warning("nightly_forecast_failed", department_id=dept_id, status=exc.status)
            return DepartmentRun(department_id=dept_id, target_date=day, status="failed")
        run = DepartmentRun(
            department_id=dept_id, target_date=day, status="forecast", forecast_id=forecast.id
        )
        run.briefing = await self._briefing(forecast, settings)
        if alerts:
            run.alert = await self._alert(forecast, settings)
        return run

    async def _briefing(
        self, forecast: forecasts.ForecastOut, settings: dict[str, Any]
    ) -> Literal["llm", "template", "failed", "none"]:
        """Prepare the briefing in the department's default language so the page opens fast."""
        if self.briefing is None:
            return "none"
        locale = settings.get("default_locale") or "en"
        try:
            out = await self.briefing(forecast.model_dump(mode="json"), locale)
        except Exception:
            log.warning("nightly_briefing_failed", department_id=forecast.department_id)
            return "failed"
        return "llm" if out.get("source") == "llm" else "template"

    async def _claim_alert(self, forecast: forecasts.ForecastOut) -> bool:
        """Insert the (department, date) row first; a duplicate means it was already handled."""
        try:
            await self.gw.insert(
                self.token,
                "alert_log",
                {
                    "department_id": forecast.department_id,
                    "target_date": forecast.target_date.isoformat(),
                    "forecast_id": forecast.id,
                },
            )
        except ApiError as exc:
            if exc.status == 409:
                return False
            raise
        return True

    async def _finish_alert(
        self, forecast: forecasts.ForecastOut, status: str, recipients: int
    ) -> None:
        await self.gw.update(
            self.token,
            "alert_log",
            {
                "department_id": f"eq.{forecast.department_id}",
                "target_date": f"eq.{forecast.target_date.isoformat()}",
            },
            {"status": status, "recipients": recipients},
        )

    async def _recipients(
        self, forecast: forecasts.ForecastOut, settings: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Supervisors and admins who want this alert: their own threshold (SG-32) or the
        department's."""
        rows = await self.gw.rpc(
            self.token, "alert_recipients_with_prefs", {"dept": forecast.department_id}
        )
        out = []
        for r in rows or []:
            override = r.get("threshold_override")
            mine = settings if override is None else {**settings, "alert_threshold_hours": override}
            if needs_alert(forecast, mine):
                out.append(r)
        return out

    async def _notify_in_app(
        self, forecast: forecasts.ForecastOut, recipients: list[dict[str, Any]]
    ) -> int:
        """One high-overtime notification per person and target date (SG-32 Part D)."""
        day = forecast.target_date.isoformat()
        seen = await self.gw.select(
            self.token,
            "notifications",
            {
                "select": "user_id",
                "type": "eq.high_overtime",
                "department_id": f"eq.{forecast.department_id}",
                "payload->>target_date": f"eq.{day}",
            },
        )
        done = {str(r["user_id"]) for r in seen}
        payload = {
            "forecast_id": forecast.id,
            "target_date": day,
            "ot_p50": round(float(forecast.ot_p50), 1),
            "burden_class": forecast.burden_class,
        }
        rows = [
            {
                "user_id": str(r["user_id"]),
                "department_id": forecast.department_id,
                "type": "high_overtime",
                "payload": payload,
            }
            for r in recipients
            if r.get("user_id") and str(r["user_id"]) not in done
        ]
        if rows:
            await self.gw.insert_many(self.token, "notifications", rows)
        return len(rows)

    async def _alert(
        self, forecast: forecasts.ForecastOut, settings: dict[str, Any]
    ) -> Literal["sent", "not_needed", "already_sent", "no_recipients", "skipped", "failed"]:
        wanting = await self._recipients(forecast, settings)
        if not wanting:
            return "not_needed"
        await self._notify_in_app(forecast, wanting)
        if not self.mailer.configured:
            log.info("nightly_alert_skipped", department_id=forecast.department_id, reason="smtp")
            return "skipped"
        if not await self._claim_alert(forecast):
            return "already_sent"
        # Email only to people who left email alerts on (notification_prefs).
        recipients = [
            (r["email"], r.get("locale") or "en")
            for r in wanting
            if r.get("email") and r.get("email_alerts", True)
        ]
        if not recipients:
            await self._finish_alert(forecast, "skipped", 0)
            return "no_recipients"
        sent = 0
        for email, locale in recipients:
            subject, body = alert_email(forecast, locale, self.site_url)
            try:
                await self.mailer.send(email, subject, body)
                sent += 1
            except (OSError, smtplib.SMTPException):
                log.warning("nightly_alert_send_failed", department_id=forecast.department_id)
        status = "sent" if sent else "failed"
        await self._finish_alert(forecast, status, sent)
        log.info("nightly_alert", department_id=forecast.department_id, recipients=sent)
        return "sent" if sent else "failed"

    async def cleanup(self) -> CleanupRun:
        result = await self.gw.rpc(self.token, "purge_expired", {})
        files: Iterable[dict[str, Any]] = result.get("import_files") or []
        removed = errors = 0
        for f in files:
            try:
                await self.gw.storage_delete(self.token, IMPORTS_BUCKET, str(f["path"]))
                await self.gw.update(
                    self.token, "import_jobs", {"id": f"eq.{f['job_id']}"}, {"storage_path": None}
                )
                removed += 1
            except (ApiError, httpx.HTTPError):
                errors += 1
        out = CleanupRun(
            idempotency_keys=int(result.get("idempotency_keys") or 0),
            agent_cache=int(result.get("agent_cache") or 0),
            translations_cache=int(result.get("translations_cache") or 0),
            draft_plans=int(result.get("draft_plans") or 0),
            draft_actuals=int(result.get("draft_actuals") or 0),
            import_files=removed,
            import_file_errors=errors,
        )
        log.info("nightly_cleanup", **out.model_dump())
        return out
