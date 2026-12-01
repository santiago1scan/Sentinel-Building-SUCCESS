"""Contrato binario LoRa v1 (46 bytes) con cifrado autenticado (Encrypt-then-MAC).

- Header (20 bytes, AAD): magic 'SB' (2), version (1), frame_type (1), message_uid UUID (16).
- Payload cifrado (18 bytes): node (1), sensor (1), event (1), reserved (1),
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
        0,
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
    node, sensor, event, _, seq, stamp, value, limit, battery = PAYLOAD_STRUCT.unpack(plaintext)
    return LoRaFrame(
        kind, str(uuid.UUID(bytes=uid_bytes)), node, sensor, event, seq, stamp, value, limit, battery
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
    )
