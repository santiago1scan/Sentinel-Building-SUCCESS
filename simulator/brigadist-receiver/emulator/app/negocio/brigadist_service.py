"""Servicio de negocio del receptor del brigadista (US24, US25, US26, NFR03).

Autentica y descifra tramas LoRa (ALERT y READING), descarta duplicados por
message_uid y (node, sequence), persiste en SQLite local y responde RADIO_ACK / HUMAN_ACK.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from app.core.lora_protocol import (
    ALERT,
    EVENT_NAMES,
    HUMAN_ACK,
    RADIO_ACK,
    READING,
    SENSOR_NAMES,
    acknowledgment,
    decode,
    encode,
)
from app.core.time_utils import utc_now
from app.datos.canales.lora_channel import LoRaReceiverChannel
from app.datos.canales.lora_serial import LoRaSerialChannel
from app.datos.repositorios.local_history import LocalHistory
from app.datos.repositorios.sqlite_repo import BrigadistSqliteRepo

ZONE_BY_NODE = {1: "ZONE-F1", 2: "ZONE-F2", 3: "ZONE-F3"}


class BrigadistService:
    """Autentica, persiste y confirma alertas y lecturas periódicas de 30 s."""

    def __init__(
        self,
        host: str,
        port: int,
        key: bytes,
        history: Path,
        *,
        db_path: Path | None = None,
        radio_mode: str = "udp",
        serial_device: str = "/dev/ttyUSB0",
        serial_baudrate: int = 115200,
    ) -> None:
        self.key = key
        self.radio_mode = radio_mode.strip().lower()
        self.history = LocalHistory(history)
        resolved_db = db_path or history.with_suffix(".db")
        self.repo = BrigadistSqliteRepo(resolved_db)
        self.alerts: dict[str, dict[str, Any]] = {}
        self.readings: dict[str, dict[str, Any]] = {}
        self.sources: dict[str, tuple[str, int]] = {}
        self.frames: dict[str, Any] = {}
        self.lock = threading.RLock()
        self.invalid_frames = 0
        self.duplicate_frames = 0

        if self.radio_mode == "serial":
            self.channel: Any = LoRaSerialChannel(serial_device, serial_baudrate, self._receive)
        elif self.radio_mode == "udp":
            self.channel = LoRaReceiverChannel(host, port, self._receive)
        else:
            raise ValueError(f"BRIGADIST_RADIO_MODE no soportado: {radio_mode}")

    def _receive(self, packet: bytes, source: tuple[str, int]) -> bytes | None:
        try:
            frame = decode(packet, self.key)
        except ValueError as exc:
            with self.lock:
                self.invalid_frames += 1
            self.repo.log_security_error(utc_now(), f"{source[0]}:{source[1]}", str(exc))
            return None

        if frame.frame_type not in (ALERT, READING):
            return None

        kind_label = "ALERT" if frame.frame_type == ALERT else "READING"
        record = {
            "message_uid": frame.message_uid,
            "frame_type": kind_label,
            "node": frame.node,
            "zone": ZONE_BY_NODE.get(frame.node, f"ZONE-F{frame.node}"),
            "sensor": SENSOR_NAMES.get(frame.sensor, "UNKNOWN"),
            "event": EVENT_NAMES.get(frame.event, "UNKNOWN"),
            "sequence": frame.sequence,
            "timestamp": frame.timestamp,
            "value_scaled": frame.value_scaled,
            "threshold_scaled": frame.threshold_scaled,
            "battery_mv": frame.battery_mv,
            "received_at": utc_now(),
            "radio_status": "RADIO_RECEIVED",
            "human_status": "WAITING" if frame.frame_type == ALERT else "N/A",
            "acknowledged_at": None,
        }

        with self.lock:
            inserted = self.repo.save_packet(record)
            if not inserted:
                self.duplicate_frames += 1
                # Si llega repetida una alerta ya conocida, devolvemos RADIO_ACK sin duplicar registro.
                return encode(acknowledgment(frame, RADIO_ACK), self.key)

            if frame.frame_type == ALERT:
                self.alerts[frame.message_uid] = record
                self.sources[frame.message_uid] = source
                self.frames[frame.message_uid] = frame
                self._persist()
            else:
                self.readings[frame.message_uid] = record

        return encode(acknowledgment(frame, RADIO_ACK), self.key)

    def acknowledge(self, uid: str) -> bool:
        with self.lock:
            if uid not in self.alerts:
                return False
            now = utc_now()
            self.alerts[uid]["human_status"] = "HUMAN_ACKNOWLEDGED"
            self.alerts[uid]["acknowledged_at"] = now
            self.repo.mark_human_ack(uid, now)
            packet = encode(acknowledgment(self.frames[uid], HUMAN_ACK), self.key)
            self.channel.send(packet, self.sources[uid])
            self._persist()
            return True

    def snapshot(self) -> list[dict[str, Any]]:
        return self.repo.list_by_type("ALERT", limit=100)

    def readings_snapshot(self) -> list[dict[str, Any]]:
        return self.repo.list_by_type("READING", limit=200)

    def status(self) -> dict[str, Any]:
        counts = self.repo.counts()
        return {
            "status": "ok",
            "radio_mode": self.radio_mode,
            "alerts_count": counts["alerts"],
            "readings_count": counts["readings"],
            "invalid_frames": counts["invalid_frames"],
            "duplicate_frames": self.duplicate_frames,
        }

    def _persist(self) -> None:
        self.history.save(self.snapshot())

    def close(self) -> None:
        self.channel.close()
        self.repo.close()
