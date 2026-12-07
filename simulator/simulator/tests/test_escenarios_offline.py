"""Pruebas unitarias de escenarios de simulación y escenarios offline (SCRUM-61, SCRUM-63, SCRUM-87)."""

from __future__ import annotations

import threading
import time
import unittest
from typing import Any

from app.datos.cliente_bridge import ClienteBridge
from app.negocio.simulacion import ControladorSimulacion


class _FakeClienteBridge(ClienteBridge):
    def __init__(self) -> None:
        super().__init__("http://bridge:8766", 2.0)
        self.lotes: list[list[dict[str, Any]]] = []
        self.cambios_red: list[tuple[str, bool]] = []
        self.lock = threading.Lock()

    def cambiar_red(self, node_id: str, online: bool) -> bool:
        with self.lock:
            self.cambios_red.append((node_id, online))
        return True

    def enviar_lecturas(self, lecturas: list[dict[str, Any]]) -> dict[str, Any]:
        with self.lock:
            self.lotes.append(list(lecturas))
        return {
            "accepted": True,
            "raw_inserted": len(lecturas),
            "nodes": len({r["node_id"] for r in lecturas}),
            "rest_realtime": 1,
            "mqtt_catch_up": 0,
            "lora_summary": 0,
            "storage": {"raw_readings": len(lecturas), "pending": 0, "sent": 1},
        }

    def estado(self, timeout: float = 2.0) -> dict[str, Any]:
        return {"status": "ok", "storage": {"raw_readings": 0, "pending": 0, "sent": 0}}


