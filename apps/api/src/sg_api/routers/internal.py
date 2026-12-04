"""Internal routes for the nightly workflow (SG-30). Hidden from the public OpenAPI, guarded by
X-Internal-Token, and answered with 404 when the token is missing or wrong so they cannot be
discovered. They run as the service role: see sg_api.services.automation."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request

from sg_api.core.config import Settings, get_settings
from sg_api.core.errors import ApiError
from sg_api.routers.models import get_model_service
from sg_api.services.agents import AgentService
from sg_api.services.automation import (
    Automation,
    CleanupRun,
    Mailer,
    NightlyRun,
    ServiceGateway,
)
from sg_api.services.models import ModelService

router = APIRouter(prefix="/internal", tags=["internal"], include_in_schema=False)


def check_internal_token(
    x_internal_token: str = Header(default=""),
    settings: Settings = Depends(get_settings),
) -> None:
    if not settings.internal_token or not hmac.compare_digest(
        x_internal_token.encode(), settings.internal_token.encode()
    ):
        raise ApiError(404, "not found")


def get_automation(
    request: Request,
    _: None = Depends(check_internal_token),
    settings: Settings = Depends(get_settings),
    models: ModelService = Depends(get_model_service),
) -> Automation:
    if not settings.supabase_service_role_key:
        raise ApiError(503, "service role key is not configured")
    agents: AgentService | None = getattr(request.app.state, "agent_service", None)
    briefing = None
    if agents is not None:
        service = agents

        async def briefing(forecast: dict[str, Any], locale: str) -> dict[str, Any]:
            return await service.briefing(forecast, "es" if locale == "es" else "en", None)

    return Automation(
        gw=ServiceGateway(settings),
        models=models,
        mailer=Mailer.from_settings(settings),
        site_url=settings.site_url,
        briefing=briefing,
    )


@router.post("/forecasts/run", response_model=NightlyRun)
async def run_forecasts(
    alerts: bool = Query(True, description="Send alert emails for high days"),
    automation: Automation = Depends(get_automation),
) -> NightlyRun:
    """Forecast every department that has a final plan for its next workday (trigger
    'scheduled'), prepare the briefing, and email supervisors about high days once per date."""
    return await automation.run_nightly(alerts=alerts)


@router.post("/cleanup", response_model=CleanupRun)
async def run_cleanup(automation: Automation = Depends(get_automation)) -> CleanupRun:
    """Delete expired idempotency keys, agent cache rows, old drafts, and import files older
    than 24 hours."""
    return await automation.cleanup()
