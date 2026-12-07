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

from app.core.lora_protocol import (
    ALERT,
    DEFAULT_METRIC_BY_SENSOR,
    EVENTS,
    MAP_CHUNK_DATA_BYTES,
    METRIC_IDS_BY_SENSOR_KEY,
    METRICS,
    READING,
    SENSORS,
    LoRaFrame,
    encode_map_chunk,
    encode_map_meta,
    scale_metric_value,
)
from app.datos.canales.lora_udp import VirtualSX1262

PRIORITY_ALERT = 0
PRIORITY_READING = 1
PRIORITY_MAP = 2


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

    sensor_id = SENSORS.get(model, 1)
    return LoRaFrame(
        frame_type=ALERT if is_alert else READING,
        message_uid=message_uid,
        node=_node_number(node_code),
        sensor=sensor_id,
        event=EVENTS.get(event, 0),
        sequence=sequence,
        timestamp=int(time.time()),
        value_scaled=value_clamped,
        threshold_scaled=threshold_clamped,
        battery_mv=battery_mv,
        metric=DEFAULT_METRIC_BY_SENSOR.get(sensor_id, 1),
    )


def _is_metric_out_of_range(metric_id: int, value: float) -> bool:
    meta = METRICS[metric_id]
    threshold = float(meta["threshold"])
    if meta["alert_below"]:
        return value <= threshold
    return value >= threshold


def build_raw_metric_frames(
    node_code: str,
    lecturas: list[dict[str, Any]],
    *,
    seq_iter: itertools.count[int],
) -> list[tuple[int, LoRaFrame]]:
    """Construye tramas LoRa de 46B solo con datos crudos (una trama por métrica de cada sensor)."""
    latest_by_sensor: dict[str, dict[str, Any]] = {}
    battery_mv = 12000

    for lectura in lecturas:
        l_node = lectura.get("node_code") or lectura.get("node_id") or node_code
        if l_node != node_code:
            continue
        model = str(lectura.get("sensor_model") or "")
        payload = lectura.get("payload") or {}
        if model == "INA219":
            v = payload.get("bus_voltage_v")
            if isinstance(v, (int, float)):
                battery_mv = max(0, min(65535, int(round(v * 1000))))
        if model in SENSORS:
            latest_by_sensor[model] = payload

    now_ts = int(time.time())
    node_num = _node_number(node_code)
    frames: list[tuple[int, LoRaFrame]] = []

    for model, payload in latest_by_sensor.items():
        sensor_id = SENSORS[model]
        for key, raw_val in payload.items():
            if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
                continue
            metric_id = METRIC_IDS_BY_SENSOR_KEY.get((model, key))
            if metric_id is None:
                continue
            meta = METRICS[metric_id]
            val = float(raw_val)
            is_alert = _is_metric_out_of_range(metric_id, val)
            if model == "INA219" and key == "bus_voltage_v" and payload.get("battery_low"):
                is_alert = True
            event_name = meta["event"] if is_alert else "NORMAL"
            frame = LoRaFrame(
                frame_type=ALERT if is_alert else READING,
                message_uid=str(uuid.uuid4()),
                node=node_num,
                sensor=sensor_id,
                event=EVENTS.get(event_name, 0),
                sequence=next(seq_iter),
                timestamp=now_ts,
                value_scaled=scale_metric_value(metric_id, val),
                threshold_scaled=scale_metric_value(metric_id, float(meta["threshold"])),
                battery_mv=battery_mv,
                metric=metric_id,
            )
            priority = PRIORITY_ALERT if is_alert else PRIORITY_READING
            frames.append((priority, frame))

    return frames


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
        self._key = key
        self.acks: dict[str, str] = {}
        self.transmitted: list[LoRaFrame] = []
        self._seq = itertools.count(1)
        self._order = itertools.count(1)
        self._queue: queue.PriorityQueue[tuple[int, int, LoRaFrame | bytes | None]] = queue.PriorityQueue()
        self._last_map_signature: str | None = None
        self._last_map_sent_at: float = 0.0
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

    def encolar_lecturas_crudas(self, lecturas: list[dict[str, Any]]) -> list[LoRaFrame]:
        """Encola solo datos crudos por métrica de cada sensor (nunca promedios agregados)."""
        pairs = build_raw_metric_frames(self.node_code, lecturas, seq_iter=self._seq)
        queued: list[LoRaFrame] = []
        for priority, frame in pairs:
            self._queue.put((priority, next(self._order), frame))
            queued.append(frame)
        return queued

    def encolar_mapa_esquematico(
        self,
        esquema: dict[str, Any],
        *,
        min_interval_s: float = 45.0,
    ) -> int:
        """Encola 1 trama MAP_META + 6 tramas MAP_CHUNK (96 B = 32x24 bits) en prioridad baja."""
        bitmap: bytes = esquema.get("bitmap_bytes") or b""
        if not bitmap:
            return 0
        signature = f"{esquema.get('updated_at')}:{len(bitmap)}"
        now = time.monotonic()
        if signature == self._last_map_signature and (now - self._last_map_sent_at) < min_interval_s:
            return 0
        self._last_map_signature = signature
        self._last_map_sent_at = now

        node_num = _node_number(self.node_code)
        total_chunks = (len(bitmap) + MAP_CHUNK_DATA_BYTES - 1) // MAP_CHUNK_DATA_BYTES
        meta_pkt = encode_map_meta(
            message_uid=str(uuid.uuid4()),
            node=node_num,
            floor_id=int(esquema.get("floor_id") or 0),
            grid_cols=int(esquema.get("grid_cols") or 6),
            grid_rows=int(esquema.get("grid_rows") or 4),
            zone_x=int(esquema.get("zone_x") or 0),
            zone_y=int(esquema.get("zone_y") or 0),
            zone_w=int(esquema.get("zone_w") or 2),
            zone_h=int(esquema.get("zone_h") or 2),
            map_w=int(esquema.get("map_w") or 32),
            map_h=int(esquema.get("map_h") or 24),
            total_chunks=total_chunks,
            key=self._key,
        )
        self._queue.put((PRIORITY_MAP, next(self._order), meta_pkt))
        for idx in range(total_chunks):
            chunk = bitmap[idx * MAP_CHUNK_DATA_BYTES : (idx + 1) * MAP_CHUNK_DATA_BYTES]
            chunk_pkt = encode_map_chunk(
                message_uid=str(uuid.uuid4()),
                node=node_num,
                chunk_index=idx,
                data=chunk,
                key=self._key,
            )
            self._queue.put((PRIORITY_MAP, next(self._order), chunk_pkt))
        return 1 + total_chunks

    def _drain_loop(self) -> None:
        while self._running:
            try:
                _, _, item = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if item is None:
                self._queue.task_done()
                break
            try:
                if isinstance(item, bytes):
                    self._channel.transmit_raw(item)
                else:
                    self._channel.transmit(item)
                    self.transmitted.append(item)
            finally:
                self._queue.task_done()

    def wait_idle(self, timeout: float = 5.0) -> None:
        deadline = time.monotonic() + timeout
        while self._queue.unfinished_tasks > 0 and time.monotonic() < deadline:
            time.sleep(0.02)

    def close(self) -> None:
        self._running = False
        self._queue.put((PRIORITY_MAP + 1, next(self._order), None))
        if self._worker.is_alive():
            self._worker.join(timeout=1.5)
        self._channel.close()
