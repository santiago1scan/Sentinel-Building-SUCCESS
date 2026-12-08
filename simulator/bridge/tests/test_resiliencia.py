"""Pruebas unitarias de resiliencia del bridge (SCRUM-11/69/89 y SCRUM-13/66/88)."""

from __future__ import annotations

import logging
import sqlite3
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Permite ejecutar esta suite con stdlib unittest incluso sin paho-mqtt instalado localmente.
if "paho" not in sys.modules:
    _paho = types.ModuleType("paho")
    _paho_mqtt = types.ModuleType("paho.mqtt")
    _paho_client = types.ModuleType("paho.mqtt.client")
    _paho_client.Client = object
    _paho_client.MQTT_ERR_SUCCESS = 0
    sys.modules.update({"paho": _paho, "paho.mqtt": _paho_mqtt, "paho.mqtt.client": _paho_client})

from app.datos.canales.lora_virtual import LoraCanal
from app.datos.db import Database
from app.datos.repositorios.bitacora_repo import BitacoraRepo
from app.datos.repositorios.lecturas_repo import LecturasRepo
from app.datos.repositorios.outbox_repo import OutboxRepo
from app.datos.repositorios.sqlite_store import StorageWriteError
from app.negocio.catalogo import CATALOGO_POR_DEFECTO
from app.negocio.entrega import Entregador
from app.negocio.ingesta import ServicioIngesta


class _FakeRestClient:
    """Cliente REST en memoria con toggle online/offline y registro de envíos."""

    def __init__(self, *, online: bool = False) -> None:
        self.online = online
        self.configurado = True
        self.red_activa = online
        self.enviados: list[dict[str, Any]] = []
        self.rechazos = 0

    def set_online(self, online: bool) -> None:
        self.online = online
        self.red_activa = online

    def enviar(self, payload: dict[str, Any], token: str) -> tuple[bool, str]:
        if not self.online:
            self.rechazos += 1
            return False, "HTTP Error 503: Service Unavailable"
        self.enviados.append(payload)
        return True, "202 Accepted"


def _lectura(event_id: str, generated_at: str, *, node: str = "NODE-FLOOR-1", rms: float = 0.05) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "event_type": "sensor_reading",
        "node_id": node,
        "sensor_id": f"SENSOR-{node}-ADXL355",
        "sensor_type": "accelerometer",
        "sensor_model": "ADXL355",
        "generated_at": generated_at,
        "priority": "critical" if rms >= 0.25 else "normal",
        "payload": {"x_g": 0.01, "y_g": 0.02, "z_g": 1.0, "rms_g": rms, "frequency_hz": 12.0},
    }


def _armar_ingesta(db: Database, rest: _FakeRestClient, *, base_backoff_s: float = 2.0) -> tuple[ServicioIngesta, OutboxRepo, BitacoraRepo]:
    lecturas = LecturasRepo(db)
    outbox = OutboxRepo(db, max_pending=500, base_backoff_s=base_backoff_s, max_backoff_s=60.0)
    bitacora = BitacoraRepo(db)
    lora = LoraCanal(loss_rate=0.0, min_delay_ms=0, max_delay_ms=0, max_payload_bytes=1200, seed=1)
    entregador = Entregador(
        rest=rest,
        enlaces={},
        tokens={"NODE-FLOOR-1": "tok-1"},
        lora=lora,
        outbox=outbox,
        bitacora=bitacora,
        nodo_propio="NODE-FLOOR-1",
    )
    ingesta = ServicioIngesta(
        lecturas=lecturas,
        outbox=outbox,
        bitacora=bitacora,
        entregador=entregador,
        catalogo=CATALOGO_POR_DEFECTO,
        codigo_edificio="SB-001",
        intervalo_s=30.0,
    )
    return ingesta, outbox, bitacora


