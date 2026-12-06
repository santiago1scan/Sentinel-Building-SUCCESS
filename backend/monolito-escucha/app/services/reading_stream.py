"""Stream de lecturas en vivo (Server-Sent Events) por nodo.

Complementa el stream de alertas: cuando un guardia observa un nodo (en especial durante
un incidente), recibe cada lectura recién confirmada en base de datos con su `measured_at`
exacto para graficar el flujo continuo sin recargar la página.
"""
import asyncio
import json
from collections import defaultdict
from collections.abc import AsyncIterator
from typing import Any

KEEPALIVE_SECONDS = 15
QUEUE_SIZE = 512
_CLOSE = object()


class ReadingBroadcaster:
    def __init__(self) -> None:
        self._by_node: dict[int, set[asyncio.Queue]] = defaultdict(set)

    def subscriber_count(self, node_id: int | None = None) -> int:
        if node_id is not None:
            return len(self._by_node.get(node_id, ()))
        return sum(len(qs) for qs in self._by_node.values())

    def subscribe(self, node_id: int) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=QUEUE_SIZE)
        self._by_node[node_id].add(queue)
        return queue

    def unsubscribe(self, node_id: int, queue: asyncio.Queue) -> None:
        qs = self._by_node.get(node_id)
        if not qs:
            return
        qs.discard(queue)
        if not qs:
            self._by_node.pop(node_id, None)

    def publish(self, node_id: int, data: dict[str, Any]) -> None:
        qs = self._by_node.get(node_id)
        if not qs:
            return
        for queue in list(qs):
            try:
                queue.put_nowait(("reading", data))
            except asyncio.QueueFull:
                qs.discard(queue)
                _drain_and_close(queue)


def _drain_and_close(queue: asyncio.Queue) -> None:
    while True:
        try:
            queue.get_nowait()
        except asyncio.QueueEmpty:
            break
    queue.put_nowait(_CLOSE)


def format_sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n"


async def reading_event_stream(
    broadcaster: ReadingBroadcaster,
    node_id: int,
    keepalive_seconds: float = KEEPALIVE_SECONDS,
) -> AsyncIterator[str]:
    """Emite `reading_ready` al conectar y luego cada `reading` confirmada para `node_id`."""
    queue = broadcaster.subscribe(node_id)
    try:
        yield format_sse("reading_ready", {"node_id": node_id})
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=keepalive_seconds)
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
                continue
            if item is _CLOSE:
                return
            event, data = item
            yield format_sse(event, data)
    finally:
        broadcaster.unsubscribe(node_id, queue)


reading_broadcaster = ReadingBroadcaster()
