"""Pruebas unitarias de la cola prioritaria LoRa hacia el brigadista (US24, US25, NFR02)."""

from __future__ import annotations

import queue
import tempfile
import unittest
import uuid
from pathlib import Path

from app.core.lora_protocol import ALERT, READING
from app.datos.db import Database
from app.datos.repositorios.outbox_repo import OutboxRepo
from app.datos.repositorios.sqlite_store import StorageLimitReached, SummaryStore
from app.negocio.lora_brigadista import (
    PRIORITY_ALERT,
    PRIORITY_READING,
    _build_frame,
    build_raw_metric_frames,
)


class ColaLoraBrigadistaTest(unittest.TestCase):
    def test_alert_preempts_periodic_readings_in_priority_queue(self) -> None:
        q: queue.PriorityQueue = queue.PriorityQueue()
        normal_agg = {
            "message_uid": str(uuid.uuid4()),
            "message_type": "half_hour_summary",
            "bridges": [{"node_code": "NODE-FLOOR-1", "sensors": []}],
        }
        alert_agg = {
            "message_uid": str(uuid.uuid4()),
            "message_type": "out_of_range",
            "bridges": [{
                "node_code": "NODE-FLOOR-1",
                "sensors": [{"sensor_model": "ADXL355", "data": {"rms_g": 0.5}}],
            }],
        }

        f_reading1 = _build_frame("NODE-FLOOR-1", normal_agg, is_alert=False, sequence=1)
        f_reading2 = _build_frame("NODE-FLOOR-1", normal_agg, is_alert=False, sequence=2)
        f_alert = _build_frame("NODE-FLOOR-1", alert_agg, is_alert=True, sequence=3)

        # Se encolan primero dos lecturas periódicas y luego una alerta inmediata.
        q.put((PRIORITY_READING, 1, f_reading1))
        q.put((PRIORITY_READING, 2, f_reading2))
        q.put((PRIORITY_ALERT, 3, f_alert))

        first = q.get()[2]
        second = q.get()[2]
        third = q.get()[2]

        self.assertEqual(first.frame_type, ALERT)
        self.assertEqual(second.frame_type, READING)
        self.assertEqual(second.sequence, 1)
        self.assertEqual(third.sequence, 2)

    def test_build_raw_metric_frames_emits_only_raw_per_metric_with_priority(self) -> None:
        import itertools

        lecturas = [
            {
                "node_code": "NODE-FLOOR-1",
                "sensor_model": "ADXL355",
                "payload": {"rms_g": 0.42, "x_g": 0.12, "frequency_hz": 45.5},
            },
            {
                "node_code": "NODE-FLOOR-1",
                "sensor_model": "AMG8833",
                "payload": {"maximum_c": 48.2, "average_c": 26.0, "hot_pixels": 10},
            },
            {
                "node_code": "NODE-FLOOR-1",
                "sensor_model": "INA219",
                "payload": {"bus_voltage_v": 10.6, "current_ma": 420.0, "battery_low": True},
            },
        ]
        pairs = build_raw_metric_frames("NODE-FLOOR-1", lecturas, seq_iter=itertools.count(1))
        self.assertEqual(len(pairs), 8)
        by_metric = {frame.metric: (prio, frame) for prio, frame in pairs}
        # rms_g (1) = 0.42 >= 0.25 -> ALERT prioridad 0
        self.assertEqual(by_metric[1][0], PRIORITY_ALERT)
        self.assertEqual(by_metric[1][1].frame_type, ALERT)
        self.assertEqual(by_metric[1][1].value_scaled, 420)
        # x_g (2) = 0.12 < 0.25 -> READING prioridad 1
        self.assertEqual(by_metric[2][0], PRIORITY_READING)
        self.assertEqual(by_metric[2][1].frame_type, READING)
        # bus_voltage_v (14) = 10.6 <= 11.0 -> ALERT prioridad 0
        self.assertEqual(by_metric[14][0], PRIORITY_ALERT)
        self.assertEqual(by_metric[14][1].frame_type, ALERT)

    def test_ingesta_suppresses_averages_while_node_is_in_emergency(self) -> None:
        from app.datos.repositorios.bitacora_repo import BitacoraRepo
        from app.datos.repositorios.lecturas_repo import LecturasRepo
        from app.negocio.catalogo import CATALOGO_POR_DEFECTO
        from app.negocio.ingesta import ServicioIngesta

        class _FakeEntregador:
            def __init__(self) -> None:
                self.enviados_rest: list[dict] = []
                self.tiene_brigadista = False

            def enviar_rest(self, _uid: str, agregado: dict) -> bool:
                self.enviados_rest.append(agregado)
                return True

            def enviar_mqtt_pendientes(self) -> set[str]:
                return set()

            def enviar_malla(self, _uid: str, _agregado: dict) -> bool:
                return False

            def enviar_lora(self, _agregado: dict) -> bool:
                return False

        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "bridge.db")
            entregador = _FakeEntregador()
            ingesta = ServicioIngesta(
                lecturas=LecturasRepo(db),
                outbox=OutboxRepo(db),
                bitacora=BitacoraRepo(db),
                entregador=entregador,
                catalogo=CATALOGO_POR_DEFECTO,
                codigo_edificio="SB-001",
                intervalo_s=30.0,
            )
            try:
                lecturas = [
                    {
                        "event_id": "evt-emerg-1",
                        "event_type": "sensor_reading",
                        "node_id": "NODE-FLOOR-1",
                        "sensor_id": "SENSOR-NODE-FLOOR-1-accelerometer",
                        "sensor_type": "accelerometer",
                        "sensor_model": "ADXL355",
                        "generated_at": "2026-12-06T12:00:00.000+00:00",
                        "priority": "critical",
                        "payload": {
                            "x_g": 0.4,
                            "y_g": 0.3,
                            "z_g": 1.1,
                            "rms_g": 0.65,
                            "frequency_hz": 12.0,
                        },
                    }
                ]
                ingesta.ingerir(lecturas)
                tipos = [m["message_type"] for m in entregador.enviados_rest]
                self.assertEqual(tipos, ["out_of_range"])
            finally:
                db.close()

    def test_scrum_165_outbox_full_drops_oldest_normal_and_protects_alerts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "bridge.db")
            repo = OutboxRepo(db, max_pending=2)
            try:
                old_normal = {
                    "message_uid": "n-1",
                    "generated_at": "2026-12-01T00:00:00+00:00",
                    "message_type": "half_hour_summary",
                    "priority": "normal",
                }
                alert_item = {
                    "message_uid": "a-1",
                    "generated_at": "2026-12-01T00:01:00+00:00",
                    "message_type": "out_of_range",
                    "priority": "critical",
                }
                new_normal = {
                    "message_uid": "n-2",
                    "generated_at": "2026-12-01T00:02:00+00:00",
                    "message_type": "half_hour_summary",
                    "priority": "normal",
                }
                repo.save_aggregate(old_normal)
                repo.save_aggregate(alert_item)
                # Al llenarse, descarta la lectura normal más antigua (n-1) y conserva la alerta (a-1).
                self.assertTrue(repo.save_aggregate(new_normal))
                uids = [uid for uid, _, _ in repo.pending()]
                self.assertNotIn("n-1", uids)
                self.assertIn("a-1", uids)
                self.assertIn("n-2", uids)
            finally:
                db.close()

    def test_scrum_165_summary_store_full_drops_oldest_normal_and_protects_alerts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SummaryStore(Path(tmp) / "node.db")
            try:
                old_normal = {
                    "message_uid": "norm-1",
                    "generated_at": "2026-12-01T00:00:00+00:00",
                    "message_type": "half_hour_summary",
                    "priority": "normal",
                    "notes": "x" * 6000,
                }
                alert_item = {
                    "message_uid": "alert-1",
                    "generated_at": "2026-12-01T00:01:00+00:00",
                    "message_type": "out_of_range",
                    "priority": "critical",
                    "notes": "y" * 6000,
                }
                new_normal = {
                    "message_uid": "norm-2",
                    "generated_at": "2026-12-01T00:02:00+00:00",
                    "message_type": "half_hour_summary",
                    "priority": "normal",
                    "notes": "z" * 1000,
                }
                store.save_summary(old_normal, "NODE-FLOOR-1")
                store.save_summary(alert_item, "NODE-FLOOR-1")
                # Fuerza límite justo debajo del tamaño tras agregar la nueva lectura.
                store.limit_bytes = store.used_bytes() + 100
                store.save_summary(new_normal, "NODE-FLOOR-1")
                uids = {item["message_uid"] for item in store.pending_summaries()}
                self.assertNotIn("norm-1", uids)
                self.assertIn("alert-1", uids)
                self.assertIn("norm-2", uids)
            finally:
                store.close()

    def test_scrum_18_contenedor_activa_max_pending_por_defecto(self) -> None:
        import sys
        import types

        try:
            from app.core.config import Settings
        except ModuleNotFoundError:
            # Entorno local sin pydantic_settings: verificar directamente la configuración por fuente y OutboxRepo.
            config_src = (Path(__file__).resolve().parents[1] / "app" / "core" / "config.py").read_text(encoding="utf-8")
            cont_src = (Path(__file__).resolve().parents[1] / "app" / "core" / "contenedor.py").read_text(encoding="utf-8")
            self.assertIn("outbox_max_pending: int = 500", config_src)
            self.assertIn("OutboxRepo(db, max_pending=ajustes.outbox_max_pending)", cont_src)
            return

        if "paho" not in sys.modules:
            paho = types.ModuleType("paho")
            paho_mqtt = types.ModuleType("paho.mqtt")
            paho_client = types.ModuleType("paho.mqtt.client")
            paho_client.Client = object
            paho_client.MQTT_ERR_SUCCESS = 0
            sys.modules.update({"paho": paho, "paho.mqtt": paho_mqtt, "paho.mqtt.client": paho_client})

        from app.core.contenedor import crear_contenedor

        with tempfile.TemporaryDirectory() as tmp:
            ajustes = Settings(data_dir=Path(tmp))
            contenedor = crear_contenedor(ajustes)
            try:
                self.assertIsNotNone(contenedor.ingesta._outbox._max_pending)
                self.assertEqual(contenedor.ingesta._outbox._max_pending, ajustes.outbox_max_pending)
            finally:
                contenedor.cerrar()

    def test_nfr02_alert_arrives_faster_than_queued_periodic_readings(self) -> None:
        import time

        q: queue.PriorityQueue = queue.PriorityQueue()
        normal_agg = {
            "message_uid": str(uuid.uuid4()),
            "message_type": "half_hour_summary",
            "bridges": [{"node_code": "NODE-FLOOR-1", "sensors": []}],
        }
        alert_agg = {
            "message_uid": str(uuid.uuid4()),
            "message_type": "out_of_range",
            "bridges": [{
                "node_code": "NODE-FLOOR-1",
                "sensors": [{"sensor_model": "ADXL355", "data": {"rms_g": 0.5}}],
            }],
        }

        enqueued_at = time.perf_counter()
        for seq in range(1, 5):
            q.put((PRIORITY_READING, seq, _build_frame("NODE-FLOOR-1", normal_agg, is_alert=False, sequence=seq)))
        q.put((PRIORITY_ALERT, 5, _build_frame("NODE-FLOOR-1", alert_agg, is_alert=True, sequence=5)))

        latencies: dict[int, float] = {}
        while not q.empty():
            _, _, frame = q.get()
            time.sleep(0.01)
            latencies[frame.sequence] = (time.perf_counter() - enqueued_at) * 1000

        # La alerta (seq 5) debe entregarse antes que cualquiera de las lecturas periódicas encoladas (seq 1..4).
        self.assertLess(latencies[5], latencies[1])
        self.assertLess(latencies[5], 200.0)


if __name__ == "__main__":
    unittest.main()
