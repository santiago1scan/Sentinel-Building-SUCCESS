"""Pruebas unitarias del servicio independiente de malla LoRa entre vecinos.

Cubre:
  - US14 (SCRUM-20): SCRUM-58, SCRUM-59, SCRUM-60, SCRUM-86
  - US19 (SCRUM-56): SCRUM-151, SCRUM-152, SCRUM-153, SCRUM-154
"""

from __future__ import annotations

import json
import socket
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from app.datos.canales.lora_mesh import (
    DISCOVER_REPLY,
    RELAY_DATA,
    sign_packet,
)
from app.negocio.bridge_service import BridgeService
from app.negocio.malla_vecinos import ServicioMallaVecinos


def _sample_event(node_code: str = "NODE-FLOOR-1", anomaly: bool = False) -> dict[str, Any]:
    return {
        "node_code": node_code,
        "sensor_type": "accelerometer",
        "generated_at": "2026-11-30T12:00:00+00:00",
        "priority": "critical" if anomaly else "normal",
        "quality": "simulated_anomaly" if anomaly else "valid",
        "payload": {
            "x_g": 0.1,
            "y_g": 0.1,
            "z_g": 1.0,
            "rms_g": 0.45 if anomaly else 0.01,
            "frequency_hz": 2.0,
        },
    }


class _FakeBrigadistRadio:
    def __init__(self) -> None:
        self.online = True
        self.acks: dict[str, str] = {}
        self.sent = 0

    def send(self, payload: dict[str, Any]) -> bool:
        self.sent += 1
        return True

    def close(self) -> None:
        return


class _MockBackend:
    """Backend HTTP local para verificar envíos REST directos y reenviados."""

    def __init__(self, accept: bool = True) -> None:
        self.accept = accept
        self.received: list[dict[str, Any]] = []
        self.tokens: list[str] = []
        backend = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                size = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(size).decode("utf-8"))
                backend.received.append(payload)
                backend.tokens.append(self.headers.get("X-Node-Token", ""))
                if not backend.accept:
                    body = json.dumps({"detail": "backend rejected"}).encode("utf-8")
                    self.send_response(503)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                body = json.dumps(
                    {
                        "message_uid": payload["message_uid"],
                        "duplicate": False,
                        "readings_created": len(payload["bridges"][0]["sensors"]),
                        "alerts_opened": 0,
                        "errors": [],
                    }
                ).encode("utf-8")
                self.send_response(202)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args: object) -> None:
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


