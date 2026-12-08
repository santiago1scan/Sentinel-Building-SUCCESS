"""Canal LoRa virtual dedicado exclusivamente a la malla de vecinos.

Es independiente del canal LoRa hacia el receptor del brigadista (`lora_udp.py`),
con puertos propios y autenticación HMAC-SHA256 en cada paquete de descubrimiento
o reenvío entre bridges.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import random
import socket
import threading
import time
from collections.abc import Callable
from typing import Any

DISCOVER = "DISCOVER"
DISCOVER_REPLY = "DISCOVER_REPLY"
RELAY_DATA = "RELAY_DATA"
RELAY_ACK = "RELAY_ACK"

_VALID_TYPES = frozenset({DISCOVER, DISCOVER_REPLY, RELAY_DATA, RELAY_ACK})


def _canonical_body(message: dict[str, Any]) -> bytes:
    body = {k: v for k, v in message.items() if k != "hmac"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def compute_hmac(message: dict[str, Any], key: bytes) -> str:
    return hmac.new(key, _canonical_body(message), hashlib.sha256).hexdigest()


def sign_packet(message: dict[str, Any], key: bytes) -> bytes:
    signed = {k: v for k, v in message.items() if k != "hmac"}
    signed["hmac"] = compute_hmac(signed, key)
    return json.dumps(signed, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def verify_packet(raw: bytes, key: bytes) -> tuple[bool, dict[str, Any] | None, str]:
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False, None, "malformed_packet"

    if not isinstance(parsed, dict):
        return False, None, "malformed_packet"

    received_tag = parsed.get("hmac")
    if not isinstance(received_tag, str) or not received_tag:
        return False, parsed, "missing_hmac"

    expected_tag = compute_hmac(parsed, key)
    if not hmac.compare_digest(received_tag, expected_tag):
        return False, parsed, "invalid_hmac"

    msg_type = parsed.get("type")
    if msg_type not in _VALID_TYPES:
        return False, parsed, "unknown_message_type"

    return True, parsed, "ok"


class VirtualLoRaMeshChannel:
    """Transporte UDP que emula el canal LoRa entre bridges vecinos."""

    def __init__(
        self,
        node_code: str,
        bind_host: str,
        bind_port: int,
        peers: list[tuple[str, int]],
        key: bytes,
        on_message: Callable[[dict[str, Any], tuple[str, int], float], None],
        on_rejected: Callable[[dict[str, Any] | None, tuple[str, int], str], None] | None = None,
        loss_rate: float = 0.0,
        simulated_delay_ms: tuple[int, int] = (0, 0),
        fixed_rssi_dbm: float = -78.0,
    ) -> None:
        if not 0.0 <= loss_rate <= 1.0:
            raise ValueError("loss_rate debe estar entre 0 y 1")
        self.node_code = node_code
        self.peers = list(peers)
        self.key = key
        self.on_message = on_message
        self.on_rejected = on_rejected
        self.loss_rate = loss_rate
        self.simulated_delay_ms = simulated_delay_ms
        self.fixed_rssi_dbm = round(float(fixed_rssi_dbm), 1)
        self.online = True

        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind((bind_host, bind_port))
        self.socket.settimeout(0.2)
        self.listen_host, self.listen_port = self.socket.getsockname()

        self._running = True
        self._thread = threading.Thread(
            target=self._listen, name=f"lora-mesh-{node_code.lower()}", daemon=True
        )
        self._thread.start()

    def _simulate_radio_tx(self) -> bool:
        if not self.online:
            return False
        low, high = self.simulated_delay_ms
        if high > 0:
            time.sleep(random.randint(low, high) / 1000.0)
        if self.loss_rate > 0 and random.random() < self.loss_rate:
            return False
        return True

    def send_to(self, address: tuple[str, int], message: dict[str, Any]) -> bool:
        if not self._simulate_radio_tx():
            return False
        packet = sign_packet(message, self.key)
        try:
            self.socket.sendto(packet, address)
            return True
        except OSError:
            return False

    def broadcast(self, message: dict[str, Any]) -> int:
        if not self.online:
            return 0
        packet = sign_packet(message, self.key)
        sent = 0
        for peer in list(self.peers):
            if not self._simulate_radio_tx():
                continue
            try:
                self.socket.sendto(packet, peer)
                sent += 1
            except OSError:
                continue
        return sent

    def _listen(self) -> None:
        while self._running:
            try:
                raw, sender_addr = self.socket.recvfrom(65507)
            except socket.timeout:
                continue
            except OSError:
                break

            if not self.online:
                continue

            valid, parsed, reason = verify_packet(raw, self.key)
            if not valid or parsed is None:
                if self.on_rejected is not None:
                    self.on_rejected(parsed, sender_addr, reason)
                continue

            rssi_dbm = self.fixed_rssi_dbm
            try:
                self.on_message(parsed, sender_addr, rssi_dbm)
            except Exception:
                continue

    def close(self) -> None:
        self._running = False
        try:
            self.socket.close()
        except OSError:
            pass
        if self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join(timeout=1.0)