class EscenariosOfflineTest(unittest.TestCase):
    def test_scrum_61_total_blackout_activates_power_failure_on_all_nodes(self) -> None:
        cliente = _FakeClienteBridge()
        ctrl = ControladorSimulacion(
            nodos=["NODE-FLOOR-1", "NODE-FLOOR-2"],
            intervalo_s=0.2,
            cliente=cliente,
            semilla=7,
        )
        ctrl.iniciar()
        try:
            resp = ctrl.iniciar_escenario_desde({"scenario": "total_blackout", "nodes": []})
            self.assertTrue(resp["ok"])
            time.sleep(0.7)
            fallos = ctrl.fallos()
            self.assertIn("power_monitor", fallos["anomalias"]["NODE-FLOOR-1"])
            self.assertIn("power_monitor", fallos["anomalias"]["NODE-FLOOR-2"])
            # Verifica que se generaron lecturas críticas de energía en ambos nodos.
            criticos = [
                r["node_id"]
                for lote in cliente.lotes
                for r in lote
                if r["sensor_type"] == "power_monitor" and r["priority"] != "normal"
            ]
            self.assertIn("NODE-FLOOR-1", criticos)
            self.assertIn("NODE-FLOOR-2", criticos)
        finally:
            ctrl.detener()

    def test_scrum_63_intermittent_network_cycles_offline_and_restores(self) -> None:
        cliente = _FakeClienteBridge()
        ctrl = ControladorSimulacion(
            nodos=["NODE-FLOOR-1", "NODE-FLOOR-2"],
            intervalo_s=0.2,
            cliente=cliente,
            semilla=11,
        )
        ctrl.iniciar()
        try:
            # Ejecuta el bucle intermitente con ciclo corto (0.15s) y duración 1s.
            ctrl._token_escenario += 1
            tok = ctrl._token_escenario
            ctrl._escenario = {"name": "intermittent_network", "token": tok, "pairs": []}
            ctrl._ejecutar_intermitente(["NODE-FLOOR-1"], duracion_s=1, token=tok, ciclo_s=0.15)

            eventos = [e["detail"] for e in ctrl._eventos if "Intermittent network cycle" in e["detail"]]
            self.assertTrue(any("offline" in d for d in eventos))
            self.assertTrue(any("online" in d for d in eventos))
            # Verifica cortes reales de red en el bridge y restauración final (online=True).
            self.assertIn(("NODE-FLOOR-1", False), cliente.cambios_red)
            self.assertEqual(cliente.cambios_red[-1], ("NODE-FLOOR-1", True))
        finally:
            ctrl.detener()

    def test_network_outage_cuts_and_restores_bridge_wifi(self) -> None:
        cliente = _FakeClienteBridge()
        ctrl = ControladorSimulacion(
            nodos=["NODE-FLOOR-1", "NODE-FLOOR-2"],
            intervalo_s=0.2,
            cliente=cliente,
            semilla=19,
        )
        ctrl.iniciar()
        try:
            resp = ctrl.iniciar_escenario_desde({"scenario": "network_outage", "nodes": ["NODE-FLOOR-1"]})
            self.assertTrue(resp["ok"])
            time.sleep(0.25)
            self.assertIn(("NODE-FLOOR-1", False), cliente.cambios_red)
            ctrl.detener_escenario()
            self.assertEqual(cliente.cambios_red[-1], ("NODE-FLOOR-1", True))
        finally:
            ctrl.detener()

    def test_scrum_87_fire_and_earthquake_generate_expected_anomalies(self) -> None:
        cliente = _FakeClienteBridge()
        ctrl = ControladorSimulacion(
            nodos=["NODE-FLOOR-1", "NODE-FLOOR-2"],
            intervalo_s=0.2,
            cliente=cliente,
            semilla=13,
        )
        ctrl.iniciar()
        try:
            self.assertTrue(ctrl.iniciar_escenario_desde({"scenario": "fire", "nodes": ["NODE-FLOOR-1"]})["ok"])
            time.sleep(0.6)
            self.assertIn("thermal_array", ctrl.fallos()["anomalias"]["NODE-FLOOR-1"])
            self.assertIn("gas_environmental", ctrl.fallos()["anomalias"]["NODE-FLOOR-1"])

            self.assertTrue(ctrl.iniciar_escenario_desde({"scenario": "earthquake", "nodes": ["NODE-FLOOR-2"]})["ok"])
            time.sleep(0.5)
            self.assertIn("accelerometer", ctrl.fallos()["anomalias"]["NODE-FLOOR-2"])
        finally:
            ctrl.detener()

    def test_timed_scenario_uses_emergency_cadence_and_recovers_immediately(self) -> None:
        cliente = _FakeClienteBridge()
        ctrl = ControladorSimulacion(
            nodos=["NODE-FLOOR-1"],
            intervalo_s=30.0,
            intervalo_emergencia_s=0.25,
            cliente=cliente,
            semilla=29,
        )
        # Verifica que el valor por defecto del intervalo de emergencia es 14 s.
        ctrl_default = ControladorSimulacion(nodos=["NODE-FLOOR-1"], intervalo_s=30.0, cliente=cliente)
        self.assertEqual(ctrl_default.intervalo_emergencia_s, 14.0)

        ctrl.iniciar()
        try:
            time.sleep(0.1)
            envios_iniciales = len(cliente.lotes)
            resp = ctrl.iniciar_escenario_desde(
                {"scenario": "earthquake", "nodes": ["NODE-FLOOR-1"], "duration_s": 1}
            )
            self.assertTrue(resp["ok"])
            # Durante 1 s con cadencia de emergencia de 0.25 s deben salir múltiples ciclos crudos.
            time.sleep(0.65)
            self.assertGreaterEqual(len(cliente.lotes) - envios_iniciales, 2)
            # Al terminar el temporizador (1 s) debe limpiarse y mandar lectura normal sin esperar 30 s.
            time.sleep(0.75)
            self.assertIsNone(ctrl.estado()["scenario"])
            ultima_lectura = cliente.lotes[-1]
            self.assertTrue(all(ev["priority"] == "normal" for ev in ultima_lectura))
        finally:
            ctrl.detener()

    def test_simultaneous_scenarios_across_floors_and_individual_stop(self) -> None:
        cliente = _FakeClienteBridge()
        ctrl = ControladorSimulacion(
            nodos=["NODE-FLOOR-1", "NODE-FLOOR-2"],
            intervalo_s=0.2,
            cliente=cliente,
            semilla=31,
        )
        ctrl.iniciar()
        try:
            self.assertTrue(ctrl.iniciar_escenario_desde({"scenario": "fire", "nodes": ["NODE-FLOOR-1"]})["ok"])
            self.assertTrue(ctrl.iniciar_escenario_desde({"scenario": "network_outage", "nodes": ["NODE-FLOOR-1"]})["ok"])
            self.assertTrue(ctrl.iniciar_escenario_desde({"scenario": "power_failure", "nodes": ["NODE-FLOOR-2"]})["ok"])
            time.sleep(0.5)

            activos = {s["name"] for s in ctrl.estado()["scenarios"]}
            self.assertEqual(activos, {"fire", "network_outage", "power_failure"})
            anomalias = ctrl.fallos()["anomalias"]
            self.assertIn("thermal_array", anomalias["NODE-FLOOR-1"])
            self.assertIn("gas_environmental", anomalias["NODE-FLOOR-1"])
            self.assertIn("power_monitor", anomalias["NODE-FLOOR-2"])
            self.assertNotIn("power_monitor", anomalias["NODE-FLOOR-1"])

            # Detener solo fire mantiene network_outage y power_failure activos.
            ctrl.detener_escenario("fire")
            activos_despues = {s["name"] for s in ctrl.estado()["scenarios"]}
            self.assertEqual(activos_despues, {"network_outage", "power_failure"})
            self.assertEqual(ctrl.fallos()["anomalias"]["NODE-FLOOR-1"], [])
            self.assertIn("power_monitor", ctrl.fallos()["anomalias"]["NODE-FLOOR-2"])

            # Detener todo restaura red y limpia todos los pisos.
            ctrl.detener_escenario()
            self.assertEqual(ctrl.estado()["scenarios"], [])
            self.assertEqual(cliente.cambios_red[-1], ("NODE-FLOOR-1", True))
        finally:
            ctrl.detener()


if __name__ == "__main__":
    unittest.main()