class BridgeResilienciaTest(unittest.TestCase):
    def test_scrum_89_retiene_eventos_offline_y_sobrevive_reinicio_hasta_reconectar(self) -> None:
        """US5 / SCRUM-89: eventos generados offline se retienen en SQLite y permanecen tras reconectar."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "bridge.db"
            db1 = Database(db_path)
            try:
                rest = _FakeRestClient(online=False)
                ingesta, outbox, _ = _armar_ingesta(db1, rest, base_backoff_s=0.0)
                ingesta.ingerir([_lectura("evt-1", "2026-12-07T10:00:00+00:00", rms=0.05)])
                self.assertEqual(outbox.counts()["pending"], 1)
                self.assertEqual(len(rest.enviados), 0)
            finally:
                db1.close()

            # Simula reinicio del nodo y recuperación de red.
            db2 = Database(db_path)
            try:
                rest2 = _FakeRestClient(online=True)
                ingesta2, outbox2, _ = _armar_ingesta(db2, rest2, base_backoff_s=0.0)
                self.assertEqual(outbox2.counts()["pending"], 1)
                res = ingesta2.drenar(now="2099-01-01T00:00:00+00:00")
                self.assertEqual(res["rest_replayed"], 1)
                self.assertEqual(res["remaining"], 0)
                self.assertEqual(outbox2.counts()["sent"], 1)
            finally:
                db2.close()

    def test_scrum_69_fallo_de_escritura_loguea_error_y_deja_lote_anterior_intacto(self) -> None:
        """US5 / SCRUM-69: ante error de escritura SQLite, aplica rollback, loguea error y preserva el lote previo."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "bridge.db")
            try:
                outbox = OutboxRepo(db, max_pending=50)
                lote_previo = {
                    "message_uid": "prev-batch-1",
                    "generated_at": "2026-12-07T10:00:00+00:00",
                    "priority": "normal",
                    "bridges": [],
                }
                self.assertTrue(outbox.save_aggregate(lote_previo))

                # Trigger SQLite que simula fallo de disco/escritura en el siguiente INSERT.
                db.con.execute(
                    """CREATE TRIGGER fail_next_insert BEFORE INSERT ON aggregate_outbox
                       WHEN NEW.message_uid = 'corrupt-batch'
                       BEGIN SELECT RAISE(ABORT, 'disk I/O error'); END;"""
                )
                db.con.commit()

                with self.assertLogs("app.datos.repositorios.outbox_repo", level=logging.ERROR) as cm:
                    with self.assertRaises(StorageWriteError):
                        outbox.save_aggregate({
                            "message_uid": "corrupt-batch",
                            "generated_at": "2026-12-07T10:01:00+00:00",
                            "priority": "normal",
                            "bridges": [],
                        })

                self.assertTrue(any("disk I/O error" in m for m in cm.output))
                pendientes = outbox.pending(include_delayed=True)
                self.assertEqual([uid for uid, _, _ in pendientes], ["prev-batch-1"])
            finally:
                db.close()

    def test_scrum_66_rechazo_del_servidor_aplica_backoff_incremental_y_loguea_fallos(self) -> None:
        """US7 / SCRUM-66: rechazo del servidor central reintenta con backoff exponencial y loguea cada intento."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "bridge.db")
            try:
                rest = _FakeRestClient(online=False)
                ingesta, outbox, _ = _armar_ingesta(db, rest, base_backoff_s=2.0)

                lote = {
                    "message_uid": "batch-backoff-1",
                    "generated_at": "2026-12-07T10:00:00+00:00",
                    "priority": "normal",
                    "bridges": [{"node_code": "NODE-FLOOR-1", "sensors": []}],
                }
                outbox.save_aggregate(lote)

                t0 = datetime(2026, 12, 7, 10, 0, 0, tzinfo=timezone.utc)
                # Primer fallo: backoff = 2s
                d1 = outbox.mark_attempt("batch-backoff-1", "HTTP 503", now_dt=t0)
                self.assertEqual(d1, 2.0)
                # Antes de t0 + 2s NO debe aparecer listo para reintento.
                self.assertEqual(outbox.pending(now=(t0 + timedelta(seconds=1)).isoformat()), [])
                # Al pasar 2s sí aparece listo.
                self.assertEqual(len(outbox.pending(now=(t0 + timedelta(seconds=2)).isoformat())), 1)

                # Segundo fallo: backoff = 4s
                d2 = outbox.mark_attempt("batch-backoff-1", "HTTP 503", now_dt=t0 + timedelta(seconds=2))
                self.assertEqual(d2, 4.0)
                # Tercer fallo: backoff = 8s
                d3 = outbox.mark_attempt("batch-backoff-1", "HTTP 503", now_dt=t0 + timedelta(seconds=6))
                self.assertEqual(d3, 8.0)

                # Al drenar mientras el backend rechaza, registra el fallo en bridge_log.
                ingesta.drenar(now=(t0 + timedelta(seconds=20)).isoformat())
                rows = db.con.execute("SELECT level, detail FROM bridge_log").fetchall()
                self.assertTrue(
                    any(level == "WARN" and "batch-backoff-1" in detail and "reintento en" in detail for level, detail in rows)
                )
            finally:
                db.close()

    def test_scrum_88_replay_cronologico_al_recuperar_red_sin_duplicados(self) -> None:
        """US7 / SCRUM-88: al recuperar red, drena lotes en orden cronológico estricto sin duplicar."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "bridge.db")
            try:
                rest = _FakeRestClient(online=False)
                ingesta, outbox, _ = _armar_ingesta(db, rest, base_backoff_s=1.0)

                # Se guardan desordenados en SQLite para verificar orden estricto por generated_at ASC.
                for uid, ts in [
                    ("b-3", "2026-12-07T10:03:00+00:00"),
                    ("b-1", "2026-12-07T10:01:00+00:00"),
                    ("b-2", "2026-12-07T10:02:00+00:00"),
                ]:
                    outbox.save_aggregate({
                        "message_uid": uid,
                        "generated_at": ts,
                        "priority": "normal",
                        "bridges": [{"node_code": "NODE-FLOOR-1", "sensors": []}],
                    })

                # Recupera red y drena.
                rest.set_online(True)
                res1 = ingesta.drenar(now="2026-12-07T10:10:00+00:00")
                self.assertEqual(res1["rest_replayed"], 3)
                self.assertEqual(res1["remaining"], 0)
                self.assertEqual([p["message_uid"] for p in rest.enviados], ["b-1", "b-2", "b-3"])

                # Segundo drenaje no debe duplicar ningún envío.
                res2 = ingesta.drenar(now="2026-12-07T10:11:00+00:00")
                self.assertEqual(res2["rest_replayed"], 0)
                self.assertEqual(len(rest.enviados), 3)
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
