"""Unit tests for same-building LoRa relay authorization and NODE_RELAY_MODE technical alert."""
from datetime import datetime, timedelta, timezone

import pytest

from app.analytics.alert_engine import NODE_RELAY_MODE, TECHNICAL, AlertEngine
from app.core.exceptions import ForbiddenError
from app.models.alert import Alert
from app.services.node_auth_service import NodeAuthService
from tests.helpers import FakeNodeRepository, make_node


class _FakeAlertStore:
    def __init__(self) -> None:
        self.alerts: list[Alert] = []

    async def find_open(
        self,
        *,
        alert_type: str,
        alert_code: str,
        sensor_id: int | None = None,
        metric_id: int | None = None,
        node_id: int | None = None,
        direction: str | None = None,
    ) -> Alert | None:
        for alert in self.alerts:
            if (
                alert.ended_at is None
                and alert.alert_type == alert_type
                and alert.alert_code == alert_code
                and alert.node_id == node_id
                and alert.sensor_id == sensor_id
                and alert.metric_id == metric_id
                and alert.direction == direction
            ):
                return alert
        return None

    async def find_open_by_prefix(
        self,
        *,
        alert_type: str,
        alert_code_prefix: str,
        node_id: int | None = None,
    ) -> Alert | None:
        for alert in self.alerts:
            if (
                alert.ended_at is None
                and alert.alert_type == alert_type
                and (
                    alert.alert_code == alert_code_prefix
                    or alert.alert_code.startswith(f"{alert_code_prefix}:")
                )
                and alert.node_id == node_id
                and alert.sensor_id is None
                and alert.metric_id is None
            ):
                return alert
        return None

    async def add(self, alert: Alert) -> Alert:
        self.alerts.append(alert)
        return alert

    async def open_out_of_range(self, sensor_id: int, metric_id: int) -> list[Alert]:
        return []

    async def open_out_of_range_by_node(self, node_id: int) -> list[tuple[Alert, str]]:
        return []

    async def recent_summary_extremes(self, sensor_id: int, metric_id: int, limit: int) -> list[tuple[float, float]]:
        return []


@pytest.mark.asyncio
async def test_relay_allows_same_building_neighbor_with_lora_relay_transport():
    relay_node = make_node("NODE-FLOOR-2", node_id=2)
    repo = FakeNodeRepository(
        {"tok-2": relay_node},
        buildings_by_code={"NODE-FLOOR-1": 10, "NODE-FLOOR-2": 10},
    )
    service = NodeAuthService(repo)

    await service.ensure_can_report_bridges(relay_node, ["NODE-FLOOR-1"], transport="lora_relay")


@pytest.mark.asyncio
async def test_relay_rejects_foreign_bridge_when_transport_is_not_lora_relay():
    node = make_node("NODE-FLOOR-2", node_id=2)
    repo = FakeNodeRepository(
        {"tok-2": node},
        buildings_by_code={"NODE-FLOOR-1": 10, "NODE-FLOOR-2": 10},
    )
    service = NodeAuthService(repo)

    with pytest.raises(ForbiddenError) as exc_info:
        await service.ensure_can_report_bridges(node, ["NODE-FLOOR-1"], transport="rest")

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_relay_rejects_node_from_different_building():
    relay_node = make_node("NODE-FLOOR-2", node_id=2)
    repo = FakeNodeRepository(
        {"tok-2": relay_node},
        buildings_by_code={"NODE-FLOOR-2": 10, "NODE-OTHER-BLD": 99},
    )
    service = NodeAuthService(repo)

    with pytest.raises(ForbiddenError) as exc_info:
        await service.ensure_can_report_bridges(relay_node, ["NODE-OTHER-BLD"], transport="lora_relay")

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_relay_rejects_unknown_target_node():
    relay_node = make_node("NODE-FLOOR-2", node_id=2)
    repo = FakeNodeRepository(
        {"tok-2": relay_node},
        buildings_by_code={"NODE-FLOOR-2": 10},
    )
    service = NodeAuthService(repo)

    with pytest.raises(ForbiddenError) as exc_info:
        await service.ensure_can_report_bridges(relay_node, ["NODE-UNKNOWN"], transport="lora_relay")

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_alert_engine_opens_and_closes_node_relay_mode():
    store = _FakeAlertStore()
    engine = AlertEngine(store)
    t0 = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
    t1 = t0 + timedelta(seconds=30)
    t2 = t0 + timedelta(seconds=60)

    # First relayed message opens technical notice NODE_RELAY_MODE.
    opened = await engine.on_relay_mode(node_id=1, is_relayed=True, at=t0)
    assert opened is not None
    assert opened.alert_type == TECHNICAL
    assert opened.alert_code == NODE_RELAY_MODE
    assert opened.ended_at is None
    assert len(store.alerts) == 1

    # Second relayed message extends the existing notice without creating a duplicate.
    extended = await engine.on_relay_mode(node_id=1, is_relayed=True, at=t1)
    assert extended is opened
    assert extended.last_seen_at == t1
    assert len(store.alerts) == 1

    # Direct message (Wi-Fi recovered) automatically closes NODE_RELAY_MODE.
    closed = await engine.on_relay_mode(node_id=1, is_relayed=False, at=t2)
    assert closed is None
    assert opened.ended_at == t2


@pytest.mark.asyncio
async def test_alert_engine_tracks_relayed_by_neighbor_and_updates_without_duplicates():
    store = _FakeAlertStore()
    engine = AlertEngine(store)
    t0 = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
    t1 = t0 + timedelta(seconds=30)
    t2 = t0 + timedelta(seconds=60)

    opened = await engine.on_relay_mode(node_id=1, is_relayed=True, at=t0, relayed_by="NODE-FLOOR-2")
    assert opened is not None
    assert opened.alert_code == "NODE_RELAY_MODE:NODE-FLOOR-2"
    assert len(store.alerts) == 1

    # Neighbor changes -> updates existing alert_code without creating a duplicate.
    switched = await engine.on_relay_mode(node_id=1, is_relayed=True, at=t1, relayed_by="NODE-FLOOR-3")
    assert switched is opened
    assert switched.alert_code == "NODE_RELAY_MODE:NODE-FLOOR-3"
    assert switched.last_seen_at == t1
    assert len(store.alerts) == 1

    # Direct traffic closes the prefixed relay alert.
    await engine.on_relay_mode(node_id=1, is_relayed=False, at=t2)
    assert opened.ended_at == t2
