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
from app.negocio.lora_brigadista import PRIORITY_ALERT, PRIORITY_READING, _build_frame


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


if __name__ == "__main__":
    unittest.main()
