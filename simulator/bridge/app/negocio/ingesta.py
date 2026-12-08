"""Caso de uso principal: recibir lecturas, guardarlas, agregarlas y entregarlas.

Mismo orden que bridge_service.py: las lecturas se guardan antes de agregarlas.
"""

from __future__ import annotations

import json
import threading
from typing import TYPE_CHECKING, Any

from app.datos.repositorios.bitacora_repo import BitacoraRepo
from app.datos.repositorios.lecturas_repo import LecturasRepo
from app.datos.repositorios.outbox_repo import OutboxRepo
from app.negocio.agregacion import construir_agregados, construir_incidentes_crudos

if TYPE_CHECKING:
    from app.negocio.entrega import Entregador


class ServicioIngesta:
    def __init__(
        self,
        *,
        lecturas: LecturasRepo,
        outbox: OutboxRepo,
        bitacora: BitacoraRepo,
        entregador: Entregador,
        catalogo: dict[str, dict[str, Any]],
        codigo_edificio: str,
        intervalo_s: float,
    ) -> None:
        self._lecturas = lecturas
        self._outbox = outbox
        self._bitacora = bitacora
        self._entregador = entregador
        self._catalogo = catalogo
        self._codigo = codigo_edificio
        self._intervalo = intervalo_s
        self._secuencia = 0
        # Serializa las ingestas: evita carreras sobre la secuencia (el original no lo hacía).
        self._candado = threading.Lock()

    def ingerir(self, lecturas: list[dict[str, Any]]) -> dict[str, Any]:
        if not lecturas:
            raise ValueError("El bridge necesita al menos una lectura")

        with self._candado:
            insertadas = self._lecturas.save_readings(lecturas)
            self._secuencia += 1
            agregados = construir_agregados(
                lecturas, self._codigo, self._intervalo, self._secuencia, self._catalogo)
            incidentes = construir_incidentes_crudos(
                lecturas, self._codigo, self._intervalo, self._secuencia, self._catalogo)
            # En emergencia no se envían resúmenes/promedios para ese nodo: solo datos crudos.
            nodos_en_emergencia = {
                inc["bridges"][0]["node_code"]
                for inc in incidentes
                if inc.get("bridges")
            }
            agregados_sin_emergencia = [
                agg for agg in agregados
                if not agg.get("bridges") or agg["bridges"][0]["node_code"] not in nodos_en_emergencia
            ]
            salientes = [*incidentes, *agregados_sin_emergencia]

            en_tiempo_real: set[str] = set()
            for agregado in salientes:
                self._outbox.save_aggregate(agregado)
                if self._entregador.enviar_rest(agregado["message_uid"], agregado):
                    en_tiempo_real.add(agregado["message_uid"])

            por_mqtt = self._entregador.enviar_mqtt_pendientes()
            entregados = en_tiempo_real | por_mqtt

            por_malla: set[str] = set()
            for agregado in salientes:
                uid = agregado["message_uid"]
                if uid not in entregados and self._entregador.enviar_malla(uid, agregado):
                    por_malla.add(uid)
            entregados |= por_malla

            lora_enviados = 0
            no_entregados = [a for a in salientes if a["message_uid"] not in entregados]
            if no_entregados:
                if self._entregador.tiene_brigadista:
                    lora_enviados = self._entregador.enviar_lora_crudos(lecturas)
                else:
                    for agregado in no_entregados:
                        if self._entregador.enviar_lora(agregado):
                            lora_enviados += 1

            resultado = {
                "accepted": True,
                "raw_inserted": insertadas,
                "nodes": len(agregados),
                "raw_incidents": len(incidentes),
                "rest_realtime": len(en_tiempo_real),
                "mqtt_catch_up": len(por_mqtt),
                "lora_mesh_relay": len(por_malla),
                "lora_summary": lora_enviados,
                "storage": self.almacenamiento(),
            }
            self._bitacora.log("INFO", json.dumps(resultado, ensure_ascii=False))
            return resultado

    def drenar(self, *, now: str | None = None, limit: int = 50) -> dict[str, int]:
        """Reintenta en orden cronológico los lotes pendientes cuyo backoff ya expiró (US7 / SCRUM-66)."""
        from app.core.tiempo import now_utc

        ref_now = now or now_utc()
        with self._candado:
            rest_replayed = 0
            for uid, codificado, _intentos in self._outbox.pending(limit=limit, now=ref_now):
                payload = json.loads(codificado)
                if not payload.get("bridges"):
                    self._outbox.mark_attempt(uid, "agregado sin bridges")
                    continue
                if self._entregador.enviar_rest(uid, payload):
                    rest_replayed += 1

            por_mqtt = self._entregador.enviar_mqtt_pendientes(now=ref_now)
            return {
                "rest_replayed": rest_replayed,
                "mqtt_replayed": len(por_mqtt),
                "remaining": self._outbox.counts()["pending"],
            }

    def almacenamiento(self) -> dict[str, int]:
        return {"raw_readings": self._lecturas.count(), **self._outbox.counts()}

    def salud(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "component": "bridge",
            "nodes": self._entregador.nodos_configurados(),
            "mqtt_connected": self._entregador.estado_mqtt(),
            "storage": self.almacenamiento(),
        }

    def registrar_error(self, detalle: str) -> None:
        self._bitacora.log("ERROR", detalle)
