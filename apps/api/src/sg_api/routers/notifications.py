"""Notifications (SG-32 Part D, plan §6.5): the bell's list, mark-as-read and preferences.

Every call runs with the caller's token: RLS (0018) limits rows to the caller's own, and the
only column a user can change on a notification is read_at. Rows are written by database
triggers (shift submitted, import committed, model candidate) and by the nightly job.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, StrictBool, StrictFloat

from sg_api.core.auth import Principal
from sg_api.deps import current_user, get_gateway
from sg_api.services.supabase import Gateway

router = APIRouter(tags=["notifications"])

NotificationType = Literal[
    "high_overtime", "shift_awaiting_approval", "import_committed", "model_candidate"
]


class NotificationOut(BaseModel):
    id: str
    type: NotificationType
    department_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    read_at: dt.datetime | None = None
    created_at: dt.datetime


class NotificationList(BaseModel):
    unread: int
    items: list[NotificationOut]


class MarkRead(BaseModel):
    """Mark the given ids, or every unread one with all=true. Neither marks nothing."""

    ids: list[UUID] = Field(default_factory=list, max_length=100)
    all: StrictBool = False


class MarkReadOut(BaseModel):
    updated: int


class NotificationPrefs(BaseModel):
    email_alerts: StrictBool = True
    alert_threshold_override: StrictFloat | None = Field(default=None, ge=0, le=100)


@router.get("/notifications", response_model=NotificationList)
async def list_notifications(
    limit: int = Query(20, ge=1, le=50),
    principal: Principal = Depends(current_user),
    gw: Gateway = Depends(get_gateway),
) -> NotificationList:
    rows = await gw.select(
        principal.token,
        "notifications",
        {
            "select": "id,type,department_id,payload,read_at,created_at",
            "order": "created_at.desc",
            "limit": str(limit),
        },
    )
    unread_rows = await gw.select(
        principal.token,
        "notifications",
        {"select": "id", "read_at": "is.null", "limit": "100"},
    )
    return NotificationList(
        unread=len(unread_rows), items=[NotificationOut.model_validate(r) for r in rows]
    )


@router.post("/notifications/read", response_model=MarkReadOut)
async def mark_read(
    body: MarkRead,
    principal: Principal = Depends(current_user),
    gw: Gateway = Depends(get_gateway),
) -> MarkReadOut:
    if not body.ids and not body.all:
        return MarkReadOut(updated=0)
    params = {"read_at": "is.null"}
    if not body.all:
        params["id"] = f"in.({','.join(str(i) for i in body.ids)})"
    now = dt.datetime.now(dt.UTC).isoformat()
    rows = await gw.update(principal.token, "notifications", params, {"read_at": now})
    return MarkReadOut(updated=len(rows))


@router.get("/me/notification-prefs", response_model=NotificationPrefs)
async def get_prefs(
    principal: Principal = Depends(current_user), gw: Gateway = Depends(get_gateway)
) -> NotificationPrefs:
    rows = await gw.select(
        principal.token,
        "notification_prefs",
        {
            "select": "email_alerts,alert_threshold_override",
            "user_id": f"eq.{principal.user_id}",
        },
    )
    return NotificationPrefs.model_validate(rows[0]) if rows else NotificationPrefs()


@router.put("/me/notification-prefs", response_model=NotificationPrefs)
async def put_prefs(
    body: NotificationPrefs,
    principal: Principal = Depends(current_user),
    gw: Gateway = Depends(get_gateway),
) -> NotificationPrefs:
    row = await gw.upsert(
        principal.token,
        "notification_prefs",
        {
            "user_id": principal.user_id,
            "email_alerts": body.email_alerts,
            "alert_threshold_override": body.alert_threshold_override,
            "updated_at": dt.datetime.now(dt.UTC).isoformat(),
        },
        on_conflict="user_id",
    )
    return NotificationPrefs.model_validate(row)
