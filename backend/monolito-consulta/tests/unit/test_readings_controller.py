"""Unit controller tests for /readings endpoints (US13 / SCRUM-26)."""
from __future__ import annotations

import asyncio
import datetime
import decimal
import json
import sys
import types
import unittest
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

from app.api.deps import get_reading_service
from app.api.routes.readings import router as readings_router
from app.core.exceptions import AppException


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


def _sample_reading(reading_id: int = 1, sensor_id: int = 10, node_id: int = 2, seq: int = 7) -> dict:
    now = datetime.datetime(2026, 12, 7, 15, 0, 0, tzinfo=datetime.timezone.utc)
    return {
        "reading_id": reading_id,
        "sensor_id": sensor_id,
        "receiving_node_id": node_id,
        "measured_at": now,
        "received_at": now,
        "measured_value": decimal.Decimal("24.5"),
        "sequence_number": seq,
        "message_id": 100,
        "metric_id": 3,
        "aggregation": "raw",
        "sample_count_sensor": 1,
        "alert_id": None,
    }


def _sample_alert(alert_id: int = 50, reading_id: int = 1) -> dict:
    now = datetime.datetime(2026, 12, 7, 15, 0, 0, tzinfo=datetime.timezone.utc)
    return {
        "alert_id": alert_id,
        "event_uuid": "evt-reading-50",
        "alert_code": "TEMP_HIGH",
        "reading_id": reading_id,
        "handled_by_user_id": None,
        "generated_at": now,
        "alert_type": "out_of_range",
        "direction": "high",
        "node_id": 2,
        "sensor_id": 10,
        "metric_id": 3,
        "started_at": now,
        "last_seen_at": now,
        "ended_at": None,
        "peak_value": 55.0,
        "deviation": 15.0,
        "reading_count": 1,
        "handled_at": None,
        "severity": "leve",
    }


class _StubReadingService:
    def __init__(self) -> None:
        self.items = {1: _sample_reading(1)}
        self.alerts = {1: [_sample_alert(50, reading_id=1)]}

    async def create(self, reading_in):
        created = _sample_reading(2, sensor_id=reading_in.sensor_id, node_id=reading_in.receiving_node_id)
        created["measured_value"] = reading_in.measured_value
        created["measured_at"] = reading_in.measured_at
        created["aggregation"] = reading_in.aggregation
        self.items[2] = created
        return created

    async def get_all(self, limit: int = 100, offset: int = 0):
        return list(self.items.values())[offset : offset + limit]

    async def get(self, reading_id: int):
        return self.items.get(reading_id)

    async def get_by_sensor(self, sensor_id: int, limit: int = 100, offset: int = 0):
        return [r for r in self.items.values() if r["sensor_id"] == sensor_id]

    async def get_by_receiving_node(self, node_id: int, limit: int = 100, offset: int = 0):
        return [r for r in self.items.values() if r["receiving_node_id"] == node_id]

    async def get_by_sequence_number(self, seq: int):
        return [r for r in self.items.values() if r["sequence_number"] == seq]

    async def get_alerts(self, reading_id: int):
        return self.alerts.get(reading_id, [])


class ReadingsControllerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.service = _StubReadingService()
        self.test_app = FastAPI()

        @self.test_app.exception_handler(AppException)
        async def _handle_app_exc(_req, exc: AppException):
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

        self.test_app.include_router(readings_router)
        self.test_app.dependency_overrides[get_reading_service] = lambda: self.service

    def _req(self, method: str, url: str, body: dict | None = None) -> tuple[int, object]:
        return asyncio.run(_asgi_request(self.test_app, method, url, body))

    def test_create_reading_returns_201_and_validates_aggregation(self) -> None:
        payload = {
            "sensor_id": 10,
            "receiving_node_id": 2,
            "measured_at": "2026-12-07T15:05:00Z",
            "measured_value": "48.25",
            "sequence_number": 8,
            "message_id": 101,
            "metric_id": 3,
            "aggregation": "raw",
        }
        status, body = self._req("POST", "/readings", payload)
        self.assertEqual(status, 201)
        self.assertEqual(body["reading_id"], 2)
        self.assertEqual(body["aggregation"], "raw")

        status_bad, _ = self._req("POST", "/readings", {**payload, "aggregation": "invalid"})
        self.assertEqual(status_bad, 422)

    def test_list_get_and_filter_readings_endpoints(self) -> None:
        status, items = self._req("GET", "/readings?limit=10&offset=0")
        self.assertEqual(status, 200)
        self.assertEqual(len(items), 1)

        status_one, one = self._req("GET", "/readings/1")
        self.assertEqual(status_one, 200)
        self.assertEqual(one["reading_id"], 1)

        status_missing, _ = self._req("GET", "/readings/999")
        self.assertEqual(status_missing, 404)

        self.assertEqual(len(self._req("GET", "/readings/sensor/10")[1]), 1)
        self.assertEqual(len(self._req("GET", "/readings/receiving-node/2")[1]), 1)
        self.assertEqual(len(self._req("GET", "/readings/sequence/7")[1]), 1)

    def test_get_reading_alerts_returns_associated_alerts(self) -> None:
        status, data = self._req("GET", "/readings/1/alerts")
        self.assertEqual(status, 200)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["alert_id"], 50)
        self.assertEqual(data[0]["alert_code"], "TEMP_HIGH")


if __name__ == "__main__":
    unittest.main()
