"""Servicio de malla LoRa entre nodos vecinos (descubrimiento, autenticación y relay).

Opera como un servicio independiente del LoRa del brigadista (`BridgeRadio`).
Cubre:
  - US14 (SCRUM-20): descubrimiento de vecinos con salida al backend al perder Wi-Fi,
    enrutamiento multi-hop (TTL + lista visited anti-bucles) y reintento periódico.
  - US19 (SCRUM-56): verificación de identidad de vecinos (handshake con nonce + HMAC)
    y rechazo de nodos rogue o inyección no autenticada antes de reenviar datos.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

from app.core.catalog import NODES
from app.core.time_utils import utc_now
from app.datos.canales.lora_mesh import (
    DISCOVER,
    DISCOVER_REPLY,
    RELAY_ACK,
    RELAY_DATA,
    VirtualLoRaMeshChannel,
)


@dataclass
class NeighborInfo:
    node_code: str
    address: tuple[str, int]
    network_up: bool
    rssi_dbm: float
    verified: bool
    last_seen: str
    hops: int | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["address"] = f"{self.address[0]}:{self.address[1]}"
        return data


class ServicioMallaVecinos:
    """Gestiona descubrimiento autenticado de vecinos y reenvío multi-hop por malla LoRa."""

    def __init__(
        self,
        node_code: str,
        bind_host: str,
        bind_port: int,
        peers: list[tuple[str, int]],
        shared_key: bytes,
        is_network_up: Callable[[], bool],
        forward_to_backend: Callable[[dict[str, Any]], tuple[bool, str]],
        authorized_nodes: set[str] | frozenset[str] | None = None,
        discovery_timeout_s: float = 0.5,
        relay_timeout_s: float = 2.0,
        retry_interval_s: float = 10.0,
        max_hops: int = 3,
        loss_rate: float = 0.0,
        simulated_delay_ms: tuple[int, int] = (0, 0),
        on_security_event: Callable[[str, str], None] | None = None,
    ) -> None:
        self.node_code = node_code
        self.authorized_nodes = (
            frozenset(authorized_nodes) if authorized_nodes is not None else frozenset(NODES.keys())
        )
        self._is_network_up = is_network_up
        self._forward_to_backend = forward_to_backend
        self.discovery_timeout_s = discovery_timeout_s
        self.relay_timeout_s = relay_timeout_s
        self.retry_interval_s = retry_interval_s
        self.max_hops = max(1, int(max_hops))
        self._on_security_event = on_security_event

        self._lock = threading.RLock()
        self.neighbors: dict[str, NeighborInfo] = {}
        self.security_log: list[dict[str, Any]] = []
        self.seen_relay_uids: set[str] = set()
        self.last_discovery_at: float | None = None
        self.next_retry_at: float | None = None
        self.discovery_attempts = 0
        self.relayed_sent = 0
        self.relayed_received = 0
        self.relayed_forwarded = 0

        self._active_nonce: str | None = None
        self._active_exclude: frozenset[str] = frozenset()
        self._used_nonces: set[str] = set()
        self._round_candidates: dict[str, NeighborInfo] = {}
        self._neighbor_seen_mono: dict[str, float] = {}
        self._pending_acks: dict[str, tuple[threading.Event, dict[str, Any]]] = {}

        self._retry_stop = threading.Event()
        self._retry_thread: threading.Thread | None = None

        self.channel = VirtualLoRaMeshChannel(
            node_code=node_code,
            bind_host=bind_host,
            bind_port=bind_port,
            peers=peers,
            key=shared_key,
            on_message=self._handle_message,
            on_rejected=self._handle_rejected,
            loss_rate=loss_rate,
            simulated_delay_ms=simulated_delay_ms,
        )

    @property
    def listen_port(self) -> int:
        return self.channel.listen_port

    @property
    def online(self) -> bool:
        return self.channel.online

    @online.setter
    def online(self, value: bool) -> None:
        self.channel.online = value

    def _best_route_hops(self, exclude_nodes: set[str] | frozenset[str] = frozenset()) -> int | None:
        """Devuelve 0 si este nodo tiene red directa, o los saltos al mejor vecino con ruta."""
        if self._is_network_up():
            return 0
        with self._lock:
            routes = [
                info.hops + 1
                for code, info in self.neighbors.items()
                if code not in exclude_nodes
                and info.verified
                and info.hops is not None
                and info.hops + 1 < self.max_hops
            ]
        return min(routes) if routes else None

    def _record_security_rejection(self, reason: str, detail: str) -> None:
        entry = {
            "timestamp": utc_now(),
            "node_code": self.node_code,
            "reason": reason,
            "detail": detail,
        }
        with self._lock:
            self.security_log.append(entry)
        if self._on_security_event is not None:
            self._on_security_event(reason, detail)

    def _handle_rejected(
        self, parsed: dict[str, Any] | None, sender_addr: tuple[str, int], reason: str
    ) -> None:
        sender = parsed.get("sender_node", "unknown") if isinstance(parsed, dict) else "unknown"
        self._record_security_rejection(
            reason, f"from={sender_addr[0]}:{sender_addr[1]} claimed_node={sender}"
        )

    def _handle_message(
        self, message: dict[str, Any], sender_addr: tuple[str, int], rssi_dbm: float
    ) -> None:
        msg_type = message.get("type")
        sender_node = message.get("sender_node")

        if sender_node == self.node_code:
            return

        if not isinstance(sender_node, str) or sender_node not in self.authorized_nodes:
            self._record_security_rejection(
                "unauthorized_node",
                f"type={msg_type} sender={sender_node} from={sender_addr[0]}:{sender_addr[1]}",
            )
            return

        if msg_type == DISCOVER:
            self._on_discover(message, sender_addr)
        elif msg_type == DISCOVER_REPLY:
            self._on_discover_reply(message, sender_addr, rssi_dbm)
        elif msg_type == RELAY_DATA:
            # Se procesa en un hilo aparte para no bloquear la recepción de DISCOVER_REPLY / RELAY_ACK
            # si este nodo necesita hacer un salto adicional (multi-hop).
            threading.Thread(
                target=self._on_relay_data,
                args=(message, sender_addr),
                name=f"mesh-relay-{self.node_code.lower()}",
                daemon=True,
            ).start()
        elif msg_type == RELAY_ACK:
            self._on_relay_ack(message)

    def _on_discover(self, message: dict[str, Any], sender_addr: tuple[str, int]) -> None:
        nonce = message.get("nonce")
        if not isinstance(nonce, str) or not nonce:
            self._record_security_rejection("missing_nonce", f"discover from={message.get('sender_node')}")
            return
        exclude = frozenset(message.get("exclude_nodes") or ()) | {message["sender_node"]}
        direct_up = bool(self._is_network_up())
        hops = 0 if direct_up else self._best_route_hops(exclude_nodes=exclude)
        reply = {
            "type": DISCOVER_REPLY,
            "sender_node": self.node_code,
            "nonce": nonce,
            "network_up": direct_up,
            "hops": hops,
            "sent_at": utc_now(),
        }
        self.channel.send_to(sender_addr, reply)

    def _on_discover_reply(
        self, message: dict[str, Any], sender_addr: tuple[str, int], rssi_dbm: float
    ) -> None:
        sender_node = message["sender_node"]
        nonce = message.get("nonce")
        with self._lock:
            if (
                not isinstance(nonce, str)
                or self._active_nonce is None
                or nonce != self._active_nonce
                or nonce in self._used_nonces
            ):
                self._record_security_rejection(
                    "invalid_or_replayed_nonce",
                    f"reply from={sender_node} nonce={nonce}",
                )
                return

            direct_up = bool(message.get("network_up", False))
            raw_hops = message.get("hops")
            hops: int | None
            if direct_up:
                hops = 0
            elif isinstance(raw_hops, int) and not isinstance(raw_hops, bool) and raw_hops >= 0:
                hops = raw_hops
            else:
                hops = None

            info = NeighborInfo(
                node_code=sender_node,
                address=sender_addr,
                network_up=direct_up,
                rssi_dbm=rssi_dbm,
                verified=True,
                last_seen=utc_now(),
                hops=hops,
            )
            self.neighbors[sender_node] = info
            self._neighbor_seen_mono[sender_node] = time.monotonic()
            if sender_node not in self._active_exclude and hops is not None:
                self._round_candidates[sender_node] = info

    def _send_relay_ack(
        self,
        sender_addr: tuple[str, int],
        target_node: str,
        message_uid: str,
        accepted: bool,
        detail: str,
    ) -> None:
        self.channel.send_to(
            sender_addr,
            {
                "type": RELAY_ACK,
                "sender_node": self.node_code,
                "target_node": target_node,
                "message_uid": message_uid,
                "accepted": bool(accepted),
                "detail": detail,
            },
        )

    def _on_relay_data(self, message: dict[str, Any], sender_addr: tuple[str, int]) -> None:
        sender_node = message["sender_node"]
        target_node = message.get("target_node")
        message_uid = message.get("message_uid")
        payload = message.get("payload")
        ttl = message.get("ttl", 1)
        visited_raw = message.get("visited") or [sender_node]
        visited = [str(n) for n in visited_raw]

        if target_node != self.node_code:
            return
        if not isinstance(message_uid, str) or not isinstance(payload, dict):
            self._record_security_rejection(
                "invalid_relay_payload", f"sender={sender_node} uid={message_uid}"
            )
            return
        if not isinstance(ttl, int) or isinstance(ttl, bool) or ttl < 1:
            self._send_relay_ack(sender_addr, sender_node, message_uid, False, "ttl_exhausted")
            return
        if self.node_code in visited:
            self._send_relay_ack(sender_addr, sender_node, message_uid, False, "loop_detected")
            return

        # 1. Si este nodo tiene conexión directa al backend, intenta subirlo aquí.
        if self._is_network_up():
            accepted, detail = self._forward_to_backend(payload)
            if accepted:
                with self._lock:
                    self.seen_relay_uids.add(message_uid)
                    self.relayed_received += 1
                self._send_relay_ack(sender_addr, sender_node, message_uid, True, detail)
                return
            # Si el backend rechazó/falló y quedan saltos, intenta pasar a otro vecino no visitado.
            if ttl <= 1:
                self._send_relay_ack(sender_addr, sender_node, message_uid, False, detail)
                return

        # 2. Sin red directa (o falló el envío directo): si quedan saltos (ttl > 1), busca otro vecino.
        if ttl > 1:
            next_visited = [*visited, self.node_code]
            ok, hop_detail = self.relay_payload(payload, ttl=ttl - 1, visited=next_visited)
            if ok:
                with self._lock:
                    self.relayed_forwarded += 1
                self._send_relay_ack(sender_addr, sender_node, message_uid, True, hop_detail)
                return
            self._send_relay_ack(sender_addr, sender_node, message_uid, False, hop_detail)
            return

        self._send_relay_ack(sender_addr, sender_node, message_uid, False, "relay_node_offline")

    def _on_relay_ack(self, message: dict[str, Any]) -> None:
        if message.get("target_node") != self.node_code:
            return
        message_uid = message.get("message_uid")
        if not isinstance(message_uid, str):
            return
        with self._lock:
            entry = self._pending_acks.get(message_uid)
            if entry is None:
                return
            event, holder = entry
            holder.update(
                {
                    "sender_node": message["sender_node"],
                    "accepted": bool(message.get("accepted", False)),
                    "detail": str(message.get("detail", "")),
                }
            )
            event.set()

    def should_retry_discovery(self, now: float | None = None) -> bool:
        current = time.monotonic() if now is None else now
        with self._lock:
            if self.next_retry_at is None:
                return True
            return current >= self.next_retry_at

    def start_retry_loop(self, on_neighbor_found: Callable[[NeighborInfo], None] | None = None) -> None:
        """Inicia un hilo en segundo plano que descubre y refresca vecinos cada `retry_interval_s`."""
        with self._lock:
            if self._retry_thread is not None and self._retry_thread.is_alive():
                return
            self._retry_stop.clear()

            def _loop() -> None:
                first_wait = min(1.0, self.retry_interval_s)
                wait_s = first_wait
                while not self._retry_stop.wait(wait_s):
                    wait_s = self.retry_interval_s
                    if not self.channel.online or not self.channel.peers:
                        continue
                    neighbor = self.discover_connected_neighbor()
                    if neighbor is not None and on_neighbor_found is not None:
                        try:
                            on_neighbor_found(neighbor)
                        except Exception:
                            continue

            self._retry_thread = threading.Thread(
                target=_loop, name=f"mesh-retry-{self.node_code.lower()}", daemon=True
            )
            self._retry_thread.start()

    def stop_retry_loop(self) -> None:
        self._retry_stop.set()
        thread = self._retry_thread
        if thread is not None and thread.is_alive() and threading.current_thread() is not thread:
            thread.join(timeout=1.0)
        self._retry_thread = None

    def discover_connected_neighbor(
        self, *, exclude_nodes: set[str] | frozenset[str] = frozenset()
    ) -> NeighborInfo | None:
        """Ejecuta una ronda de descubrimiento autenticado buscando el vecino con menos saltos al backend."""
        if not self.channel.online:
            return None

        nonce = secrets.token_hex(16)
        now = time.monotonic()
        excluded = frozenset(exclude_nodes) | {self.node_code}
        with self._lock:
            self._active_nonce = nonce
            self._active_exclude = excluded
            self._round_candidates.clear()
            self.last_discovery_at = now
            self.discovery_attempts += 1

        self.channel.broadcast(
            {
                "type": DISCOVER,
                "sender_node": self.node_code,
                "nonce": nonce,
                "exclude_nodes": sorted(excluded),
                "sent_at": utc_now(),
            }
        )

        deadline = time.monotonic() + self.discovery_timeout_s
        while time.monotonic() < deadline:
            time.sleep(0.02)

        with self._lock:
            self._used_nonces.add(nonce)
            self._active_nonce = None
            self._active_exclude = frozenset()
            stale_ttl = max(3.0 * self.retry_interval_s, 30.0)
            now_mono = time.monotonic()
            for code in list(self.neighbors):
                seen_at = self._neighbor_seen_mono.get(code)
                if seen_at is not None and (now_mono - seen_at) > stale_ttl:
                    self.neighbors.pop(code, None)
                    self._neighbor_seen_mono.pop(code, None)
            candidates = [
                candidate
                for candidate in self._round_candidates.values()
                if candidate.verified
                and candidate.hops is not None
                and candidate.node_code not in excluded
            ]
            if not candidates:
                self.next_retry_at = time.monotonic() + self.retry_interval_s
                return None
            self.next_retry_at = None
            # Prioriza menor cantidad de saltos (0 = conexión directa primero) y luego mejor RSSI.
            candidates.sort(key=lambda item: (item.hops if item.hops is not None else 999, -item.rssi_dbm))
            return candidates[0]

    def relay_payload(
        self,
        payload: dict[str, Any],
        *,
        ttl: int | None = None,
        visited: list[str] | None = None,
    ) -> tuple[bool, str]:
        """Descubre un vecino autenticado con ruta al backend y reenvía el agregado (soporta multi-hop)."""
        hop_ttl = self.max_hops if ttl is None else ttl
        if hop_ttl < 1:
            return False, "ttl_exhausted"

        trail = list(visited) if visited is not None else [self.node_code]
        if self.node_code not in trail:
            trail.append(self.node_code)

        neighbor = self.discover_connected_neighbor(exclude_nodes=set(trail))
        if neighbor is None:
            return False, "no_connected_neighbor"

        message_uid = str(payload["message_uid"])
        ack_event = threading.Event()
        ack_holder: dict[str, Any] = {}
        with self._lock:
            self._pending_acks[message_uid] = (ack_event, ack_holder)

        try:
            sent = self.channel.send_to(
                neighbor.address,
                {
                    "type": RELAY_DATA,
                    "origin_node": trail[0],
                    "sender_node": self.node_code,
                    "target_node": neighbor.node_code,
                    "ttl": hop_ttl,
                    "visited": trail,
                    "message_uid": message_uid,
                    "payload": payload,
                    "sent_at": utc_now(),
                },
            )
            if not sent:
                return False, f"relay_tx_failed:{neighbor.node_code}"

            if not ack_event.wait(timeout=self.relay_timeout_s):
                return False, f"relay_ack_timeout:{neighbor.node_code}"

            if ack_holder.get("accepted") is True:
                with self._lock:
                    self.relayed_sent += 1
                detail = ack_holder.get("detail", "accepted")
                return True, f"relayed_via:{neighbor.node_code}:{detail}"

            detail = ack_holder.get("detail", "rejected")
            return False, f"relay_rejected:{neighbor.node_code}:{detail}"
        finally:
            with self._lock:
                self._pending_acks.pop(message_uid, None)

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "online": self.channel.online,
                "listen_port": self.listen_port,
                "neighbors": {code: info.to_dict() for code, info in self.neighbors.items()},
                "discovery_attempts": self.discovery_attempts,
                "relayed_sent": self.relayed_sent,
                "relayed_received": self.relayed_received,
                "relayed_forwarded": self.relayed_forwarded,
                "security_rejections": len(self.security_log),
                "retry_scheduled": self.next_retry_at is not None,
            }

    def close(self) -> None:
        self.stop_retry_loop()
        self.channel.close()
