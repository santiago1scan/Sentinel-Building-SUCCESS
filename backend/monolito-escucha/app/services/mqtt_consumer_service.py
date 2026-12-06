"""MQTT Consumer Service - Listen to sensor telemetry from MQTT broker."""
import json
import logging
import ssl
import threading
from typing import Callable

import paho.mqtt.client as mqtt

from app.services.DTOS.telemetry_dto import TelemetryAggregateDTO
from app.services.mqtt_topics import (
    AGGREGATE_SUBSCRIPTION,
    bridges_belong_to_node,
    parse_aggregate_topic,
)

logger = logging.getLogger(__name__)

ACCEPTED_MESSAGE_TYPES = frozenset({"telemetry_aggregate", "out_of_range", "half_hour_summary"})


class MQTTConsumerService:
    """Service to consume telemetry messages from MQTT broker."""

    def __init__(
        self,
        broker_host: str = "localhost",
        broker_port: int = 1883,
        client_id: str = "sentinel-monolito-escucha",
        username: str | None = None,
        password: str | None = None,
        use_tls: bool = False,
        ca_file: str | None = None,
    ):
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.client_id = client_id
        self.username = username
        self.password = password
        self.use_tls = use_tls
        self.ca_file = ca_file
        self.client = None
        self.is_running = False
        self.message_handler: Callable[[TelemetryAggregateDTO], None] | None = None
        self.connection_thread: threading.Thread | None = None

    def set_message_handler(self, handler: Callable[[TelemetryAggregateDTO], None]) -> None:
        """Set the callback function to handle incoming messages."""
        self.message_handler = handler

    def _on_connect(
        self, client: mqtt.Client, userdata: dict, flags: dict, rc: int
    ) -> None:
        """Callback for when the client connects to the broker."""
        if rc == 0:
            logger.info(f"✅ Conectado a MQTT broker en {self.broker_host}:{self.broker_port}")
            client.subscribe(AGGREGATE_SUBSCRIPTION, qos=1)
            logger.info(f"📡 Suscrito a: {AGGREGATE_SUBSCRIPTION}")
        else:
            # rc 4 = usuario o contraseña incorrectos, rc 5 = no autorizado (cuenta del consumidor).
            logger.error(f"❌ Error conectando a MQTT broker: código {rc}")

    def _on_message(self, client: mqtt.Client, userdata: dict, msg: mqtt.MQTTMessage) -> None:
        """Callback for when a message is received."""
        try:
            topic = msg.topic
            payload = msg.payload.decode("utf-8")

            logger.debug(f"📨 Mensaje recibido en: {topic}")

            # El nodo se identifica por el topic, que el broker controla por ACL.
            topic_parts = parse_aggregate_topic(topic)
            if topic_parts is None:
                logger.warning(f"⚠️  Topic no válido para telemetría: {topic}")
                return
            topic_building_code, topic_node_code = topic_parts

            # Parse JSON payload
            try:
                data = json.loads(payload)
            except json.JSONDecodeError as e:
                logger.warning(f"⚠️  No se pudo parsear JSON en {topic}: {e}")
                return

            # Acepta telemetría estándar, emergencias out_of_range y resúmenes half_hour_summary.
            if data.get("message_type") not in ACCEPTED_MESSAGE_TYPES:
                logger.debug(f"⏭️  Ignorando mensaje de tipo: {data.get('message_type')}")
                return

            # Convert to DTO
            try:
                telemetry = TelemetryAggregateDTO(**data)
            except Exception as e:
                logger.warning(f"⚠️  Error al convertir a DTO: {e}")
                return

            # Un nodo solo puede reportar sus propios bridges, salvo relay LoRa del mismo edificio.
            own_bridges = bridges_belong_to_node((b.node_code for b in telemetry.bridges), topic_node_code)
            same_building_relay = (
                telemetry.transport == "lora_relay"
                and telemetry.building_code == topic_building_code
            )
            if not own_bridges and not same_building_relay:
                logger.warning(
                    f"⚠️  Payload con bridges ajenos al topic del nodo {topic_node_code}: {topic}"
                )
                return

            if same_building_relay and not telemetry.relayed_by:
                telemetry = telemetry.model_copy(update={"relayed_by": topic_node_code})

            # Call handler if set
            if self.message_handler:
                try:
                    # Run handler in a separate thread to avoid blocking MQTT thread
                    handler_thread = threading.Thread(
                        target=self._run_handler, args=(telemetry,), daemon=True
                    )
                    handler_thread.start()
                except Exception as e:
                    logger.error(f"❌ Error ejecutando handler: {e}")

        except Exception as e:
            logger.error(f"❌ Error procesando mensaje MQTT: {e}")

    def _run_handler(self, telemetry: TelemetryAggregateDTO) -> None:
        """Run the message handler in a separate thread."""
        try:
            if self.message_handler:
                self.message_handler(telemetry)
                logger.debug(
                    f"✅ Mensaje procesado: {telemetry.message_uid} "
                    f"({len(telemetry.bridges)} bridges)"
                )
        except Exception as e:
            logger.error(f"❌ Error en handler: {e}")

    def _on_disconnect(
        self, client: mqtt.Client, userdata: dict, rc: int
    ) -> None:
        """Callback for when the client disconnects from the broker."""
        if rc != 0:
            logger.warning(f"⚠️  Desconexión inesperada de MQTT: código {rc}")
        else:
            logger.info("🔌 Desconectado de MQTT broker")

    def _on_subscribe(
        self, client: mqtt.Client, userdata: dict, mid: int, granted_qos: tuple
    ) -> None:
        """Callback for when subscription is confirmed."""
        logger.info(f"✅ Suscripción confirmada con QoS: {granted_qos}")

    def _on_log(self, client: mqtt.Client, userdata: dict, level: int, buf: str) -> None:
        """Callback for MQTT library logs."""
        if level <= mqtt.MQTT_LOG_WARNING:
            logger.debug(f"MQTT: {buf}")

    def _configure_security(self, client: mqtt.Client) -> None:
        """Credenciales y TLS del consumidor. Con TLS el certificado del broker se valida siempre."""
        if self.username and self.password:
            client.username_pw_set(self.username, self.password)
        if self.use_tls:
            client.tls_set(ca_certs=self.ca_file, cert_reqs=ssl.CERT_REQUIRED)

    def start(self) -> None:
        """Start the MQTT consumer service."""
        if self.is_running:
            logger.warning("⚠️  El servicio MQTT ya está en ejecución")
            return

        try:
            self.client = mqtt.Client(client_id=self.client_id)
            self.client.on_connect = self._on_connect
            self.client.on_message = self._on_message
            self.client.on_disconnect = self._on_disconnect
            self.client.on_subscribe = self._on_subscribe
            self.client.on_log = self._on_log

            self._configure_security(self.client)

            logger.info(f"🔌 Conectando a MQTT broker en {self.broker_host}:{self.broker_port}...")
            self.client.connect(self.broker_host, self.broker_port, keepalive=60)

            # Start the MQTT network loop in a background thread
            self.connection_thread = threading.Thread(
                target=self.client.loop_forever, daemon=True
            )
            self.connection_thread.start()

            self.is_running = True
            logger.info("✅ Servicio MQTT Consumer iniciado")

        except Exception as e:
            logger.error(f"❌ Error iniciando MQTT Consumer: {e}")
            self.is_running = False

    def stop(self) -> None:
        """Stop the MQTT consumer service."""
        if not self.is_running:
            return

        try:
            if self.client:
                self.client.disconnect()
                self.client.loop_stop()
            self.is_running = False
            logger.info("✅ Servicio MQTT Consumer detenido")
        except Exception as e:
            logger.error(f"❌ Error deteniendo MQTT Consumer: {e}")
