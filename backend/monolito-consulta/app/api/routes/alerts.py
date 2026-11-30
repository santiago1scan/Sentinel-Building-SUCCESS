"""Alert routes - Create, Read, Update."""
import datetime
from collections.abc import Sequence
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.auth import require_user
from app.api.deps import get_alert_service, get_app_user_repo
from app.core.exceptions import ForbiddenError
from app.core.firebase_auth import FirebaseUser
from app.repositories.app_user_repository import AppUserRepository
from app.schemas.alert import AlertCreate, AlertRead, AlertUpdate, OpenAlert
from app.services.alert_service import AlertService

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.post("", response_model=AlertRead, status_code=201)
async def create_alert(
    alert_in: AlertCreate,
    service: AlertService = Depends(get_alert_service),
):
    return await service.create(alert_in)


@router.get("", response_model=Sequence[AlertRead])
async def list_alerts(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    building_id: int | None = Query(None, ge=1),
    zone_id: int | None = Query(None, ge=1),
    node_id: int | None = Query(None, ge=1),
    start: datetime.datetime | None = Query(None, alias="from", description="Start of time range (ISO-8601)"),
    end: datetime.datetime | None = Query(None, alias="to", description="End of time range (ISO-8601)"),
    status: Literal["open", "closed", "handled", "unhandled"] | None = Query(None),
    severity: Literal["emergencia", "leve"] | None = Query(None),
    service: AlertService = Depends(get_alert_service),
):
    try:
        return await service.get_all(
            limit=limit,
            offset=offset,
            building_id=building_id,
            zone_id=zone_id,
            node_id=node_id,
            start=start,
            end=end,
            status=status,
            severity=severity,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


# Fixed paths go before "/{alert_id}"; declared after it they never match (unhandled answered 422 before).
@router.get("/open", response_model=list[OpenAlert])
async def list_open_alerts(
    building_id: int | None = Query(None, ge=1),
    zone_id: int | None = Query(None, ge=1),
    severity: Literal["emergencia", "leve"] | None = Query(None),
    service: AlertService = Depends(get_alert_service),
):
    """Open alerts with floor, zone, sensor and normal range; emergencies first, biggest deviation on top."""
    return await service.get_open(building_id=building_id, zone_id=zone_id, severity=severity)


@router.get("/unhandled", response_model=Sequence[AlertRead])
async def get_unhandled_alerts(
    service: AlertService = Depends(get_alert_service),
):
    return await service.get_unhandled()


@router.post("/{alert_id}/handle", response_model=AlertRead)
async def handle_alert(
    alert_id: int,
    caller: FirebaseUser = Depends(require_user),
    users: AppUserRepository = Depends(get_app_user_repo),
    service: AlertService = Depends(get_alert_service),
):
    """The guard marks the alert as handled (who and when). The event stays open until the data is normal.

    The guard is the signed-in Firebase user (verified email matched to app_user), never an id sent in the body:
    otherwise anyone signed in could record that someone else handled it (security review, 14-Nov-2026).
    """
    user = await users.get_by_email(caller.email) if caller.email and caller.email_verified else None
    if user is None:
        raise ForbiddenError("Your login has no verified email registered in app_user")
    alert = await service.handle(alert_id, user.user_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.get("/{alert_id}", response_model=AlertRead)
async def get_alert(
    alert_id: int,
    service: AlertService = Depends(get_alert_service),
):
    alert = await service.get(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.get("/event-uuid/{event_uuid}", response_model=AlertRead | None)
async def get_alert_by_event_uuid(
    event_uuid: str,
    service: AlertService = Depends(get_alert_service),
):
    alert = await service.get_by_event_uuid(event_uuid)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.patch("/{alert_id}", response_model=AlertRead)
async def update_alert(
    alert_id: int,
    alert_in: AlertUpdate,
    service: AlertService = Depends(get_alert_service),
):
    alert = await service.update(alert_id, alert_in)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.get("/reading/{reading_id}", response_model=Sequence[AlertRead])
async def get_alerts_by_reading(
    reading_id: int,
    service: AlertService = Depends(get_alert_service),
):
    return await service.get_by_reading(reading_id)


@router.get("/handled-by/{user_id}", response_model=Sequence[AlertRead])
async def get_alerts_by_handled_user(
    user_id: int,
    service: AlertService = Depends(get_alert_service),
):
    return await service.get_by_handled_user(user_id)
