"""Decide por qué canal sale cada agregado.

Orden (igual que bridge_service.py): REST en tiempo real; MQTT para lo pendiente
(por nodo); LoRa solo como resumen cuando no hubo entrega por REST ni MQTT.
"""

import json
from typing import Any

from app.core.tiempo import now_utc
from app.datos.canales.lora_virtual import LoraCanal
from app.datos.canales.mqtt_nodos import MQTT_OK, EnlaceMqttNodo
from app.datos.canales.rest_client import RestClient
from app.datos.repositorios.bitacora_repo import BitacoraRepo
from app.datos.repositorios.outbox_repo import OutboxRepo
from app.negocio.lora_brigadista import ColaLoraBrigadista
from app.negocio.malla_vecinos import ServicioMallaVecinos
from app.negocio.resumen_lora import construir_resumen_lora


def _es_emergencia(agregado: dict[str, Any]) -> bool:
    return (
        agregado.get("message_type") == "out_of_range"
        or agregado.get("delivery_policy") == "immediate"
        or agregado.get("priority") in {"high", "critical"}
    )


class Entregador:
    def __init__(
        self,
        *,
        outbox: OutboxRepo,
        bitacora: BitacoraRepo,
        rest: RestClient,
        enlaces: dict[str, EnlaceMqttNodo],
        tokens: dict[str, str],
        lora: LoraCanal,
        malla: ServicioMallaVecinos | None = None,
        brigadista: ColaLoraBrigadista | None = None,
        nodo_propio: str = "",
    ) -> None:
        self._outbox = outbox
        self._bitacora = bitacora
        self._rest = rest
        self._enlaces = enlaces
        self._tokens = tokens
        self._lora = lora
        self._malla = malla
        self._brigadista = brigadista
        self._nodo_propio = nodo_propio
        self._ultimas: dict[str, str | None] = {
            "rest": None,
            "mqtt": None,
            "lora_mesh": None,
            "lora": None,
        }

    def asignar_malla(self, malla: ServicioMallaVecinos | None) -> None:
        self._malla = malla

    def enviar_rest(self, uid: str, agregado: dict[str, Any]) -> bool:
        if not self._rest.configurado:
            return False  # Sin API configurada no es un intento de entrega.
        nodo = agregado["bridges"][0]["node_code"]
        token = self._tokens.get(nodo)
        if token is None:
            self._outbox.mark_attempt(uid, f"sin token para {nodo}")
            return False
        saliente = {
            **agregado,
            "delivery_status": "realtime",
            "transport": "rest",
            "sent_at": now_utc(),
        }
        ok, detalle = self._rest.enviar(saliente, token)
        if ok:
            self._outbox.mark_sent(uid, "sent_rest", detalle)
            self._ultimas["rest"] = now_utc()
        else:
            self._outbox.mark_attempt(uid, detalle)
        return ok

    def enviar_rest_relay(self, agregado: dict[str, Any]) -> tuple[bool, str]:
        """Reenvía al backend un agregado recibido de un vecino usando el token propio (US17)."""
        if not self._rest.configurado:
            return False, "rest_unconfigured"
        token = self._tokens.get(self._nodo_propio)
        if not token:
            return False, f"sin token propio para {self._nodo_propio}"
        saliente = {
            **agregado,
            "delivery_status": "relayed",
            "transport": "lora_relay",
            "relayed_by": self._nodo_propio,
            "sent_at": now_utc(),
        }
        ok, detalle = self._rest.enviar(saliente, token)
        if ok:
            self._bitacora.log("INFO", f"LoRa Mesh relay entregado al backend: {agregado.get('message_uid')}")
        else:
            self._bitacora.log("WARN", f"LoRa Mesh relay falló en backend: {detalle}")
        return ok, detalle

    def enviar_relay_al_backend(self, agregado: dict[str, Any]) -> tuple[bool, str]:
        """Sube al backend un paquete recibido por malla LoRa: MQTT primero para emergencias, luego REST."""
        if _es_emergencia(agregado):
            enlace = self._enlaces.get(self._nodo_propio)
            if enlace is not None and enlace.conectado():
                saliente = {
                    **agregado,
                    "delivery_status": "relayed",
                    "transport": "lora_relay",
                    "relayed_by": self._nodo_propio,
                    "sent_at": now_utc(),
                }
                rc = enlace.publicar(saliente)
                if rc == MQTT_OK:
                    self._bitacora.log(
                        "INFO",
                        f"LoRa Mesh relay publicado por MQTT ({self._nodo_propio}): {agregado.get('message_uid')}",
                    )
                    return True, "mqtt:relayed"
                self._bitacora.log("WARN", f"LoRa Mesh relay MQTT rc={rc}; intentando REST")
        return self.enviar_rest_relay(agregado)

    def enviar_malla(self, uid: str, agregado: dict[str, Any]) -> bool:
        """Reenvía por malla LoRa solo emergencias (out_of_range / immediate); resúmenes normales quedan en SQLite."""
        if self._malla is None or not self._malla.online:
            return False
        if not _es_emergencia(agregado):
            return False
        ok, detalle = self._malla.relay_payload(agregado)
        if ok:
            self._outbox.mark_sent(uid, "sent_lora_relay", detalle)
            self._ultimas["lora_mesh"] = now_utc()
            self._bitacora.log("INFO", f"LoRa Mesh {detalle}")
        else:
            self._outbox.mark_attempt(uid, detalle)
        return ok

    def enviar_mqtt_pendientes(self) -> set[str]:
        """Publica pendientes por el canal de su nodo. Devuelve los uids entregados."""
        if not self._rest.red_activa:
            return set()
        entregados: set[str] = set()
        for uid, codificado, intentos in self._outbox.pending():
            payload = json.loads(codificado)
            if not payload.get("bridges"):
                self._outbox.mark_attempt(uid, "agregado sin bridges")
                continue
            nodo = payload["bridges"][0]["node_code"]
            enlace = self._enlaces.get(nodo)
            if enlace is None or not enlace.conectado():
                continue
            payload["delivery_status"] = "catch_up" if intentos else "realtime"
            payload["transport"] = "mqtt"
            payload["sent_at"] = now_utc()
            rc = enlace.publicar(payload)
            if rc == MQTT_OK:
                self._outbox.mark_sent(uid, "sent_mqtt", "mqtt:accepted")
                self._ultimas["mqtt"] = now_utc()
                entregados.add(uid)
            else:
                self._outbox.mark_attempt(uid, str(rc))
        return entregados

    def enviar_lora(self, agregado: dict[str, Any]) -> bool:
        if self._brigadista is not None:
            is_alert = _es_emergencia(agregado)
            frame = self._brigadista.encolar(agregado, is_alert=is_alert)
            self._ultimas["lora"] = now_utc()
            self._bitacora.log(
                "INFO",
                f"LoRa Brigadista encolado type={'ALERT' if is_alert else 'READING'} seq={frame.sequence}",
            )
            return True
        resultado = self._lora.transmitir_resumen(construir_resumen_lora(agregado))
        if resultado.success:
            self._ultimas["lora"] = now_utc()
        self._bitacora.log("INFO", f"LoRa {resultado.reason} latency_ms={resultado.latency_ms}")
        return resultado.success

    def ultimas_entregas(self) -> dict[str, str | None]:
        return dict(self._ultimas)

    def nodos_configurados(self) -> list[str]:
        return sorted(self._tokens)

    def estado_mqtt(self) -> dict[str, bool]:
        if not self._rest.red_activa:
            return {nodo: False for nodo in list(self._enlaces)}
        return {nodo: enlace.conectado() for nodo, enlace in list(self._enlaces.items())}
