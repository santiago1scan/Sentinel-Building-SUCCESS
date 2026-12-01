"""Transporte REST hacia el backend central. Solo entrega; no decide nada del negocio."""

import json
import urllib.error
import urllib.request
from typing import Any


class RestClient:
    def __init__(self, base_url: str | None, path: str, timeout: float) -> None:
        self.base_url = base_url
        self.path = path
        self.timeout = timeout
        self.red_activa = True

    @property
    def configurado(self) -> bool:
        return bool(self.base_url)

    def sondear(self) -> tuple[bool, str]:
        """Comprueba si el backend responde en /health. Devuelve (alcanzable, detalle)."""
        if not self.red_activa:
            return False, "wifi_simulado_caido"
        if not self.base_url:
            return False, "Sin URL del backend"
        request = urllib.request.Request(
            self.base_url.rstrip("/") + "/health",
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=min(self.timeout, 3.0)) as response:
                if 200 <= response.status < 300:
                    return True, f"HTTP {response.status}"
                return False, f"HTTP {response.status}"
        except (OSError, urllib.error.HTTPError, urllib.error.URLError) as exc:
            return False, str(exc)

    def enviar(self, payload: dict[str, Any], token: str) -> tuple[bool, str]:
        """POST del agregado con el token del nodo. Devuelve (entregado, detalle)."""
        if not self.red_activa:
            return False, "wifi_simulado_caido"
        request = urllib.request.Request(
            self.base_url.rstrip("/") + self.path,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Node-Token": token},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8")
                if 200 <= response.status < 300:
                    return True, body
                return False, f"HTTP {response.status}: {body}"
        except (OSError, urllib.error.HTTPError, urllib.error.URLError) as exc:
            return False, str(exc)
