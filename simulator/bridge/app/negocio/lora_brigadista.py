"""Transmisor LoRa hacia el receptor del brigadista con cola de prioridad (US24, US25, NFR02).

- Las alertas inmediatas (ALERT, prioridad 0) siempre adelantan a las lecturas periódicas
  de 30 s (READING, prioridad 1).
- Usa tramas binarias cifradas + HMAC-SHA256 de 46 bytes (NFR01, NFR03).
- Nunca marca un mensaje como entregado al backend: las lecturas siguen `pending` en SQLite.
"""

from __future__ import annotations

import itertools
import queue
import threading
import time
import uuid
from typing import Any

from app.core.lora_protocol import ALERT, EVENTS, READING, SENSORS, LoRaFrame
from app.datos.canales.lora_udp import VirtualSX1262

PRIORITY_ALERT = 0
PRIORITY_READING = 1


def _node_number(node_code: str) -> int:
    digits = "".join(ch for ch in node_code if ch.isdigit())
    return int(digits) if digits else 1


def _build_frame(
    node_code: str,
    agregado: dict[str, Any],
    *,
    is_alert: bool,
    sequence: int,
) -> LoRaFrame:
    message_uid = str(agregado.get("message_uid") or uuid.uuid4())
    # Garantiza UUID válido de 16 bytes para el contrato binario.
    try:
        uuid.UUID(message_uid)
    except ValueError:
        message_uid = str(uuid.uuid5(uuid.NAMESPACE_DNS, message_uid))

    bridges = agregado.get("bridges") or [{}]
    sensors = bridges[0].get("sensors") or []
    model = "ADXL355"
    event = "NORMAL"
    value_scaled = 0
    threshold_scaled = 250
    battery_mv = 12000

    for sensor in sensors:
        s_model = sensor.get("sensor_model", "")
        data = sensor.get("data") or {}
        if s_model == "INA219":
            v = data.get("bus_voltage_v", data.get("voltage_avg_v", data.get("bus_voltage_v__min", 12.0)))
            if isinstance(v, (int, float)):
                battery_mv = max(0, min(65535, int(v * 1000)))
        if is_alert:
            rms = data.get("rms_g", data.get("rms_g__max", data.get("rms_max_g", 0)))
            if s_model == "ADXL355" and isinstance(rms, (int, float)) and rms >= 0.25:
                model, event, value_scaled, threshold_scaled = "ADXL355", "VIBRATION_HIGH", int(rms * 1000), 250
                break
            tmax = data.get("maximum_c", data.get("maximum_avg_c", 0))
            if s_model == "AMG8833" and isinstance(tmax, (int, float)) and tmax >= 40:
                model, event, value_scaled, threshold_scaled = "AMG8833", "HOTSPOT", int(tmax * 100), 4000
                break
            iaq = data.get("iaq_index", data.get("iaq_avg", data.get("iaq_index__avg", 0)))
            if s_model == "BME688" and isinstance(iaq, (int, float)) and iaq >= 250:
                model, event, value_scaled, threshold_scaled = "BME688", "AIR_QUALITY", int(iaq), 250
                break
            if s_model == "INA219" and data.get("battery_low", False):
                model, event, value_scaled, threshold_scaled = "INA219", "POWER_LOW", battery_mv, 11000
                break
        elif s_model in SENSORS:
            model = s_model
            rms = data.get("rms_g", data.get("rms_avg_g", data.get("rms_g__avg", 0)))
            if s_model == "ADXL355" and isinstance(rms, (int, float)):
                value_scaled, threshold_scaled = int(rms * 1000), 250

    if is_alert and event == "NORMAL":
        event = "VIBRATION_HIGH"

    value_clamped = max(-32768, min(32767, value_scaled))
    threshold_clamped = max(-32768, min(32767, threshold_scaled))

    return LoRaFrame(
        frame_type=ALERT if is_alert else READING,
        message_uid=message_uid,
        node=_node_number(node_code),
        sensor=SENSORS.get(model, 1),
        event=EVENTS.get(event, 0),
        sequence=sequence,
        timestamp=int(time.time()),
        value_scaled=value_clamped,
        threshold_scaled=threshold_clamped,
        battery_mv=battery_mv,
    )


class ColaLoraBrigadista:
    """Cola de prioridad sobre VirtualSX1262 para enviar ALERT (0) antes que READING (1)."""

    def __init__(
        self,
        node_code: str,
        receiver_host: str,
        receiver_port: int,
        key: bytes,
        loss_rate: float = 0.0,
    ) -> None:
        self.node_code = node_code
        self.acks: dict[str, str] = {}
        self.transmitted: list[LoRaFrame] = []
        self._seq = itertools.count(1)
        self._order = itertools.count(1)
        self._queue: queue.PriorityQueue[tuple[int, int, LoRaFrame | None]] = queue.PriorityQueue()
        self._running = True
        self._channel = VirtualSX1262(
            _node_number(node_code),
            receiver_host,
            receiver_port,
            key,
            self._on_ack,
            loss_rate=loss_rate,
        )
        self._worker = threading.Thread(
            target=self._drain_loop,
            name=f"lora-brigadist-{node_code.lower()}",
            daemon=True,
        )
        self._worker.start()

    def _on_ack(self, message_uid: str, status: str) -> None:
        self.acks[message_uid] = status

    def encolar(self, agregado: dict[str, Any], *, is_alert: bool) -> LoRaFrame:
        frame = _build_frame(
            self.node_code,
            agregado,
            is_alert=is_alert,
            sequence=next(self._seq),
        )
        priority = PRIORITY_ALERT if is_alert else PRIORITY_READING
        self._queue.put((priority, next(self._order), frame))
        return frame

    def _drain_loop(self) -> None:
        while self._running:
            try:
                _, _, frame = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if frame is None:
                self._queue.task_done()
                break
            try:
                self._channel.transmit(frame)
                self.transmitted.append(frame)
            finally:
                self._queue.task_done()

    def wait_idle(self, timeout: float = 5.0) -> None:
        deadline = time.monotonic() + timeout
        while self._queue.unfinished_tasks > 0 and time.monotonic() < deadline:
            time.sleep(0.02)

    def close(self) -> None:
        self._running = False
        self._queue.put((PRIORITY_READING + 1, next(self._order), None))
        if self._worker.is_alive():
            self._worker.join(timeout=1.5)
        self._channel.close()
