import json
from typing import Any

from app.core.tiempo import now_utc
from app.datos.db import Database


class OutboxRepo:
    """Tabla aggregate_outbox: mensajes agregados pendientes o ya entregados."""

    def __init__(self, db: Database, max_pending: int | None = None) -> None:
        self._db = db
        self._max_pending = max_pending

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

    def pending(self, limit: int = 50) -> list[tuple[str, str, int]]:
        with self._db.lock:
            return self._db.con.execute(
                """SELECT message_uid, payload_json, attempts
                FROM aggregate_outbox WHERE status='pending'
                ORDER BY generated_at LIMIT ?""", (limit,)
            ).fetchall()

    def mark_sent(self, uid: str, status: str, response: str) -> None:
        with self._db.lock:
            self._db.con.execute(
                """UPDATE aggregate_outbox
                SET status=?, attempts=attempts+1, last_attempt_at=?,
                    sent_at=?, response=? WHERE message_uid=?""",
                (status, now_utc(), now_utc(), response, uid),
            )
            self._db.con.commit()

    def mark_attempt(self, uid: str, response: str) -> None:
        with self._db.lock:
            self._db.con.execute(
                """UPDATE aggregate_outbox SET attempts=attempts+1,
                last_attempt_at=?, response=? WHERE message_uid=?""",
                (now_utc(), response, uid),
            )
            self._db.con.commit()

    def counts(self) -> dict[str, int]:
        with self._db.lock:
            pending = self._db.con.execute(
                "SELECT COUNT(*) FROM aggregate_outbox WHERE status='pending'"
            ).fetchone()[0]
            sent = self._db.con.execute(
                "SELECT COUNT(*) FROM aggregate_outbox WHERE status <> 'pending'"
            ).fetchone()[0]
        return {"pending": pending, "sent": sent}
