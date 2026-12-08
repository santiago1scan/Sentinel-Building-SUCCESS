"""Conexión SQLite y esquema. Mismo esquema que bridge_service.py para poder
reutilizar un bridge_local.db existente sin migrar datos."""

import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_reading (
    event_id TEXT PRIMARY KEY,
    node_id TEXT NOT NULL,
    sensor_id TEXT NOT NULL,
    sensor_type TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    received_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_raw_reading_time
    ON raw_reading(generated_at);
CREATE TABLE IF NOT EXISTS aggregate_outbox (
    message_uid TEXT PRIMARY KEY,
    generated_at TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    last_attempt_at TEXT,
    next_retry_at TEXT,
    sent_at TEXT,
    response TEXT
);
CREATE TABLE IF NOT EXISTS bridge_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    logged_at TEXT NOT NULL,
    level TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS node_registration (
    node_code TEXT PRIMARY KEY,
    registration_id TEXT NOT NULL,
    poll_secret TEXT NOT NULL,
    name TEXT NOT NULL,
    building_id INTEGER NOT NULL,
    zone_id INTEGER NOT NULL,
    status TEXT NOT NULL,
    detail TEXT,
    requested_at TEXT NOT NULL,
    expires_at TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS node_credential (
    node_code TEXT PRIMARY KEY,
    node_id INTEGER,
    token TEXT NOT NULL,
    obtained_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS node_floorplan (
    node_code TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    content_type TEXT NOT NULL,
    image_blob BLOB NOT NULL,
    width INTEGER,
    height INTEGER,
    grid_cols INTEGER NOT NULL DEFAULT 20,
    grid_rows INTEGER NOT NULL DEFAULT 12,
    zone_x INTEGER NOT NULL DEFAULT 0,
    zone_y INTEGER NOT NULL DEFAULT 0,
    zone_w INTEGER NOT NULL DEFAULT 0,
    zone_h INTEGER NOT NULL DEFAULT 0,
    grid_cells_json TEXT NOT NULL DEFAULT '[]',
    other_zones_json TEXT NOT NULL DEFAULT '[]',
    zone_id INTEGER,
    zone_name TEXT,
    floor_name TEXT,
    image_hash TEXT,
    updated_at TEXT NOT NULL,
    floor_id INTEGER,
    synced INTEGER NOT NULL DEFAULT 0,
    synced_at TEXT,
    sync_error TEXT,
    schematic_w INTEGER NOT NULL DEFAULT 32,
    schematic_h INTEGER NOT NULL DEFAULT 24,
    schematic_blob BLOB
);
"""


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(path, check_same_thread=False)
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA synchronous=FULL")
        self.con.execute("PRAGMA busy_timeout=5000")
        self.con.executescript(SCHEMA)
        self._migrar_floorplan()
        self._migrar_outbox()
        self.con.commit()
        self.lock = threading.Lock()

    def _migrar_outbox(self) -> None:
        cols = {
            row[1]
            for row in self.con.execute("PRAGMA table_info(aggregate_outbox)").fetchall()
        }
        if "next_retry_at" not in cols:
            self.con.execute("ALTER TABLE aggregate_outbox ADD COLUMN next_retry_at TEXT")

    def _migrar_floorplan(self) -> None:
        cols = {
            row[1]
            for row in self.con.execute("PRAGMA table_info(node_floorplan)").fetchall()
        }
        for nombre, tipo in (
            ("floor_id", "INTEGER"),
            ("synced", "INTEGER NOT NULL DEFAULT 0"),
            ("synced_at", "TEXT"),
            ("sync_error", "TEXT"),
            ("schematic_w", "INTEGER NOT NULL DEFAULT 32"),
            ("schematic_h", "INTEGER NOT NULL DEFAULT 24"),
            ("schematic_blob", "BLOB"),
            ("grid_cells_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("other_zones_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("zone_id", "INTEGER"),
            ("zone_name", "TEXT"),
            ("floor_name", "TEXT"),
            ("image_hash", "TEXT"),
        ):
            if nombre not in cols:
                self.con.execute(f"ALTER TABLE node_floorplan ADD COLUMN {nombre} {tipo}")

    def close(self) -> None:
        self.con.close()
