import json
import logging
import sqlite3
from typing import Any

from app.core.tiempo import now_utc
from app.datos.db import Database
from app.datos.repositorios.sqlite_store import StorageWriteError

logger = logging.getLogger(__name__)


class LecturasRepo:
    """Tabla raw_reading: eventos originales, sin duplicar por event_id."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def save_readings(self, readings: list[dict[str, Any]]) -> int:
        inserted = 0
        with self._db.lock:
            try:
                for reading in readings:
                    cursor = self._db.con.execute(
                        """INSERT OR IGNORE INTO raw_reading
                        (event_id, node_id, sensor_id, sensor_type, generated_at,
                         payload_json, received_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (
                            reading["event_id"], reading["node_id"],
                            reading["sensor_id"], reading["sensor_type"],
                            reading["generated_at"],
                            json.dumps(reading, ensure_ascii=False), now_utc(),
                        ),
                    )
                    inserted += int(cursor.rowcount == 1)
                self._db.con.commit()
            except (KeyError, sqlite3.Error, OSError) as exc:
                try:
                    self._db.con.rollback()
                except sqlite3.Error:
                    pass
                logger.error("Error escribiendo lecturas en SQLite local; rollback aplicado: %s", exc)
                raise StorageWriteError(f"Local storage write failed in raw_reading: {exc}") from exc
        return inserted

    def count(self) -> int:
        with self._db.lock:
            return self._db.con.execute("SELECT COUNT(*) FROM raw_reading").fetchone()[0]

    def sensores_del_nodo(self, node_id: str) -> list[dict[str, str]]:
        """Sensores distintos que ya enviaron al menos una lectura para este nodo."""
        with self._db.lock:
            filas = self._db.con.execute(
                """SELECT r.sensor_id, r.sensor_type, r.payload_json
                FROM raw_reading r
                INNER JOIN (
                    SELECT sensor_id, MAX(rowid) AS ultimo
                    FROM raw_reading
                    WHERE node_id = ?
                    GROUP BY sensor_id
                ) u ON r.rowid = u.ultimo
                ORDER BY r.sensor_id""",
                (node_id,),
            ).fetchall()
        resultado: list[dict[str, str]] = []
        for sensor_id, sensor_type, payload_json in filas:
            modelo = ""
            try:
                datos = json.loads(payload_json)
                if isinstance(datos, dict):
                    modelo = str(datos.get("sensor_model") or "").strip()
            except ValueError:
                pass
            resultado.append({
                "code": sensor_id,
                "sensor_type": sensor_type,
                "sensor_model": modelo,
            })
        return resultado
