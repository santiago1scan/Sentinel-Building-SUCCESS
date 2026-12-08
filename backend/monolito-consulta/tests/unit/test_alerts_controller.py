"""Unit controller tests for /alerts endpoints (US13 / SCRUM-27)."""
from __future__ import annotations

import asyncio
import datetime
import json
import sys
import types
import unittest
from types import SimpleNamespace
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.responses import JSONResponse

if "jwt" not in sys.modules:
    try:
        import jwt  # noqa: F401
    except ModuleNotFoundError:
        _jwt = types.ModuleType("jwt")
        _jwt.PyJWTError = Exception
        _jwt.PyJWKClient = object
        sys.modules["jwt"] = _jwt

if "paho" not in sys.modules:
    try:
        import paho.mqtt.client  # noqa: F401
    except ModuleNotFoundError:
        _paho = types.ModuleType("paho")
        _paho_mqtt = types.ModuleType("paho.mqtt")
        _paho_client = types.ModuleType("paho.mqtt.client")
        _paho_client.Client = object
        _paho_client.CallbackAPIVersion = types.SimpleNamespace(VERSION2=2)
        sys.modules.update({"paho": _paho, "paho.mqtt": _paho_mqtt, "paho.mqtt.client": _paho_client})

if "multipart" not in sys.modules:
    try:
        import multipart  # noqa: F401
    except ModuleNotFoundError:
        _mp = types.ModuleType("multipart")
        _mp.__version__ = "0.0.20"
        _mp_mod = types.ModuleType("multipart.multipart")
        _mp_mod.parse_options_header = lambda v: (v, {})
        sys.modules.update({"multipart": _mp, "multipart.multipart": _mp_mod})

from app.api.auth import require_user
from app.api.deps import get_alert_service, get_app_user_repo
from app.api.routes.alerts import router as alerts_router
from app.core.exceptions import AppException
from app.core.firebase_auth import FirebaseUser


async def _asgi_request(asgi_app: FastAPI, method: str, url: str, body: dict | None = None) -> tuple[int, object]:
    parts = urlsplit(url)
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = [(b"host", b"testserver")]
    if body is not None:
        headers.append((b"content-type", b"application/json"))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": parts.path,
        "raw_path": parts.path.encode("utf-8"),
        "query_string": parts.query.encode("utf-8"),
        "headers": headers,
    }
    sent_body = False
    status_code = 500
    chunks: list[bytes] = []

    async def receive():
        nonlocal sent_body
        if not sent_body:
            sent_body = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    await asgi_app(scope, receive, send)
    raw = b"".join(chunks)
    return status_code, json.loads(raw.decode("utf-8")) if raw else None


def _sample_alert(alert_id: int = 1, *, event_uuid: str = "evt-1", handled_by: int | None = None) -> dict:
    now = datetime.datetime(2026, 12, 7, 15, 0, 0, tzinfo=datetime.timezone.utc)
    return {
        "alert_id": alert_id,
        "event_uuid": event_uuid,
        "alert_code": "HOTSPOT",
        "reading_id": 10,
        "handled_by_user_id": handled_by,
        "generated_at": now,
        "alert_type": "out_of_range",
        "direction": "high",
        "node_id": 2,
        "sensor_id": 5,
        "metric_id": 3,
        "started_at": now,
        "last_seen_at": now,
        "ended_at": None,
        "peak_value": 58.0,
        "deviation": 18.0,
        "reading_count": 2,
        "handled_at": now if handled_by else None,
        "severity": "emergencia",
    }


def _sample_open_alert(alert_id: int = 1) -> dict:
    return {
        **_sample_alert(alert_id),
        "floor": 1,
        "floor_name": "Piso 1",
        "zone_name": "Zona Norte",
        "node_code": "NODE-1",
        "sensor_code": "AMG8833",
        "metric_code": "maximum_c",
        "unit": "°C",
        "normal_minimum": 15.0,
        "normal_maximum": 40.0,
        "other_open_count": 0,
    }


