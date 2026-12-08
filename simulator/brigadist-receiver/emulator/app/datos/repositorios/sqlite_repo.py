"""Repositorio SQLite local del monolito receptor del brigadista (US26 / NFR03)."""

from __future__ import annotations

import logging
import sqlite3
import threading
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class BrigadistSqliteRepo:
    """Persiste alertas, lecturas periódicas de 30 s y errores de integridad."""

    def __init__(self, path: Path, *, max_packets: int | None = None) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.max_packets = max_packets
        self.storage_warnings = 0
        self.evicted_readings = 0
        self.last_evicted_uid: str | None = None
        self.last_rejection_reason: str | None = None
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

            CREATE TABLE IF NOT EXISTS node_maps (
                node INTEGER PRIMARY KEY,
                floor_id INTEGER NOT NULL DEFAULT 0,
                grid_cols INTEGER NOT NULL DEFAULT 6,
                grid_rows INTEGER NOT NULL DEFAULT 4,
                zone_x INTEGER NOT NULL DEFAULT 0,
                zone_y INTEGER NOT NULL DEFAULT 0,
                zone_w INTEGER NOT NULL DEFAULT 2,
                zone_h INTEGER NOT NULL DEFAULT 2,
                map_w INTEGER NOT NULL DEFAULT 32,
                map_h INTEGER NOT NULL DEFAULT 24,
                total_chunks INTEGER NOT NULL DEFAULT 6,
                chunks_mask INTEGER NOT NULL DEFAULT 0,
                bitmap_blob BLOB NOT NULL,
                updated_at TEXT NOT NULL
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
            self.last_evicted_uid = None
            self.last_rejection_reason = None
            if self.is_duplicate(record["message_uid"], record["node"], record["sequence"]):
                self.last_rejection_reason = "duplicate"
                return False

            if self.max_packets is not None and self.max_packets > 0:
                total = self._con.execute("SELECT COUNT(*) FROM lora_packets").fetchone()[0]
                while total >= self.max_packets:
                    oldest = self._con.execute(
                        "SELECT message_uid FROM lora_packets WHERE frame_type = 'READING' "
                        "ORDER BY rowid ASC LIMIT 1"
                    ).fetchone()
                    if oldest is not None:
                        evicted_uid = oldest["message_uid"]
                        self._con.execute(
                            "DELETE FROM lora_packets WHERE message_uid = ?",
                            (evicted_uid,),
                        )
                        total -= 1
                        self.evicted_readings += 1
                        self.storage_warnings += 1
                        self.last_evicted_uid = evicted_uid
                        logger.warning(
                            "Receiver memory full (%d/%d): discarded oldest normal reading %s, alerts preserved",
                            total + 1,
                            self.max_packets,
                            evicted_uid,
                        )
                    else:
                        self.storage_warnings += 1
                        if record["frame_type"] != "ALERT":
                            self.last_rejection_reason = "memory_full_alerts_only"
                            logger.warning(
                                "Receiver memory full of alerts (%d/%d): discarded incoming normal reading %s",
                                total,
                                self.max_packets,
                                record["message_uid"],
                            )
                            return False
                        logger.warning(
                            "Receiver memory full of alerts (%d/%d): preserving alerts and storing critical alert %s",
                            total,
                            self.max_packets,
                            record["message_uid"],
                        )
                        break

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

    def save_map_meta(self, meta: dict[str, Any], updated_at: str) -> None:
        map_w = max(1, int(meta.get("map_w") or 32))
        map_h = max(1, int(meta.get("map_h") or 24))
        total_bytes = (map_w * map_h + 7) // 8
        with self._lock:
            existing = self._con.execute(
                "SELECT bitmap_blob, map_w, map_h, chunks_mask FROM node_maps WHERE node = ?",
                (int(meta["node"]),),
            ).fetchone()
            if existing and int(existing["map_w"]) == map_w and int(existing["map_h"]) == map_h:
                bitmap = bytes(existing["bitmap_blob"])
                chunks_mask = int(existing["chunks_mask"])
            else:
                bitmap = bytes(total_bytes)
                chunks_mask = 0
            self._con.execute(
                """
                INSERT INTO node_maps (
                    node, floor_id, grid_cols, grid_rows, zone_x, zone_y, zone_w, zone_h,
                    map_w, map_h, total_chunks, chunks_mask, bitmap_blob, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(node) DO UPDATE SET
                    floor_id = excluded.floor_id,
                    grid_cols = excluded.grid_cols,
                    grid_rows = excluded.grid_rows,
                    zone_x = excluded.zone_x,
                    zone_y = excluded.zone_y,
                    zone_w = excluded.zone_w,
                    zone_h = excluded.zone_h,
                    map_w = excluded.map_w,
                    map_h = excluded.map_h,
                    total_chunks = excluded.total_chunks,
                    chunks_mask = excluded.chunks_mask,
                    bitmap_blob = excluded.bitmap_blob,
                    updated_at = excluded.updated_at
                """,
                (
                    int(meta["node"]),
                    int(meta.get("floor_id") or 0),
                    int(meta.get("grid_cols") or 6),
                    int(meta.get("grid_rows") or 4),
                    int(meta.get("zone_x") or 0),
                    int(meta.get("zone_y") or 0),
                    int(meta.get("zone_w") or 2),
                    int(meta.get("zone_h") or 2),
                    map_w,
                    map_h,
                    int(meta.get("total_chunks") or 6),
                    chunks_mask,
                    bitmap,
                    updated_at,
                ),
            )
            self._con.commit()

    def save_map_chunk(self, node: int, chunk_index: int, data: bytes, updated_at: str) -> None:
        with self._lock:
            row = self._con.execute(
                "SELECT map_w, map_h, total_chunks, chunks_mask, bitmap_blob FROM node_maps WHERE node = ?",
                (node,),
            ).fetchone()
            if row is None:
                map_w, map_h, total_chunks = 32, 24, 6
                total_bytes = (map_w * map_h + 7) // 8
                bitmap = bytearray(total_bytes)
                chunks_mask = 0
                self._con.execute(
                    """
                    INSERT INTO node_maps (
                        node, floor_id, grid_cols, grid_rows, zone_x, zone_y, zone_w, zone_h,
                        map_w, map_h, total_chunks, chunks_mask, bitmap_blob, updated_at
                    ) VALUES (?, 0, 6, 4, 0, 0, 2, 2, ?, ?, ?, 0, ?, ?)
                    """,
                    (node, map_w, map_h, total_chunks, bytes(bitmap), updated_at),
                )
            else:
                map_w, map_h = int(row["map_w"]), int(row["map_h"])
                total_bytes = (map_w * map_h + 7) // 8
                bitmap = bytearray(bytes(row["bitmap_blob"]).ljust(total_bytes, b"\x00")[:total_bytes])
                chunks_mask = int(row["chunks_mask"])

            offset = chunk_index * 16
            if 0 <= offset < len(bitmap):
                end = min(len(bitmap), offset + len(data))
                bitmap[offset:end] = data[: end - offset]
                chunks_mask |= 1 << chunk_index
                self._con.execute(
                    "UPDATE node_maps SET chunks_mask = ?, bitmap_blob = ?, updated_at = ? WHERE node = ?",
                    (chunks_mask, bytes(bitmap), updated_at, node),
                )
            self._con.commit()

    def get_node_map(self, node: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._con.execute(
                "SELECT * FROM node_maps WHERE node = ?",
                (node,),
            ).fetchone()
            return dict(row) if row is not None else None

    def close(self) -> None:
        with self._lock:
            self._con.close()
