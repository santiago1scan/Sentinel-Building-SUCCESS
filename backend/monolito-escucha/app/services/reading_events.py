"""Publica al stream SSE de lecturas cada `Reading` nueva cuando la transacción confirma.

Usa los mismos hooks de SQLAlchemy que `alert_events.py`:
- before_flush / after_flush: captura las `Reading` recién insertadas (ya con `reading_id`).
- after_commit: publica solo si la transacción confirmó y si hay clientes escuchando ese nodo.
- after_rollback: descarta lo anotado.
"""
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models.reading import Reading
from app.services.reading_stream import reading_broadcaster

_PENDING = "reading_stream_pending"
_READY = "reading_stream_ready"


def reading_payload(reading: Reading) -> dict:
    return {
        "reading_id": reading.reading_id,
        "sensor_id": reading.sensor_id,
        "receiving_node_id": reading.receiving_node_id,
        "metric_id": reading.metric_id,
        "aggregation": reading.aggregation,
        "measured_at": reading.measured_at.isoformat(),
        "measured_value": float(reading.measured_value),
    }


def _before_flush(session, flush_context, instances) -> None:
    if reading_broadcaster.subscriber_count() == 0:
        return
    pending = session.info.setdefault(_PENDING, [])
    for obj in session.new:
        if isinstance(obj, Reading):
            pending.append(obj)


def _after_flush(session, flush_context) -> None:
    pending = session.info.pop(_PENDING, [])
    if not pending:
        return
    ready = session.info.setdefault(_READY, [])
    for obj in pending:
        ready.append(reading_payload(obj))


def _after_commit(session) -> None:
    for data in session.info.pop(_READY, []):
        node_id = data.get("receiving_node_id")
        if node_id is not None:
            reading_broadcaster.publish(node_id, data)


def _after_rollback(session) -> None:
    session.info.pop(_PENDING, None)
    session.info.pop(_READY, None)


def register_reading_event_listeners() -> None:
    """Engancha los eventos de lectura a todas las sesiones. Es idempotente."""
    for name, fn in (
        ("before_flush", _before_flush),
        ("after_flush", _after_flush),
        ("after_commit", _after_commit),
        ("after_rollback", _after_rollback),
    ):
        if not event.contains(Session, name, fn):
            event.listen(Session, name, fn)
