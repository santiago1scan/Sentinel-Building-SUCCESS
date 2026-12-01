"""Único canal de salida del simulador: uno o varios bridges, por HTTP.

Si se configura `urls_por_nodo`, cada lectura se enruta al bridge correspondiente a su
`node_id` (ej. NODE-FLOOR-1 -> http://bridge:8766, NODE-FLOOR-2 -> http://bridge-2:8766).
"""

import json
import urllib.error
import urllib.request
from collections import defaultdict
from typing import Any


class ClienteBridgeError(Exception):
    """El bridge no respondió o rechazó la petición."""


class ClienteBridge:
    def __init__(
        self,
        base_url: str,
        timeout: float,
        urls_por_nodo: dict[str, str] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.urls_por_nodo = {k: v.rstrip("/") for k, v in (urls_por_nodo or {}).items()}

    def _url_para(self, node_id: str | None) -> str:
        if node_id and node_id in self.urls_por_nodo:
            return self.urls_por_nodo[node_id]
        return self.base_url

    def _post_lecturas(self, url: str, lecturas: list[dict[str, Any]]) -> dict[str, Any]:
        peticion = urllib.request.Request(
            url + "/v1/readings",
            data=json.dumps({"readings": lecturas}, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(peticion, timeout=self.timeout) as respuesta:
                return json.loads(respuesta.read().decode("utf-8"))
        except (OSError, urllib.error.HTTPError, urllib.error.URLError, json.JSONDecodeError) as exc:
            raise ClienteBridgeError(f"{url}: {exc}") from exc

    def enviar_lecturas(self, lecturas: list[dict[str, Any]]) -> dict[str, Any]:
        """POST /v1/readings enrutando cada nodo a su bridge correspondiente."""
        if not self.urls_por_nodo:
            return self._post_lecturas(self.base_url, lecturas)

        por_url: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for lectura in lecturas:
            por_url[self._url_para(lectura.get("node_id"))].append(lectura)

        totales = {
            "accepted": True,
            "raw_inserted": 0,
            "nodes": 0,
            "rest_realtime": 0,
            "mqtt_catch_up": 0,
            "lora_mesh_relay": 0,
            "lora_summary": 0,
            "storage": {"raw_readings": 0, "pending": 0, "sent": 0},
        }
        errores: list[str] = []
        ok_count = 0
        for url, lote in por_url.items():
            try:
                resp = self._post_lecturas(url, lote)
                ok_count += 1
                for campo in (
                    "raw_inserted", "nodes", "rest_realtime",
                    "mqtt_catch_up", "lora_mesh_relay", "lora_summary",
                ):
                    totales[campo] += int(resp.get(campo, 0))
                st = resp.get("storage") or {}
                for k in ("raw_readings", "pending", "sent"):
                    totales["storage"][k] += int(st.get(k, 0))
            except ClienteBridgeError as exc:
                errores.append(str(exc))

        if ok_count == 0 and errores:
            raise ClienteBridgeError("; ".join(errores))
        return totales

    def _urls_unicas(self) -> list[str]:
        if not self.urls_por_nodo:
            return [self.base_url]
        return list(dict.fromkeys(self.urls_por_nodo.values()))

    def cambiar_red(self, node_id: str, online: bool) -> bool:
        """POST /api/red al bridge del nodo para simular pérdida o recuperación de Wi-Fi."""
        url = self._url_para(node_id)
        peticion = urllib.request.Request(
            url + "/api/red",
            data=json.dumps({"online": bool(online)}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(peticion, timeout=self.timeout) as respuesta:
                return 200 <= respuesta.status < 300
        except (OSError, urllib.error.HTTPError, urllib.error.URLError):
            return False

    def estado(self, timeout: float = 2.0) -> dict[str, Any] | None:
        """GET /health de todos los bridges configurados, sumando sus métricas."""
        storage = {"raw_readings": 0, "pending": 0, "sent": 0}
        nodes: list[str] = []
        mqtt_connected: dict[str, bool] = {}
        ok = 0
        for url in self._urls_unicas():
            try:
                with urllib.request.urlopen(url + "/health", timeout=timeout) as respuesta:
                    datos = json.loads(respuesta.read().decode("utf-8"))
                    ok += 1
                    st = datos.get("storage") or {}
                    for k in ("raw_readings", "pending", "sent"):
                        storage[k] += int(st.get(k, 0))
                    nodes.extend(datos.get("nodes") or [])
                    mqtt_connected.update(datos.get("mqtt_connected") or {})
            except (OSError, urllib.error.HTTPError, urllib.error.URLError, json.JSONDecodeError):
                continue
        if ok == 0:
            return None
        return {
            "status": "ok",
            "component": "bridge",
            "nodes": sorted(set(nodes)),
            "mqtt_connected": mqtt_connected,
            "storage": storage,
        }
