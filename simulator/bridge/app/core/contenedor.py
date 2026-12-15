"""Ensambla las capas: base de datos, repositorios, canales y servicios."""

from dataclasses import dataclass

from app.core.config import Settings, parse_mesh_peers, parse_node_tokens
from app.datos.canales.consulta_client import ConsultaClient
from app.datos.canales.lora_virtual import LoraCanal
from app.datos.canales.mqtt_nodos import EnlaceMqttNodo, topico_nodo
from app.datos.canales.rest_client import RestClient
from app.datos.db import Database
from app.datos.repositorios.bitacora_repo import BitacoraRepo
from app.datos.repositorios.graficas_repo import GraficasRepo
from app.datos.repositorios.lecturas_repo import LecturasRepo
from app.datos.repositorios.outbox_repo import OutboxRepo
from app.datos.repositorios.plano_repo import PlanoRepo
from app.datos.repositorios.registro_repo import RegistroRepo
from app.negocio.catalogo import cargar_catalogo
from app.negocio.catalogo_sensores import ServicioCatalogoSensores
from app.negocio.conectividad import ServicioConectividad
from app.negocio.drenaje import Drenador
from app.negocio.entrega import Entregador
from app.negocio.graficas import ServicioGraficas
from app.negocio.ingesta import ServicioIngesta
from app.negocio.lora_brigadista import ColaLoraBrigadista
from app.negocio.malla_vecinos import ServicioMallaVecinos
from app.negocio.plano import ServicioPlano
from app.negocio.registro_nodo import ServicioRegistro


@dataclass
class Contenedor:
    db: Database
    ingesta: ServicioIngesta
    enlaces: dict[str, EnlaceMqttNodo]
    graficas: ServicioGraficas
    registro: ServicioRegistro
    conectividad: ServicioConectividad
    plano: ServicioPlano
    catalogo_sensores: ServicioCatalogoSensores
    malla: ServicioMallaVecinos | None = None
    brigadista: ColaLoraBrigadista | None = None
    drenador: Drenador | None = None

    def cerrar(self) -> None:
        if self.drenador is not None:
            self.drenador.detener()
        if self.brigadista is not None:
            self.brigadista.close()
        if self.malla is not None:
            self.malla.close()
        for enlace in list(self.enlaces.values()):
            enlace.cerrar()
        self.db.close()


def _crear_enlace(ajustes: Settings, nodo: str, token: str) -> EnlaceMqttNodo:
    return EnlaceMqttNodo(
        nodo=nodo, token=token,
        topico=topico_nodo(ajustes.building_code, nodo),
        host=ajustes.mqtt_host, port=ajustes.mqtt_port,
        tls=ajustes.mqtt_tls, ca_file=ajustes.mqtt_ca_file,
    )


