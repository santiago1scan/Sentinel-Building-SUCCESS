"""Alert service - Create, Read, Update operations."""
import datetime
from collections.abc import Sequence

from app.repositories.alert_repository import AlertRepository
from app.schemas.alert import AlertCreate, AlertRead, AlertUpdate, OpenAlert


def _as_utc(value: datetime.datetime | None) -> datetime.datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=datetime.timezone.utc) if value.tzinfo is None else value.astimezone(datetime.timezone.utc)


class AlertService:
    def __init__(self, repository: AlertRepository):
        self.repository = repository

    async def create(self, alert_in: AlertCreate) -> AlertRead:
        alert = await self.repository.create(alert_in)
        return AlertRead.model_validate(alert)

    async def get(self, alert_id: int) -> AlertRead | None:
        alert = await self.repository.get(alert_id)
        return AlertRead.model_validate(alert) if alert else None

    async def get_all(
        self,
        limit: int = 100,
        offset: int = 0,
        *,
        building_id: int | None = None,
        zone_id: int | None = None,
        node_id: int | None = None,
        start: datetime.datetime | None = None,
        end: datetime.datetime | None = None,
        status: str | None = None,
        severity: str | None = None,
    ) -> Sequence[AlertRead]:
        start_utc = _as_utc(start)
        end_utc = _as_utc(end)
        if start_utc is not None and end_utc is not None and start_utc > end_utc:
            raise ValueError("'from' must be earlier than or equal to 'to'")
        alerts = await self.repository.get_filtered(
            limit=limit,
            offset=offset,
            building_id=building_id,
            zone_id=zone_id,
            node_id=node_id,
            start=start_utc,
            end=end_utc,
            status=status,
            severity=severity,
        )
        return [AlertRead.model_validate(a) for a in alerts]

    async def update(self, alert_id: int, alert_in: AlertUpdate) -> AlertRead | None:
        alert = await self.repository.get(alert_id)
        if not alert:
            return None
        updated = await self.repository.update(alert, alert_in)
        return AlertRead.model_validate(updated)

    async def get_by_event_uuid(self, event_uuid: str) -> AlertRead | None:
        alert = await self.repository.get_by_event_uuid(event_uuid)
        return AlertRead.model_validate(alert) if alert else None

    async def get_by_reading(self, reading_id: int) -> Sequence[AlertRead]:
        alerts = await self.repository.get_by_reading(reading_id)
        return [AlertRead.model_validate(a) for a in alerts]

    async def get_by_handled_user(self, user_id: int) -> Sequence[AlertRead]:
        alerts = await self.repository.get_by_handled_user(user_id)
        return [AlertRead.model_validate(a) for a in alerts]

    async def get_unhandled(self) -> Sequence[AlertRead]:
        alerts = await self.repository.get_unhandled()
        return [AlertRead.model_validate(a) for a in alerts]

    async def get_open(
        self,
        *,
        building_id: int | None = None,
        zone_id: int | None = None,
        severity: str | None = None,
    ) -> list[OpenAlert]:
        """What the guard sees, emergencies first and the biggest deviation on top."""
        rows = await self.repository.get_open_with_context(
            building_id=building_id,
            zone_id=zone_id,
            severity=severity,
        )
        return [
            OpenAlert(**AlertRead.model_validate(row.pop("alert")).model_dump(), **row)
            for row in rows
        ]

    async def handle(self, alert_id: int, user_id: int) -> AlertRead | None:
        alert = await self.repository.get(alert_id)
        if not alert:
            return None
        return AlertRead.model_validate(await self.repository.mark_handled(alert, user_id))