class MallaVecinosBridgeTests(unittest.TestCase):
    MESH_KEY = b"sentinel-mesh-test-key"
    LORA_KEY = b"sentinel-brigadist-test-key"

    def _build_bridge(
        self,
        folder: Path,
        node_code: str,
        backend_url: str | None,
        token: str,
        peer_tokens: dict[str, str],
        mesh_peers: list[tuple[str, int]] | None = None,
        mesh_key: bytes | None = None,
        retry_interval_s: float = 10.0,
    ) -> tuple[BridgeService, _FakeBrigadistRadio]:
        service = BridgeService(
            node_code=node_code,
            data_dir=folder,
            backend_url=backend_url,
            node_token=token,
            receiver_host="127.0.0.1",
            receiver_port=19200,
            shared_key=self.LORA_KEY,
            mesh_host="127.0.0.1",
            mesh_port=0,
            mesh_peers=mesh_peers or [],
            mesh_key=mesh_key or self.MESH_KEY,
            peer_tokens=peer_tokens,
            mesh_discovery_timeout_s=0.18,
            mesh_relay_timeout_s=1.0,
            mesh_retry_interval_s=retry_interval_s,
        )
        service.radio.close()
        fake_radio = _FakeBrigadistRadio()
        service.radio = fake_radio  # type: ignore[assignment]
        return service, fake_radio

    def test_scrum_58_happy_path_discover_connected_neighbor_and_relay(self) -> None:
        """SCRUM-58 / SCRUM-151: NODE-FLOOR-1 sin red descubre NODE-FLOOR-2 con red y reenvía."""
        backend = _MockBackend(accept=True)
        tokens = {"NODE-FLOOR-1": "tok-1", "NODE-FLOOR-2": "tok-2"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            node2, radio2 = self._build_bridge(root, "NODE-FLOOR-2", backend.url, "tok-2", tokens)
            node1, radio1 = self._build_bridge(
                root,
                "NODE-FLOOR-1",
                backend.url,
                "tok-1",
                tokens,
                mesh_peers=[("127.0.0.1", node2.mesh.listen_port)],  # type: ignore[union-attr]
            )
            node2.mesh.channel.peers = [("127.0.0.1", node1.mesh.listen_port)]  # type: ignore[union-attr]
            try:
                node1.network_up = False
                node2.network_up = True

                aggregate = node1.ingest([_sample_event("NODE-FLOOR-1", anomaly=True)], 0.0)

                # Entregado al backend por medio de NODE-FLOOR-2 sin usar el LoRa del brigadista.
                self.assertEqual(node1.last_sync, "lora_relay")
                self.assertEqual(len(node1.store.pending_summaries()), 0)
                self.assertEqual(radio1.sent, 0)
                self.assertEqual(radio2.sent, 0)
                self.assertEqual(len(backend.received), 1)
                self.assertEqual(backend.received[0]["message_uid"], aggregate["message_uid"])
                self.assertEqual(backend.received[0]["transport"], "lora_relay")
                self.assertEqual(backend.received[0]["delivery_status"], "relayed")
                # NODE-FLOOR-2 se autentica con su propia credencial (US17), sin compartir tokens.
                self.assertEqual(backend.tokens[0], "tok-2")
                self.assertIn("NODE-FLOOR-2", node1.mesh.neighbors)  # type: ignore[union-attr]
                self.assertTrue(node1.mesh.neighbors["NODE-FLOOR-2"].verified)  # type: ignore[union-attr]

                # Al recuperar Wi-Fi no duplica el mensaje ya confirmado por RELAY_ACK.
                replayed = node1.command("network", True)
                self.assertEqual(replayed, 0)
                self.assertEqual(len(backend.received), 1)
            finally:
                node1.close()
                node2.close()
                backend.close()

    def test_scrum_59_no_neighbors_available_keeps_local_and_schedules_retry(self) -> None:
        """SCRUM-59: sin vecinos disponibles retiene en SQLite, programa reintento y no afecta LoRa brigadista."""
        backend = _MockBackend(accept=True)
        tokens = {"NODE-FLOOR-1": "tok-1"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Apunta a un puerto sin ningún vecino escuchando.
            node1, radio1 = self._build_bridge(
                root,
                "NODE-FLOOR-1",
                backend.url,
                "tok-1",
                tokens,
                mesh_peers=[("127.0.0.1", 19999)],
                retry_interval_s=0.15,
            )
            try:
                node1.network_up = False
                node1.ingest([_sample_event("NODE-FLOOR-1", anomaly=True)], 0.0)

                self.assertEqual(len(backend.received), 0)
                self.assertEqual(len(node1.store.pending_summaries()), 1)
                # El canal independiente del brigadista sigue funcionando como respaldo de emergencia.
                self.assertEqual(radio1.sent, 1)
                self.assertEqual(node1.last_sync, "lora_backup")
                # Queda programado el reintento de descubrimiento en el intervalo configurado.
                self.assertIsNotNone(node1.mesh.next_retry_at)  # type: ignore[union-attr]
                self.assertFalse(node1.mesh.should_retry_discovery())  # type: ignore[union-attr]
                time.sleep(0.18)
                self.assertTrue(node1.mesh.should_retry_discovery())  # type: ignore[union-attr]
            finally:
                node1.close()
                backend.close()

    def test_scrum_60_neighbor_without_connection_is_discarded_and_alternative_selected(self) -> None:
        """SCRUM-60: vecino con network_up=False se descarta y se selecciona otro vecino con red."""
        forwarded: list[dict[str, Any]] = []
        authorized = frozenset({"NODE-FLOOR-1", "NODE-FLOOR-2", "NODE-FLOOR-3"})

        mesh2 = ServicioMallaVecinos(
            node_code="NODE-FLOOR-2",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: False,  # Responde, pero SIN conexión a la base central.
            forward_to_backend=lambda p: (False, "offline"),
            authorized_nodes=authorized,
            discovery_timeout_s=0.15,
        )
        mesh3 = ServicioMallaVecinos(
            node_code="NODE-FLOOR-3",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: True,  # SÍ tiene conexión a la base central.
            forward_to_backend=lambda p: (forwarded.append(p) or True, "HTTP 202"),
            authorized_nodes=authorized,
            discovery_timeout_s=0.15,
        )
        mesh1 = ServicioMallaVecinos(
            node_code="NODE-FLOOR-1",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[("127.0.0.1", mesh2.listen_port), ("127.0.0.1", mesh3.listen_port)],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: False,
            forward_to_backend=lambda p: (False, "offline"),
            authorized_nodes=authorized,
            discovery_timeout_s=0.18,
        )
        try:
            # Caso 1: con NODE-FLOOR-3 conectado, descarta NODE-FLOOR-2 y elige NODE-FLOOR-3.
            ok, detail = mesh1.relay_payload({"message_uid": "uid-60-a", "bridges": []})
            self.assertTrue(ok)
            self.assertIn("NODE-FLOOR-3", detail)
            self.assertEqual(len(forwarded), 1)
            self.assertFalse(mesh1.neighbors["NODE-FLOOR-2"].network_up)

            # Caso 2: si NODE-FLOOR-3 también pierde red, no se reenvía a ninguno.
            mesh3._is_network_up = lambda: False
            ok2, detail2 = mesh1.relay_payload({"message_uid": "uid-60-b", "bridges": []})
            self.assertFalse(ok2)
            self.assertEqual(detail2, "no_connected_neighbor")
            self.assertEqual(len(forwarded), 1)
        finally:
            mesh1.close()
            mesh2.close()
            mesh3.close()

    def test_scrum_86_mid_relay_backend_failure_retains_payload_locally(self) -> None:
        """SCRUM-86: si el backend rechaza el POST durante el relay, no hay ACK positivo y se retiene en SQLite."""
        backend = _MockBackend(accept=False)
        tokens = {"NODE-FLOOR-1": "tok-1", "NODE-FLOOR-2": "tok-2"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            node2, _ = self._build_bridge(root, "NODE-FLOOR-2", backend.url, "tok-2", tokens)
            node1, _ = self._build_bridge(
                root,
                "NODE-FLOOR-1",
                backend.url,
                "tok-1",
                tokens,
                mesh_peers=[("127.0.0.1", node2.mesh.listen_port)],  # type: ignore[union-attr]
            )
            try:
                node1.network_up = False
                node2.network_up = True

                node1.ingest([_sample_event("NODE-FLOOR-1", anomaly=True)], 0.0)

                self.assertEqual(len(backend.received), 1)
                self.assertEqual(len(node1.store.pending_summaries()), 1)
                self.assertNotEqual(node1.last_sync, "lora_relay")
            finally:
                node1.close()
                node2.close()
                backend.close()

    def test_scrum_152_reject_rogue_neighbor_invalid_hmac_unknown_node_and_replayed_nonce(self) -> None:
        """SCRUM-152 / SCRUM-154: rechaza firma HMAC inválida, node_code desconocido y replay de nonce."""
        mesh1 = ServicioMallaVecinos(
            node_code="NODE-FLOOR-1",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: False,
            forward_to_backend=lambda p: (False, "offline"),
            discovery_timeout_s=0.18,
        )
        # Vecino rogue con clave incorrecta.
        rogue_wrong_key = ServicioMallaVecinos(
            node_code="NODE-FLOOR-2",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[],
            shared_key=b"wrong-rogue-key",
            is_network_up=lambda: True,
            forward_to_backend=lambda p: (True, "rogue"),
            discovery_timeout_s=0.15,
        )
        # Nodo no registrado aunque firme con la misma clave.
        rogue_unknown_id = ServicioMallaVecinos(
            node_code="NODE-ROGUE-99",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: True,
            forward_to_backend=lambda p: (True, "rogue"),
            authorized_nodes=frozenset({"NODE-FLOOR-1", "NODE-ROGUE-99"}),
            discovery_timeout_s=0.15,
        )
        mesh1.channel.peers = [
            ("127.0.0.1", rogue_wrong_key.listen_port),
            ("127.0.0.1", rogue_unknown_id.listen_port),
        ]
        try:
            selected = mesh1.discover_connected_neighbor()
            self.assertIsNone(selected)
            reasons = {entry["reason"] for entry in mesh1.security_log}
            self.assertIn("unauthorized_node", reasons)

            # Simular ataque de replay enviando un DISCOVER_REPLY con nonce antiguo/no activo.
            replayed = sign_packet(
                {
                    "type": DISCOVER_REPLY,
                    "sender_node": "NODE-FLOOR-2",
                    "nonce": "old-replayed-nonce",
                    "network_up": True,
                },
                self.MESH_KEY,
            )
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as attacker:
                attacker.sendto(replayed, ("127.0.0.1", mesh1.listen_port))
            time.sleep(0.1)

            reasons_after = {entry["reason"] for entry in mesh1.security_log}
            self.assertIn("invalid_or_replayed_nonce", reasons_after)
            self.assertNotIn("NODE-FLOOR-2", mesh1.neighbors)
        finally:
            mesh1.close()
            rogue_wrong_key.close()
            rogue_unknown_id.close()

    def test_scrum_153_reject_unauthenticated_relay_injection_on_receiver(self) -> None:
        """SCRUM-153 / SCRUM-154: el receptor descarta RELAY_DATA manipulado o de nodo no autorizado."""
        forwarded: list[dict[str, Any]] = []
        mesh2 = ServicioMallaVecinos(
            node_code="NODE-FLOOR-2",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: True,
            forward_to_backend=lambda p: (forwarded.append(p) or True, "HTTP 202"),
            discovery_timeout_s=0.15,
        )
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as attacker:
                attacker.bind(("127.0.0.1", 0))
                attacker.settimeout(0.2)

                # 1. Paquete firmado con clave incorrecta.
                forged_hmac = sign_packet(
                    {
                        "type": RELAY_DATA,
                        "sender_node": "NODE-FLOOR-1",
                        "target_node": "NODE-FLOOR-2",
                        "message_uid": "uid-forged-1",
                        "payload": {"message_uid": "uid-forged-1"},
                    },
                    b"attacker-key",
                )
                attacker.sendto(forged_hmac, ("127.0.0.1", mesh2.listen_port))

                # 2. Paquete de nodo desconocido firmado con la clave correcta.
                unknown_sender = sign_packet(
                    {
                        "type": RELAY_DATA,
                        "sender_node": "NODE-ROGUE-66",
                        "target_node": "NODE-FLOOR-2",
                        "message_uid": "uid-forged-2",
                        "payload": {"message_uid": "uid-forged-2"},
                    },
                    self.MESH_KEY,
                )
                attacker.sendto(unknown_sender, ("127.0.0.1", mesh2.listen_port))

                # No debe recibir ningún RELAY_ACK.
                with self.assertRaises(socket.timeout):
                    attacker.recvfrom(4096)

            self.assertEqual(len(forwarded), 0)
            reasons = {entry["reason"] for entry in mesh2.security_log}
            self.assertIn("invalid_hmac", reasons)
            self.assertIn("unauthorized_node", reasons)
        finally:
            mesh2.close()

    def test_scrum_156_multihop_relay_chain_three_nodes(self) -> None:
        """SCRUM-156: NODE-FLOOR-1 -> NODE-FLOOR-2 (sin Wi-Fi) -> NODE-FLOOR-3 (con Wi-Fi) -> Backend."""
        forwarded: list[dict[str, Any]] = []
        authorized = frozenset({"NODE-FLOOR-1", "NODE-FLOOR-2", "NODE-FLOOR-3"})

        mesh3 = ServicioMallaVecinos(
            node_code="NODE-FLOOR-3",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: True,
            forward_to_backend=lambda p: (forwarded.append(p) or True, "HTTP 202"),
            authorized_nodes=authorized,
            discovery_timeout_s=0.12,
            relay_timeout_s=1.5,
        )
        mesh2 = ServicioMallaVecinos(
            node_code="NODE-FLOOR-2",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[("127.0.0.1", mesh3.listen_port)],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: False,  # Nodo intermedio sin Wi-Fi propio.
            forward_to_backend=lambda p: (False, "offline"),
            authorized_nodes=authorized,
            discovery_timeout_s=0.12,
            relay_timeout_s=1.5,
        )
        # NODE-FLOOR-1 solo ve a NODE-FLOOR-2 (no alcanza directamente a NODE-FLOOR-3).
        mesh1 = ServicioMallaVecinos(
            node_code="NODE-FLOOR-1",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[("127.0.0.1", mesh2.listen_port)],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: False,
            forward_to_backend=lambda p: (False, "offline"),
            authorized_nodes=authorized,
            discovery_timeout_s=0.12,
            relay_timeout_s=2.0,
        )
        mesh2.channel.peers.append(("127.0.0.1", mesh1.listen_port))
        try:
            # NODE-FLOOR-2 descubre primero que NODE-FLOOR-3 tiene salida directa (hops=0).
            discovered_by_2 = mesh2.discover_connected_neighbor()
            self.assertIsNotNone(discovered_by_2)
            self.assertEqual(discovered_by_2.node_code, "NODE-FLOOR-3")  # type: ignore[union-attr]
            self.assertEqual(discovered_by_2.hops, 0)  # type: ignore[union-attr]

            # Ahora NODE-FLOOR-1 reenvía a través de NODE-FLOOR-2 (hops=1) -> NODE-FLOOR-3 -> Backend.
            ok, detail = mesh1.relay_payload({"message_uid": "uid-multihop-1", "bridges": []})
            self.assertTrue(ok, detail)
            self.assertIn("NODE-FLOOR-2", detail)
            self.assertIn("NODE-FLOOR-3", detail)
            self.assertEqual(len(forwarded), 1)
            self.assertEqual(forwarded[0]["message_uid"], "uid-multihop-1")
            self.assertEqual(mesh2.relayed_forwarded, 1)
            self.assertEqual(mesh3.relayed_received, 1)
        finally:
            mesh1.close()
            mesh2.close()
            mesh3.close()

    def test_scrum_156_multihop_prevents_loops_when_all_offline(self) -> None:
        """SCRUM-156: si NODE-FLOOR-1 y NODE-FLOOR-2 están ambos sin red, visited/ttl evita bucles."""
        authorized = frozenset({"NODE-FLOOR-1", "NODE-FLOOR-2"})
        mesh1 = ServicioMallaVecinos(
            node_code="NODE-FLOOR-1",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: False,
            forward_to_backend=lambda p: (False, "offline"),
            authorized_nodes=authorized,
            discovery_timeout_s=0.12,
            relay_timeout_s=1.0,
            max_hops=3,
        )
        mesh2 = ServicioMallaVecinos(
            node_code="NODE-FLOOR-2",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[("127.0.0.1", mesh1.listen_port)],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: False,
            forward_to_backend=lambda p: (False, "offline"),
            authorized_nodes=authorized,
            discovery_timeout_s=0.12,
            relay_timeout_s=1.0,
            max_hops=3,
        )
        mesh1.channel.peers = [("127.0.0.1", mesh2.listen_port)]
        try:
            ok, detail = mesh1.relay_payload({"message_uid": "uid-loop-test", "bridges": []})
            self.assertFalse(ok)
            self.assertEqual(detail, "no_connected_neighbor")
            self.assertEqual(mesh1.relayed_sent, 0)
            self.assertEqual(mesh2.relayed_forwarded, 0)
        finally:
            mesh1.close()
            mesh2.close()

    def test_scrum_59_background_retry_loop_discovers_neighbor_when_available(self) -> None:
        """SCRUM-59: el hilo automático reintenta descubrir vecinos cada retry_interval_s hasta hallar uno."""
        found_event = threading.Event()
        found_codes: list[str] = []
        node2_up = [False]

        mesh2 = ServicioMallaVecinos(
            node_code="NODE-FLOOR-2",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: node2_up[0],
            forward_to_backend=lambda p: (True, "HTTP 202"),
            discovery_timeout_s=0.08,
        )
        mesh1 = ServicioMallaVecinos(
            node_code="NODE-FLOOR-1",
            bind_host="127.0.0.1",
            bind_port=0,
            peers=[("127.0.0.1", mesh2.listen_port)],
            shared_key=self.MESH_KEY,
            is_network_up=lambda: False,
            forward_to_backend=lambda p: (False, "offline"),
            discovery_timeout_s=0.08,
            retry_interval_s=0.10,
        )
        try:
            mesh1.start_retry_loop(
                on_neighbor_found=lambda info: (found_codes.append(info.node_code), found_event.set())
            )
            # Mientras NODE-FLOOR-2 está sin red, el hilo reintenta pero no encuentra ruta.
            time.sleep(0.25)
            self.assertFalse(found_event.is_set())
            self.assertGreaterEqual(mesh1.discovery_attempts, 1)

            # Al recuperar red NODE-FLOOR-2, el siguiente reintento automático lo descubre.
            node2_up[0] = True
            self.assertTrue(found_event.wait(timeout=1.5))
            self.assertEqual(found_codes[0], "NODE-FLOOR-2")
        finally:
            mesh1.close()
            mesh2.close()

    def test_scrum_58_normal_summary_stays_in_sqlite_while_out_of_range_relays(self) -> None:
        """SCRUM-58: en caída de Wi-Fi, half_hour_summary queda en SQLite y solo out_of_range usa LoRa Mesh."""
        backend = _MockBackend(accept=True)
        tokens = {"NODE-FLOOR-1": "tok-1", "NODE-FLOOR-2": "tok-2"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            node2, _ = self._build_bridge(root, "NODE-FLOOR-2", backend.url, "tok-2", tokens)
            node1, _ = self._build_bridge(
                root,
                "NODE-FLOOR-1",
                backend.url,
                "tok-1",
                tokens,
                mesh_peers=[("127.0.0.1", node2.mesh.listen_port)],  # type: ignore[union-attr]
            )
            try:
                node1.network_up = False
                node2.network_up = True

                # Resumen normal (half_hour_summary): NO usa malla LoRa, queda pendiente en SQLite.
                normal_agg = node1.ingest([_sample_event("NODE-FLOOR-1", anomaly=False)], 30.0)
                self.assertEqual(normal_agg["message_type"], "half_hour_summary")
                self.assertEqual(len(backend.received), 0)
                self.assertEqual(len(node1.store.pending_summaries()), 1)
                self.assertEqual(node1.last_sync, "pending")

                # Emergencia (out_of_range): SÍ se reenvía por malla LoRa a través de NODE-FLOOR-2.
                alert_agg = node1.ingest([_sample_event("NODE-FLOOR-1", anomaly=True)], 0.0)
                self.assertEqual(alert_agg["message_type"], "out_of_range")
                self.assertEqual(len(backend.received), 1)
                self.assertEqual(backend.received[0]["message_uid"], alert_agg["message_uid"])
                self.assertEqual(node1.last_sync, "lora_relay")
            finally:
                node1.close()
                node2.close()
                backend.close()


if __name__ == "__main__":
    unittest.main()