def crear_contenedor(ajustes: Settings) -> Contenedor:
    db = Database(ajustes.data_dir / "bridge_local.db")
    bitacora = BitacoraRepo(db)
    outbox = OutboxRepo(db, max_pending=ajustes.outbox_max_pending)
    registro_repo = RegistroRepo(db)
    tokens = parse_node_tokens(ajustes.node_tokens)
    # La credencial obtenida por el registro manda sobre la que venga del entorno.
    tokens.update(registro_repo.credenciales())
    catalogo = cargar_catalogo(ajustes.catalogo_json)

    enlaces: dict[str, EnlaceMqttNodo] = {}
    if not ajustes.mqtt_host:
        bitacora.log("WARN", "MQTT deshabilitado: falta SENTINEL_MQTT_HOST")
    else:
        for nodo, token in tokens.items():
            enlaces[nodo] = _crear_enlace(ajustes, nodo, token)
        bitacora.log("INFO", f"MQTT por nodo configurado: {', '.join(sorted(enlaces))}")

    entregador_ref: list[Entregador | None] = [None]

    def aplicar_credencial(codigo: str, token: str) -> None:
        """Usa el token recién obtenido en REST y MQTT sin reiniciar el bridge."""
        tokens[codigo] = token  # el Entregador lee este mismo diccionario
        if entregador_ref[0] is not None:
            entregador_ref[0].reiniciar_estado_rest()
        if ajustes.mqtt_host:
            nuevo = _crear_enlace(ajustes, codigo, token)
            anterior = enlaces.get(codigo)
            enlaces[codigo] = nuevo
            if anterior is not None:
                anterior.cerrar()
            bitacora.log("INFO", f"MQTT del nodo {codigo} reconfigurado con la nueva credencial")

    nodo = ajustes.node_code or (sorted(tokens)[0] if tokens else sorted(catalogo)[0])
    brigadista: ColaLoraBrigadista | None = None
    if ajustes.lora_receiver_host:
        brigadista = ColaLoraBrigadista(
            node_code=nodo,
            receiver_host=ajustes.lora_receiver_host,
            receiver_port=ajustes.lora_receiver_port,
            key=ajustes.lora_key.encode("utf-8"),
            loss_rate=ajustes.lora_loss_rate,
        )
        bitacora.log(
            "INFO",
            f"LoRa Brigadista activo hacia {ajustes.lora_receiver_host}:{ajustes.lora_receiver_port}",
        )

    consulta_client = ConsultaClient(ajustes.consulta_url, ajustes.consulta_timeout)
    plano = ServicioPlano(PlanoRepo(db), nodo, consulta=consulta_client, registro_repo=registro_repo)
    rest_client = RestClient(ajustes.api_url, ajustes.api_path, ajustes.api_timeout)
    entregador = Entregador(
        outbox=outbox,
        bitacora=bitacora,
        rest=rest_client,
        enlaces=enlaces,
        tokens=tokens,
        lora=LoraCanal(
            loss_rate=ajustes.lora_loss_rate,
            min_delay_ms=ajustes.lora_min_delay_ms,
            max_delay_ms=ajustes.lora_max_delay_ms,
            max_payload_bytes=ajustes.lora_max_payload_bytes,
            seed=ajustes.lora_seed,
        ),
        brigadista=brigadista,
        nodo_propio=nodo,
        esquema_plano=plano.esquema_lora,
    )
    entregador_ref[0] = entregador
    lecturas_repo = LecturasRepo(db)
    ingesta = ServicioIngesta(
        lecturas=lecturas_repo,
        outbox=outbox,
        bitacora=bitacora,
        entregador=entregador,
        catalogo=catalogo,
        codigo_edificio=ajustes.building_code,
        intervalo_s=ajustes.interval,
    )
    graficas = ServicioGraficas(GraficasRepo(db), nodo)
    catalogo_sensores = ServicioCatalogoSensores(consulta_client)
    registro = ServicioRegistro(
        repo=registro_repo,
        consulta=consulta_client,
        bitacora=bitacora,
        codigo_nodo=nodo,
        aplicar_credencial=aplicar_credencial,
        tiene_token=lambda codigo: codigo in tokens,
        lecturas=lecturas_repo,
    )

    malla_ref: list[ServicioMallaVecinos | None] = [None]
    conectividad = ServicioConectividad(
        rest=rest_client,
        estado_mqtt=entregador.estado_mqtt,
        ultimas_entregas=entregador.ultimas_entregas,
        estado_malla=lambda: malla_ref[0].status() if malla_ref[0] is not None else None,
        estado_registro=entregador.estado_registro,
    )

    malla: ServicioMallaVecinos | None = None
    if ajustes.mesh_port is not None:
        malla = ServicioMallaVecinos(
            node_code=nodo,
            bind_host=ajustes.mesh_host,
            bind_port=ajustes.mesh_port,
            peers=parse_mesh_peers(ajustes.mesh_peers),
            shared_key=ajustes.mesh_key.encode("utf-8"),
            is_network_up=lambda: bool(conectividad._backend()["alcanzable"]),
            forward_to_backend=entregador.enviar_relay_al_backend,
            discovery_timeout_s=ajustes.mesh_discovery_timeout_s,
            relay_timeout_s=ajustes.mesh_relay_timeout_s,
            retry_interval_s=ajustes.mesh_retry_interval_s,
            loss_rate=ajustes.lora_loss_rate,
            on_security_event=lambda reason, detail: bitacora.log(
                "WARN", f"LoRa Mesh security [{reason}] {detail}"
            ),
        )
        malla_ref[0] = malla
        entregador.asignar_malla(malla)
        malla.start_retry_loop()
        bitacora.log("INFO", f"LoRa Mesh activo en {ajustes.mesh_host}:{ajustes.mesh_port} peers={ajustes.mesh_peers}")

    drenador: Drenador | None = None
    if ajustes.drain_interval_s > 0:
        drenador = Drenador(ingesta=ingesta, bitacora=bitacora, intervalo_s=ajustes.drain_interval_s)
        drenador.iniciar()

    return Contenedor(
        db=db,
        ingesta=ingesta,
        enlaces=enlaces,
        graficas=graficas,
        registro=registro,
        conectividad=conectividad,
        plano=plano,
        catalogo_sensores=catalogo_sensores,
        malla=malla,
        brigadista=brigadista,
        drenador=drenador,
    )