class _StubAlertService:
    def __init__(self) -> None:
        self.items = {1: _sample_alert(1)}
        self.last_filters: dict | None = None

    async def create(self, alert_in):
        created = _sample_alert(2, event_uuid=alert_in.event_uuid)
        created["alert_code"] = alert_in.alert_code
        self.items[2] = created
        return created

    async def get_all(self, **kwargs):
        self.last_filters = kwargs
        start = kwargs.get("start")
        end = kwargs.get("end")
        if start and end and start > end:
            raise ValueError("from must not be after to")
        return list(self.items.values())

    async def get_open(self, **kwargs):
        return [_sample_open_alert(1)]

    async def get_unhandled(self):
        return [a for a in self.items.values() if a["handled_by_user_id"] is None]

    async def handle(self, alert_id: int, user_id: int):
        item = self.items.get(alert_id)
        if not item:
            return None
        item["handled_by_user_id"] = user_id
        item["handled_at"] = datetime.datetime(2026, 12, 7, 15, 5, 0, tzinfo=datetime.timezone.utc)
        return item

    async def get(self, alert_id: int):
        return self.items.get(alert_id)

    async def get_by_event_uuid(self, event_uuid: str):
        return next((a for a in self.items.values() if a["event_uuid"] == event_uuid), None)

    async def update(self, alert_id: int, alert_in):
        item = self.items.get(alert_id)
        if not item:
            return None
        if alert_in.alert_code is not None:
            item["alert_code"] = alert_in.alert_code
        return item

    async def get_by_reading(self, reading_id: int):
        return [a for a in self.items.values() if a["reading_id"] == reading_id]

    async def get_by_handled_user(self, user_id: int):
        return [a for a in self.items.values() if a["handled_by_user_id"] == user_id]


class _StubUserRepo:
    def __init__(self, user_id: int | None = 7) -> None:
        self.user_id = user_id

    async def get_by_email(self, email: str):
        if self.user_id is None:
            return None
        return SimpleNamespace(user_id=self.user_id, email=email)


class AlertsControllerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.service = _StubAlertService()
        self.users = _StubUserRepo(user_id=7)
        self.test_app = FastAPI()

        @self.test_app.exception_handler(AppException)
        async def _handle_app_exc(_req, exc: AppException):
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

        self.test_app.include_router(alerts_router)
        self.test_app.dependency_overrides[require_user] = lambda: FirebaseUser(
            uid="u-1", email="admin@example.com", email_verified=True
        )
        self.test_app.dependency_overrides[get_alert_service] = lambda: self.service
        self.test_app.dependency_overrides[get_app_user_repo] = lambda: self.users

    def _req(self, method: str, url: str, body: dict | None = None) -> tuple[int, object]:
        return asyncio.run(_asgi_request(self.test_app, method, url, body))

    def test_create_list_filters_and_invalid_date_range_422(self) -> None:
        status, body = self._req(
            "POST",
            "/alerts",
            {"event_uuid": "evt-new", "alert_code": "SENSOR_STUCK", "alert_type": "technical"},
        )
        self.assertEqual(status, 201)
        self.assertEqual(body["alert_id"], 2)

        status_list, _ = self._req(
            "GET",
            "/alerts?building_id=1&zone_id=2&node_id=3&status=open&severity=emergencia",
        )
        self.assertEqual(status_list, 200)
        self.assertEqual(self.service.last_filters["severity"], "emergencia")

        status_bad, _ = self._req(
            "GET",
            "/alerts?from=2026-12-07T18:00:00Z&to=2026-12-07T12:00:00Z",
        )
        self.assertEqual(status_bad, 422)

    def test_open_unhandled_get_uuid_patch_reading_and_handled_by(self) -> None:
        self.assertEqual(self._req("GET", "/alerts/open")[0], 200)
        self.assertEqual(self._req("GET", "/alerts/unhandled")[0], 200)

        self.assertEqual(self._req("GET", "/alerts/1")[0], 200)
        self.assertEqual(self._req("GET", "/alerts/999")[0], 404)

        self.assertEqual(self._req("GET", "/alerts/event-uuid/evt-1")[0], 200)
        self.assertEqual(self._req("GET", "/alerts/event-uuid/missing")[0], 404)

        status_patch, patched = self._req("PATCH", "/alerts/1", {"alert_code": "UPDATED_CODE"})
        self.assertEqual(status_patch, 200)
        self.assertEqual(patched["alert_code"], "UPDATED_CODE")
        self.assertEqual(self._req("PATCH", "/alerts/999", {"alert_code": "X"})[0], 404)

        self.assertEqual(len(self._req("GET", "/alerts/reading/10")[1]), 1)

    def test_handle_alert_audits_verified_user_and_rejects_unregistered_or_missing(self) -> None:
        status, handled = self._req("POST", "/alerts/1/handle")
        self.assertEqual(status, 200)
        self.assertEqual(handled["handled_by_user_id"], 7)
        self.assertEqual(len(self._req("GET", "/alerts/handled-by/7")[1]), 1)

        self.assertEqual(self._req("POST", "/alerts/999/handle")[0], 404)

        self.users.user_id = None
        self.assertEqual(self._req("POST", "/alerts/1/handle")[0], 403)


if __name__ == "__main__":
    unittest.main()
