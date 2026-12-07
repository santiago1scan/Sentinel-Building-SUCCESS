"""Contrato binario LoRa v1 (46 bytes) con cifrado autenticado (Encrypt-then-MAC).

- Header (20 bytes, AAD): magic 'SB' (2), version (1), frame_type (1), message_uid UUID (16).
- Payload cifrado (18 bytes): node (1), sensor (1), event (1), metric (1),
  sequence (4), timestamp (4), value_scaled (2), threshold_scaled (2), battery_mv (2).
- Tag de integridad (8 bytes): HMAC-SHA256 truncado sobre header || ciphertext.
Total: 46 bytes (<= MAX_FRAME_BYTES = 64, cumple NFR01 y NFR03).
"""

from __future__ import annotations

import hashlib
import hmac
import struct
import time
import uuid
from dataclasses import dataclass
from typing import Any

MAGIC = b"SB"
VERSION = 1
ALERT, RADIO_ACK, HUMAN_ACK, HEARTBEAT, READING = 1, 2, 3, 4, 5

HEADER_STRUCT = struct.Struct("!2sBB16s")
PAYLOAD_STRUCT = struct.Struct("!BBBBIIhhH")
AUTH_BYTES = 8
MAX_FRAME_BYTES = 64
TOTAL_FRAME_BYTES = HEADER_STRUCT.size + PAYLOAD_STRUCT.size + AUTH_BYTES  # 46 bytes

SENSORS = {"ADXL355": 1, "AMG8833": 2, "BME688": 3, "INA219": 4}
SENSOR_NAMES = {value: key for key, value in SENSORS.items()}
EVENTS = {
    "NORMAL": 0,
    "VIBRATION_HIGH": 1,
    "HOTSPOT": 2,
    "AIR_QUALITY": 3,
    "POWER_LOW": 4,
}
EVENT_NAMES = {value: key for key, value in EVENTS.items()}

# Catálogo compacto de métricas crudas (1 byte en el payload cifrado, compatible con metric=0).
METRICS: dict[int, dict[str, Any]] = {
    1: {"key": "rms_g", "sensor": "ADXL355", "label": "Vibración RMS", "unit": "g", "scale": 1000, "threshold": 0.25, "alert_below": False, "event": "VIBRATION_HIGH"},
    2: {"key": "x_g", "sensor": "ADXL355", "label": "Aceleración X", "unit": "g", "scale": 1000, "threshold": 0.25, "alert_below": False, "event": "VIBRATION_HIGH"},
    3: {"key": "y_g", "sensor": "ADXL355", "label": "Aceleración Y", "unit": "g", "scale": 1000, "threshold": 0.25, "alert_below": False, "event": "VIBRATION_HIGH"},
    4: {"key": "z_g", "sensor": "ADXL355", "label": "Aceleración Z", "unit": "g", "scale": 1000, "threshold": 1.50, "alert_below": False, "event": "VIBRATION_HIGH"},
    5: {"key": "frequency_hz", "sensor": "ADXL355", "label": "Frecuencia", "unit": "Hz", "scale": 10, "threshold": 100.0, "alert_below": False, "event": "VIBRATION_HIGH"},
    6: {"key": "maximum_c", "sensor": "AMG8833", "label": "Temp. máxima", "unit": "°C", "scale": 100, "threshold": 40.0, "alert_below": False, "event": "HOTSPOT"},
    7: {"key": "average_c", "sensor": "AMG8833", "label": "Temp. promedio", "unit": "°C", "scale": 100, "threshold": 35.0, "alert_below": False, "event": "HOTSPOT"},
    8: {"key": "hot_pixels", "sensor": "AMG8833", "label": "Píxeles calientes", "unit": "px", "scale": 1, "threshold": 8.0, "alert_below": False, "event": "HOTSPOT"},
    9: {"key": "iaq_index", "sensor": "BME688", "label": "Índice IAQ", "unit": "IAQ", "scale": 1, "threshold": 250.0, "alert_below": False, "event": "AIR_QUALITY"},
    10: {"key": "temperature_c", "sensor": "BME688", "label": "Temperatura", "unit": "°C", "scale": 100, "threshold": 40.0, "alert_below": False, "event": "AIR_QUALITY"},
    11: {"key": "humidity_percent", "sensor": "BME688", "label": "Humedad", "unit": "%", "scale": 100, "threshold": 80.0, "alert_below": False, "event": "AIR_QUALITY"},
    12: {"key": "pressure_hpa", "sensor": "BME688", "label": "Presión", "unit": "hPa", "scale": 10, "threshold": 1050.0, "alert_below": False, "event": "AIR_QUALITY"},
    13: {"key": "tvoc_ppb", "sensor": "BME688", "label": "TVOC", "unit": "ppb", "scale": 1, "threshold": 500.0, "alert_below": False, "event": "AIR_QUALITY"},
    14: {"key": "bus_voltage_v", "sensor": "INA219", "label": "Voltaje bus", "unit": "V", "scale": 1000, "threshold": 11.0, "alert_below": True, "event": "POWER_LOW"},
    15: {"key": "current_ma", "sensor": "INA219", "label": "Corriente", "unit": "mA", "scale": 10, "threshold": 2000.0, "alert_below": False, "event": "POWER_LOW"},
    16: {"key": "power_mw", "sensor": "INA219", "label": "Potencia", "unit": "mW", "scale": 1, "threshold": 24000.0, "alert_below": False, "event": "POWER_LOW"},
}

