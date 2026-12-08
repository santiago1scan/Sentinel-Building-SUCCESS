import json
import logging
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.tiempo import now_utc
from app.datos.db import Database
from app.datos.repositorios.sqlite_store import StorageWriteError

logger = logging.getLogger(__name__)


class OutboxRepo:
    """Tabla aggregate_outbox: mensajes agregados pendientes o ya entregados."""

    def __init__(
        self,
        db: Database,
        max_pending: int | None = None,
        *,
        base_backoff_s: float = 2.0,
        max_backoff_s: float = 60.0,
    ) -> None:
        self._db = db
        self._max_pending = max_pending
        self._base_backoff_s = base_backoff_s
        self._max_backoff_s = max_backoff_s

    @staticmethod
    def _es_alerta(aggregate: dict[str, Any]) -> bool:
        return (
            aggregate.get("message_type") == "out_of_range"
            or aggregate.get("priority") in {"high", "critical"}
        )

    def _liberar_normal_mas_antigua(self) -> bool:
        row = self._db.con.execute(
            """SELECT message_uid FROM aggregate_outbox
               WHERE status='pending'
                 AND COALESCE(json_extract(payload_json, '$.priority'), 'normal') = 'normal'
                 AND COALESCE(json_extract(payload_json, '$.message_type'), '') <> 'out_of_range'
               ORDER BY generated_at ASC LIMIT 1"""
        ).fetchone()
        if row is None:
            return False
        self._db.con.execute("DELETE FROM aggregate_outbox WHERE message_uid=?", (row[0],))
        return True

    def save_aggregate(self, aggregate: dict[str, Any]) -> bool:
        with self._db.lock:
            try:
                if self._max_pending is not None:
                    pendientes = self._db.con.execute(
                        "SELECT COUNT(*) FROM aggregate_outbox WHERE status='pending'"
                    ).fetchone()[0]
                    while pendientes >= self._max_pending:
                        if not self._liberar_normal_mas_antigua():
                            # Solo quedan alertas pendientes: las alertas nunca se borran por una lectura normal.
                            if not self._es_alerta(aggregate):
                                return False
                            break
                        pendientes -= 1
                self._db.con.execute(
                    """INSERT OR IGNORE INTO aggregate_outbox
                    (message_uid, generated_at, payload_json)
                    VALUES (?, ?, ?)""",
                    (
                        aggregate["message_uid"], aggregate["generated_at"],
                        json.dumps(aggregate, ensure_ascii=False),
                    ),
                )
                self._db.con.commit()
                return True
            except (KeyError, sqlite3.Error, OSError) as exc:
                try:
                    self._db.con.rollback()
                except sqlite3.Error:
                    pass
                logger.error("Error escribiendo lote en aggregate_outbox; rollback aplicado: %s", exc)
                raise StorageWriteError(f"Local storage write failed in aggregate_outbox: {exc}") from exc

    def pending(
        self,
        limit: int = 50,
        *,
        include_delayed: bool = False,
        now: str | None = None,
    ) -> list[tuple[str, str, int]]:
        with self._db.lock:
            if include_delayed:
                return self._db.con.execute(
                    """SELECT message_uid, payload_json, attempts
                    FROM aggregate_outbox WHERE status='pending'
                    ORDER BY generated_at ASC LIMIT ?""",
                    (limit,),
                ).fetchall()
            ref_now = now or now_utc()
            return self._db.con.execute(
                """SELECT message_uid, payload_json, attempts
                FROM aggregate_outbox
                WHERE status='pending'
                  AND (next_retry_at IS NULL OR next_retry_at <= ?)
                ORDER BY generated_at ASC LIMIT ?""",
                (ref_now, limit),
            ).fetchall()

    def mark_sent(self, uid: str, status: str, response: str) -> None:
        with self._db.lock:
            self._db.con.execute(
                """UPDATE aggregate_outbox
                SET status=?, attempts=attempts+1, last_attempt_at=?,
                    next_retry_at=NULL, sent_at=?, response=? WHERE message_uid=?""",
                (status, now_utc(), now_utc(), response, uid),
            )
            self._db.con.commit()

    def mark_attempt(self, uid: str, response: str, *, now_dt: datetime | None = None) -> float:
        with self._db.lock:
            row = self._db.con.execute(
                "SELECT attempts FROM aggregate_outbox WHERE message_uid=?",
                (uid,),
            ).fetchone()
            prev_attempts = int(row[0]) if row is not None else 0
            delay = min(self._base_backoff_s * (2 ** prev_attempts), self._max_backoff_s)
            current = now_dt or datetime.now(timezone.utc)
            next_retry = (current + timedelta(seconds=delay)).isoformat()
            self._db.con.execute(
                """UPDATE aggregate_outbox
                SET attempts=attempts+1, last_attempt_at=?, next_retry_at=?, response=?
                WHERE message_uid=?""",
                (current.isoformat(), next_retry, response, uid),
            )
            self._db.con.commit()
            return delay

    def counts(self) -> dict[str, int]:
        with self._db.lock:
            pending = self._db.con.execute(
                "SELECT COUNT(*) FROM aggregate_outbox WHERE status='pending'"
            ).fetchone()[0]
            sent = self._db.con.execute(
                "SELECT COUNT(*) FROM aggregate_outbox WHERE status <> 'pending'"
            ).fetchone()[0]
        return {"pending": pending, "sent": sent}
