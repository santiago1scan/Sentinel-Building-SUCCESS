"""Repositorio SQLite local del monolito receptor del brigadista (US26 / NFR03)."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any


class BrigadistSqliteRepo:
    """Persiste alertas, lecturas periódicas de 30 s y errores de integridad."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self._con = sqlite3.connect(path, check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA journal_mode=WAL")
        self._con.execute("PRAGMA busy_timeout=5000")
        self._con.executescript(
            """
            CREATE TABLE IF NOT EXISTS lora_packets (
                message_uid TEXT PRIMARY KEY,
                frame_type TEXT NOT NULL,
                node INTEGER NOT NULL,
                zone TEXT NOT NULL,
                sensor TEXT NOT NULL,
                event TEXT NOT NULL,
                sequence INTEGER NOT NULL,
                timestamp INTEGER NOT NULL,
                value_scaled INTEGER NOT NULL,
                threshold_scaled INTEGER NOT NULL,
                battery_mv INTEGER NOT NULL,
                received_at TEXT NOT NULL,
                radio_status TEXT NOT NULL,
                human_status TEXT NOT NULL,
                acknowledged_at TEXT,
                rssi_dbm REAL,
                snr_db REAL,
                metric_id INTEGER DEFAULT 0,
                metric_key TEXT,
                metric_label TEXT,
                unit TEXT,
                value_real REAL,
                threshold_real REAL
            );
            CREATE INDEX IF NOT EXISTS idx_lora_node_seq
                ON lora_packets(node, sequence);
            CREATE INDEX IF NOT EXISTS idx_lora_type_time
                ON lora_packets(frame_type, received_at DESC);

            CREATE TABLE IF NOT EXISTS security_errors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                received_at TEXT NOT NULL,
                source TEXT NOT NULL,
                reason TEXT NOT NULL
            );
            """
        )
        self._ensure_signal_columns()
        self._con.commit()

    def _ensure_signal_columns(self) -> None:
        cols = {
            row["name"]
            for row in self._con.execute("PRAGMA table_info(lora_packets)").fetchall()
        }
        migrations = [
            ("rssi_dbm", "REAL"),
            ("snr_db", "REAL"),
            ("metric_id", "INTEGER DEFAULT 0"),
            ("metric_key", "TEXT"),
            ("metric_label", "TEXT"),
            ("unit", "TEXT"),
            ("value_real", "REAL"),
            ("threshold_real", "REAL"),
        ]
        for col_name, col_type in migrations:
            if col_name not in cols:
                self._con.execute(f"ALTER TABLE lora_packets ADD COLUMN {col_name} {col_type}")

    def is_duplicate(self, message_uid: str, node: int, sequence: int) -> bool:
        with self._lock:
            row = self._con.execute(
                "SELECT 1 FROM lora_packets WHERE message_uid = ? OR (node = ? AND sequence = ?) LIMIT 1",
                (message_uid, node, sequence),
            ).fetchone()
            return row is not None

    def save_packet(self, record: dict[str, Any]) -> bool:
        with self._lock:
            if self.is_duplicate(record["message_uid"], record["node"], record["sequence"]):
                return False
            self._con.execute(
                """
                INSERT INTO lora_packets (
                    message_uid, frame_type, node, zone, sensor, event, sequence,
                    timestamp, value_scaled, threshold_scaled, battery_mv,
                    received_at, radio_status, human_status, acknowledged_at,
                    rssi_dbm, snr_db, metric_id, metric_key, metric_label,
                    unit, value_real, threshold_real
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["message_uid"],
                    record["frame_type"],
                    record["node"],
                    record["zone"],
                    record["sensor"],
                    record["event"],
                    record["sequence"],
                    record["timestamp"],
                    record["value_scaled"],
                    record["threshold_scaled"],
                    record["battery_mv"],
                    record["received_at"],
                    record["radio_status"],
                    record["human_status"],
                    record.get("acknowledged_at"),
                    record.get("rssi_dbm"),
                    record.get("snr_db"),
                    record.get("metric_id", 0),
                    record.get("metric_key"),
                    record.get("metric_label"),
                    record.get("unit"),
                    record.get("value_real"),
                    record.get("threshold_real"),
                ),
            )
            self._con.commit()
            return True

    def mark_human_ack(self, message_uid: str, acknowledged_at: str) -> bool:
        with self._lock:
            cur = self._con.execute(
                "UPDATE lora_packets SET human_status = 'HUMAN_ACKNOWLEDGED', acknowledged_at = ? "
                "WHERE message_uid = ?",
                (acknowledged_at, message_uid),
            )
            self._con.commit()
            return cur.rowcount > 0

    def list_by_type(self, frame_type: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._con.execute(
                "SELECT * FROM lora_packets WHERE frame_type = ? ORDER BY received_at DESC LIMIT ?",
                (frame_type, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_recent_packets(self, limit: int = 500) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._con.execute(
                "SELECT * FROM lora_packets ORDER BY rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_node_packets(self, node: int, limit: int = 300) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._con.execute(
                "SELECT * FROM lora_packets WHERE node = ? ORDER BY rowid DESC LIMIT ?",
                (node, limit),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]

    def log_security_error(self, received_at: str, source: str, reason: str) -> None:
        with self._lock:
            self._con.execute(
                "INSERT INTO security_errors (received_at, source, reason) VALUES (?, ?, ?)",
                (received_at, source, reason),
            )
            self._con.commit()

    def counts(self) -> dict[str, int]:
        with self._lock:
            alerts = self._con.execute(
                "SELECT COUNT(*) FROM lora_packets WHERE frame_type = 'ALERT'"
            ).fetchone()[0]
            readings = self._con.execute(
                "SELECT COUNT(*) FROM lora_packets WHERE frame_type = 'READING'"
            ).fetchone()[0]
            invalid = self._con.execute("SELECT COUNT(*) FROM security_errors").fetchone()[0]
            return {"alerts": alerts, "readings": readings, "invalid_frames": invalid}

    def close(self) -> None:
        with self._lock:
            self._con.close()