METRIC_IDS_BY_SENSOR_KEY: dict[tuple[str, str], int] = {
    (meta["sensor"], meta["key"]): mid for mid, meta in METRICS.items()
}
DEFAULT_METRIC_BY_SENSOR: dict[int, int] = {1: 1, 2: 6, 3: 9, 4: 14}


def resolve_metric_meta(sensor_id: int, metric_id: int) -> tuple[int, dict[str, Any]]:
    resolved_id = metric_id if metric_id in METRICS else DEFAULT_METRIC_BY_SENSOR.get(sensor_id, 1)
    return resolved_id, METRICS[resolved_id]


def scale_metric_value(metric_id: int, value: float) -> int:
    scale = METRICS[metric_id]["scale"]
    return max(-32768, min(32767, int(round(value * scale))))


def unscale_metric_value(sensor_id: int, metric_id: int, scaled: int) -> float:
    _, meta = resolve_metric_meta(sensor_id, metric_id)
    scale = meta["scale"]
    if scale == 1:
        return float(scaled)
    return round(scaled / scale, 3)


@dataclass(frozen=True)
class LoRaFrame:
    frame_type: int
    message_uid: str
    node: int
    sensor: int
    event: int
    sequence: int
    timestamp: int
    value_scaled: int
    threshold_scaled: int
    battery_mv: int
    metric: int = 0


def _derive_keys(master_key: bytes) -> tuple[bytes, bytes]:
    enc_key = hmac.new(master_key, b"sentinel-lora-enc-v1", hashlib.sha256).digest()
    mac_key = hmac.new(master_key, b"sentinel-lora-mac-v1", hashlib.sha256).digest()
    return enc_key, mac_key


def _xor_keystream(enc_key: bytes, header: bytes, data: bytes) -> bytes:
    keystream = hmac.new(enc_key, header, hashlib.sha256).digest()[: len(data)]
    return bytes(a ^ b for a, b in zip(data, keystream))


def encode(frame: LoRaFrame, key: bytes) -> bytes:
    header = HEADER_STRUCT.pack(
        MAGIC,
        VERSION,
        frame.frame_type,
        uuid.UUID(frame.message_uid).bytes,
    )
    plaintext = PAYLOAD_STRUCT.pack(
        frame.node,
        frame.sensor,
        frame.event,
        frame.metric & 0xFF,
        frame.sequence,
        frame.timestamp,
        frame.value_scaled,
        frame.threshold_scaled,
        frame.battery_mv,
    )
    enc_key, mac_key = _derive_keys(key)
    ciphertext = _xor_keystream(enc_key, header, plaintext)
    body = header + ciphertext
    tag = hmac.new(mac_key, body, hashlib.sha256).digest()[:AUTH_BYTES]
    packet = body + tag
    if len(packet) > MAX_FRAME_BYTES:
        raise ValueError("La trama supera el límite conservador de 64 bytes")
    return packet


def decode(packet: bytes, key: bytes) -> LoRaFrame:
    if len(packet) != TOTAL_FRAME_BYTES:
        raise ValueError("Tamaño de trama inválido")
    body, received_tag = packet[:-AUTH_BYTES], packet[-AUTH_BYTES:]
    enc_key, mac_key = _derive_keys(key)
    expected_tag = hmac.new(mac_key, body, hashlib.sha256).digest()[:AUTH_BYTES]
    if not hmac.compare_digest(received_tag, expected_tag):
        raise ValueError("Autenticación HMAC inválida")

    header = body[: HEADER_STRUCT.size]
    ciphertext = body[HEADER_STRUCT.size :]
    magic, version, kind, uid_bytes = HEADER_STRUCT.unpack(header)
    if magic != MAGIC or version != VERSION:
        raise ValueError("Protocolo LoRa no compatible")

    plaintext = _xor_keystream(enc_key, header, ciphertext)
    node, sensor, event, metric, seq, stamp, value, limit, battery = PAYLOAD_STRUCT.unpack(plaintext)
    return LoRaFrame(
        kind, str(uuid.UUID(bytes=uid_bytes)), node, sensor, event, seq, stamp, value, limit, battery, metric
    )


def acknowledgment(original: LoRaFrame, kind: int) -> LoRaFrame:
    return LoRaFrame(
        kind,
        original.message_uid,
        original.node,
        original.sensor,
        original.event,
        original.sequence,
        int(time.time()),
        original.value_scaled,
        original.threshold_scaled,
        original.battery_mv,
        original.metric,
    )
