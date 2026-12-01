"""Servicio de malla LoRa entre nodos vecinos (descubrimiento, autenticación y relay).

Opera como un servicio independiente del LoRa del brigadista (`BridgeRadio`).
Cubre:
  - US14 (SCRUM-20): descubrimiento de vecinos con salida al backend al perder Wi-Fi.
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

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["address"] = f"{self.address[0]}:{self.address[1]}"
        return data


class ServicioMallaVecinos:
    """Gestiona descubrimiento autenticado de vecinos y reenvío por malla LoRa."""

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

        self._active_nonce: str | None = None
        self._used_nonces: set[str] = set()
        self._round_candidates: dict[str, NeighborInfo] = {}
        self._pending_acks: dict[str, tuple[threading.Event, dict[str, Any]]] = {}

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
            self._on_relay_data(message, sender_addr)
        elif msg_type == RELAY_ACK:
            self._on_relay_ack(message)

    def _on_discover(self, message: dict[str, Any], sender_addr: tuple[str, int]) -> None:
        nonce = message.get("nonce")
        if not isinstance(nonce, str) or not nonce:
            self._record_security_rejection("missing_nonce", f"discover from={message.get('sender_node')}")
            return
        reply = {
            "type": DISCOVER_REPLY,
            "sender_node": self.node_code,
            "nonce": nonce,
            "network_up": bool(self._is_network_up()),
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

            info = NeighborInfo(
                node_code=sender_node,
                address=sender_addr,
                network_up=bool(message.get("network_up", False)),
                rssi_dbm=rssi_dbm,
                verified=True,
                last_seen=utc_now(),
            )
            self.neighbors[sender_node] = info
            if info.network_up:
                self._round_candidates[sender_node] = info

    def _on_relay_data(self, message: dict[str, Any], sender_addr: tuple[str, int]) -> None:
        sender_node = message["sender_node"]
        target_node = message.get("target_node")
        message_uid = message.get("message_uid")
        payload = message.get("payload")

        if target_node != self.node_code:
            return
        if not isinstance(message_uid, str) or not isinstance(payload, dict):
            self._record_security_rejection(
                "invalid_relay_payload", f"sender={sender_node} uid={message_uid}"
            )
            return

        if not self._is_network_up():
            # Este nodo perdió su propia salida al backend: no reenvía ni confirma ACK positivo.
            self.channel.send_to(
                sender_addr,
                {
                    "type": RELAY_ACK,
                    "sender_node": self.node_code,
                    "target_node": sender_node,
                    "message_uid": message_uid,
                    "accepted": False,
                    "detail": "relay_node_offline",
                },
            )
            return

        accepted, detail = self._forward_to_backend(payload)
        if accepted:
            with self._lock:
                self.seen_relay_uids.add(message_uid)
                self.relayed_received += 1

        self.channel.send_to(
            sender_addr,
            {
                "type": RELAY_ACK,
                "sender_node": self.node_code,
                "target_node": sender_node,
                "message_uid": message_uid,
                "accepted": bool(accepted),
                "detail": detail,
            },
        )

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

    def discover_connected_neighbor(self) -> NeighborInfo | None:
        """Ejecuta una ronda de descubrimiento autenticado buscando un vecino con red."""
        if not self.channel.online:
            return None

        nonce = secrets.token_hex(16)
        now = time.monotonic()
        with self._lock:
            self._active_nonce = nonce
            self._round_candidates.clear()
            self.last_discovery_at = now
            self.discovery_attempts += 1

        self.channel.broadcast(
            {
                "type": DISCOVER,
                "sender_node": self.node_code,
                "nonce": nonce,
                "sent_at": utc_now(),
            }
        )

        deadline = time.monotonic() + self.discovery_timeout_s
        while time.monotonic() < deadline:
            time.sleep(0.02)

        with self._lock:
            self._used_nonces.add(nonce)
            self._active_nonce = None
            connected = [
                candidate
                for candidate in self._round_candidates.values()
                if candidate.verified and candidate.network_up
            ]
            if not connected:
                self.next_retry_at = time.monotonic() + self.retry_interval_s
                return None
            self.next_retry_at = None
            connected.sort(key=lambda item: item.rssi_dbm, reverse=True)
            return connected[0]

    def relay_payload(self, payload: dict[str, Any]) -> tuple[bool, str]:
        """Descubre un vecino autenticado con red y reenvía el agregado hacia el backend."""
        neighbor = self.discover_connected_neighbor()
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
                    "sender_node": self.node_code,
                    "target_node": neighbor.node_code,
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
                "security_rejections": len(self.security_log),
                "retry_scheduled": self.next_retry_at is not None,
            }

    def close(self) -> None:
        self.channel.close()
