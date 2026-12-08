"""Configuración del bridge desde variables de entorno (prefijo SENTINEL_).

Los nombres de las variables coinciden con los que usaba bridge_service.py.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SENTINEL_", extra="ignore")

    data_dir: Path = Path("data_bridge")
    building_code: str = "SB-001"
    interval: float = 30.0
    outbox_max_pending: int = 500
    drain_interval_s: float = 5.0
    catalogo_json: str | None = None

    api_url: str | None = None
    api_path: str = "/telemetry/aggregate"
    api_timeout: float = 10.0

    node_tokens: str | None = None
    # Código del único nodo de este bridge (lo usan las gráficas). Si falta, se toma el
    # primer nodo con token, o el primero del catálogo.
    node_code: str = ""

    # Backend de consulta: ahí se registra el nodo (POST /registrations).
    consulta_url: str = ""
    consulta_timeout: float = 10.0

    mqtt_host: str | None = None
    mqtt_port: int = 1883
    mqtt_tls: bool = False
    mqtt_ca_file: str | None = None

    lora_loss_rate: float = 0.0
    lora_min_delay_ms: int = 100
    lora_max_delay_ms: int = 400
    lora_max_payload_bytes: int = 1200
    lora_seed: int | None = None
    # Destino UDP del receptor del brigadista (US24 / US25 / US26). Vacío usa solo mock local.
    lora_receiver_host: str = ""
    lora_receiver_port: int = 9200
    lora_key: str = "sentinel-simulator-shared-key"

    # Servicio independiente de malla LoRa entre nodos vecinos (US14 / US19).
    mesh_host: str = "0.0.0.0"
    mesh_port: int | None = None
    mesh_peers: str = ""
    mesh_key: str = "sentinel-mesh-shared-key"
    mesh_discovery_timeout_s: float = 0.6
    mesh_relay_timeout_s: float = 3.0
    mesh_retry_interval_s: float = 10.0

    # Firebase Authentication para la página de login. La API key y demás valores son
    # identificadores públicos del proyecto; la seguridad la aplica la verificación del token.
    firebase_api_key: str = ""
    firebase_auth_domain: str = ""
    firebase_project_id: str = ""
    firebase_app_id: str = ""
    firebase_messaging_sender_id: str = ""
    firebase_storage_bucket: str = ""
    firebase_admin_emails: str = ""


def parse_node_tokens(spec: str | None) -> dict[str, str]:
    """Parsea 'NODE-FLOOR-1=token1,NODE-FLOOR-2=token2'. Nunca muestra los tokens."""
    tokens: dict[str, str] = {}
    if not spec:
        return tokens
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        nodo, sep, token = item.partition("=")
        nodo, token = nodo.strip(), token.strip()
        if not sep or not nodo or not token:
            raise ValueError(f"Token de nodo mal formado para '{nodo or '?'}'")
        tokens[nodo] = token
    return tokens


def parse_mesh_peers(spec: str | None) -> list[tuple[str, int]]:
    """Parsea 'bridge-2:9302,bridge-3:9303' en una lista de (host, port)."""
    peers: list[tuple[str, int]] = []
    if not spec:
        return peers
    for item in spec.split(","):
        cleaned = item.strip()
        if not cleaned or ":" not in cleaned:
            continue
        host, _, port_str = cleaned.rpartition(":")
        peers.append((host.strip(), int(port_str.strip())))
    return peers


@lru_cache
def get_settings() -> Settings:
    return Settings()
