"""Controlador de la simulación: ciclo de envío, escenarios y fallos.

Reemplaza al proceso con comandos por stdin del simulador original: las anomalías
y los fallos son estado en memoria que el ciclo consulta en cada vuelta. Lo único
que sale al exterior es el POST de lecturas al bridge.
"""

import random
import threading
import time
from collections import deque
from typing import Any

from app.core.tiempo import utc_ahora
from app.datos.cliente_bridge import ClienteBridge, ClienteBridgeError
from app.negocio.escenarios.definiciones import ESCENARIOS, UN_SOLO_NODO, nodos_por_defecto
from app.negocio.reflejo_beta import ReflejoBeta
from app.negocio.generacion.sobres import eventos_nodo
from app.negocio.sensores import resolver_sensor


def _metricas_bridge(salud: dict[str, Any] | None) -> dict[str, Any]:
    """Traduce el /health del bridge a las métricas que muestra el panel."""
    vacio = {
        "ready": False,
        "message": "Bridge not reachable",
        "raw_readings": 0,
        "aggregates_total": 0,
        "sent_rest": 0,
        "pending": 0,
        "last_priority": None,
        "last_message_uid": None,
    }
    if salud is None:
        return vacio
    almacenamiento = salud.get("storage", {})
    pendientes = int(almacenamiento.get("pending", 0))
    enviados = int(almacenamiento.get("sent", 0))
    return {
        **vacio,
        "ready": True,
        "message": "Bridge available",
        "raw_readings": int(almacenamiento.get("raw_readings", 0)),
        "aggregates_total": pendientes + enviados,
        # El bridge cuenta como enviado todo lo que ya no está pendiente (REST o MQTT).
        "sent_rest": enviados,
        "pending": pendientes,
    }


class ControladorSimulacion:
    def __init__(self, *, nodos: list[str], intervalo_s: float, cliente: ClienteBridge,
                 semilla: int | None = None, reflejo: ReflejoBeta | None = None,
                 intervalo_emergencia_s: float = 14.0) -> None:
        self.nodos = list(nodos)
        self.reflejo = reflejo
        self.intervalo_s = intervalo_s
        self.intervalo_emergencia_s = min(intervalo_s, intervalo_emergencia_s)
        self.cliente = cliente
        self._rng = random.Random(semilla)
        self._candado = threading.RLock()
        self._hilo: threading.Thread | None = None
        self._parar = threading.Event()
        self._despertar = threading.Event()
        self._ejecutando = False
        # nodo → tipo de sensor → modo ("fire", "candle", "spray", "faulty").
        self._anomalias: dict[str, dict[str, str]] = {nodo: {} for nodo in self.nodos}
        self._silenciados: set[tuple[str, str]] = set()
        self._apagados: set[str] = set()
        self._escenarios: dict[str, dict[str, Any]] = {}
        self._token_escenario = 0
        self._salida: deque[str] = deque(maxlen=100)
        self._eventos: deque[dict[str, str]] = deque(maxlen=200)
        self._ultima_salida: str | None = None

    @property
    def _escenario(self) -> dict[str, Any] | None:
        """Compatibilidad: devuelve el escenario activo más reciente o None."""
        if not self._escenarios:
            return None
        return list(self._escenarios.values())[-1]

    @_escenario.setter
    def _escenario(self, valor: dict[str, Any] | None) -> None:
        if valor is None:
            self._escenarios.clear()
        else:
            nombre = str(valor.get("name") or "default")
            self._escenarios[nombre] = valor

    # ------------------------------------------------------------------ registro

    def _evento(self, accion: str, detalle: str) -> None:
        self._eventos.append({"timestamp": utc_ahora(), "action": accion, "detail": detalle})

    def _linea(self, texto: str) -> None:
        with self._candado:
            self._salida.append(f"[{utc_ahora()}] {texto}")

    def registrar_mensaje(self, texto: str) -> None:
        """Línea en el log del panel (la usa el reflejo hacia Beta desde su propio hilo)."""
        self._linea(texto)

    def _reflejar(self, nodo: str, tipo_sensor: str, activa: bool, modo: str | None) -> None:
        # Solo encola: el envío a Beta ocurre en otro hilo, nunca con el candado tomado.
        # Solo se refleja la anomalía de los eventos reales ("fire"): Beta no conoce los modos y generaría sus
        # valores de incendio, así que una vela reflejada llegaba al backend como incendio (24-nov-2026).
        if self.reflejo is not None and modo == "fire":
            self.reflejo.anomalia(nodo, tipo_sensor, activa)

    # ------------------------------------------------------------------ validación

    def normalizar_nodos(self, valor: Any) -> list[str]:
        if not isinstance(valor, list):
            raise ValueError("'nodes' debe ser una lista")
        nodos: list[str] = []
        for item in valor:
            if not isinstance(item, str):
                raise ValueError("Cada nodo debe ser una cadena de texto")
            nodo = item.strip()
            if nodo not in self.nodos:
                raise ValueError(f"Nodo no permitido: {nodo}")
            if nodo not in nodos:
                nodos.append(nodo)
        return nodos

    def _validar_nodo(self, nodo: str) -> str:
        if nodo not in self.nodos:
            raise ValueError(f"Nodo no permitido: {nodo}")
        return nodo

    # ------------------------------------------------------------------ simulador

    def iniciar(self) -> dict[str, Any]:
        with self._candado:
            if self._ejecutando:
                return {"ok": False, "error": "The simulator is already running."}
            self._parar.clear()
            self._despertar.clear()
            self._ejecutando = True
            self._ultima_salida = None
            self._evento("Simulator", "Simulator started.")
            self._hilo = threading.Thread(target=self._bucle, name="simulador-ciclo", daemon=True)
            self._hilo.start()
        return {"ok": True, "message": "Simulator started."}

    def detener(self) -> dict[str, Any]:
        with self._candado:
            if not self._ejecutando:
                return {"ok": False, "error": "The simulator is not running."}
            if self._escenarios:
                self._detener_todos_escenarios_bloqueado()
            self._limpiar_todo_bloqueado()
            hilo = self._hilo
            self._parar.set()
            self._despertar.set()

        forzado = False
        if hilo is not None:
            hilo.join(timeout=self.cliente.timeout + 5)
            forzado = hilo.is_alive()

        with self._candado:
            self._ejecutando = False
            self._hilo = None
            self._invalidar_escenario()
            self._ultima_salida = "Simulator stopped."
            self._evento("Simulator", "Simulator stopped." + (" The cycle did not stop in time." if forzado else ""))
        return {"ok": True, "message": "Simulator stopped.", "forced": forzado}

    def _espera_actual_s(self) -> float:
        with self._candado:
            en_emergencia = bool(self._escenarios) or any(self._anomalias.values())
        return self.intervalo_emergencia_s if en_emergencia else self.intervalo_s

    def _bucle(self) -> None:
        """Ciclo normal cada intervalo; en emergencia envía datos crudos cada 14 s."""
        self._linea(
            f"Simulador iniciado | nodos={','.join(self.nodos)} | "
            f"intervalo_normal={self.intervalo_s}s | intervalo_emergencia={self.intervalo_emergencia_s}s | "
            f"emergencias=inmediatas | destino=bridge")
        secuencia = 0
        try:
            while not self._parar.is_set():
                # Limpiar antes del ciclo evita perder un despertar que llegue durante el POST.
                self._despertar.clear()
                secuencia += 1
                try:
                    self._ciclo(secuencia)
                except Exception as exc:  # Un ciclo fallido no debe detener la simulación.
                    self._linea(f"cycle={secuencia:05d} | error={exc!r}")
                if self._parar.is_set():
                    break
                self._despertar.wait(self._espera_actual_s())
        finally:
            with self._candado:
                if self._hilo is threading.current_thread():
                    self._ejecutando = False
                    self._ultima_salida = self._ultima_salida or "Simulator stopped."
            self._linea("Simulador detenido.")

    def _ciclo(self, secuencia: int) -> None:
        with self._candado:
            anomalias = {nodo: dict(valores) for nodo, valores in self._anomalias.items()}
            silenciados = set(self._silenciados)
            apagados = set(self._apagados)

        lecturas: list[dict[str, Any]] = []
        for nodo in self.nodos:
            if nodo in apagados:
                continue
            lecturas.extend(eventos_nodo(nodo, secuencia, anomalias[nodo], silenciados, self._rng))

        if not lecturas:
            self._linea(f"cycle={secuencia:05d} | sin lecturas (nodos apagados o sensores sin respuesta)")
            return
        try:
            resultado = self.cliente.enviar_lecturas(lecturas)
        except ClienteBridgeError as exc:
            self._linea(f"cycle={secuencia:05d} | bridge_unavailable={exc}")
            return
        self._linea(
            f"cycle={secuencia:05d} | generated={len(lecturas):02d} readings | "
            f"bridge_inserted={resultado.get('raw_inserted', 0):02d} | "
            f"rest={resultado.get('rest_realtime', 0)} | "
            f"mqtt_catchup={resultado.get('mqtt_catch_up', 0):02d} | "
            f"lora={'ON' if resultado.get('lora_summary') else 'OFF'}")

    # ------------------------------------------------------------------ anomalías

    def _poner_anomalia_bloqueado(self, nodo: str, alias: str, modo: str = "fire") -> None:
        tipo = resolver_sensor(alias)
        anterior = self._anomalias[nodo].get(tipo)
        self._anomalias[nodo][tipo] = modo
        if anterior != modo:
            self._reflejar(nodo, tipo, False, anterior)
            self._reflejar(nodo, tipo, True, modo)
        self._evento("Command", f"anomaly {nodo} {alias}")
        self._despertar.set()  # No espera al siguiente intervalo: la emergencia sale ya.

    def _limpiar_pares_bloqueado(self, pares: list[tuple[str, str]]) -> None:
        for nodo, alias in pares:
            tipo = resolver_sensor(alias)
            if tipo in self._anomalias[nodo]:
                self._reflejar(nodo, tipo, False, self._anomalias[nodo].pop(tipo))

    def _limpiar_todo_bloqueado(self) -> None:
        for nodo, valores in self._anomalias.items():
            for tipo in sorted(valores):
                self._reflejar(nodo, tipo, False, valores[tipo])
            valores.clear()

    def poner_anomalia(self, nodo: str, sensor: str) -> dict[str, Any]:
        with self._candado:
            self._validar_nodo(nodo)
            resolver_sensor(sensor)
            self._poner_anomalia_bloqueado(nodo, sensor.strip().lower())
        return {"ok": True, "message": f"Anomaly set on {nodo} / {sensor}."}

    def limpiar_anomalia(self, nodo: str, sensor: str) -> dict[str, Any]:
        with self._candado:
            self._validar_nodo(nodo)
            tipo = resolver_sensor(sensor)
            if tipo in self._anomalias[nodo]:
                self._reflejar(nodo, tipo, False, self._anomalias[nodo].pop(tipo))
            self._evento("Command", f"clear {nodo} {sensor}")
            self._despertar.set()
        return {"ok": True, "message": f"Anomaly cleared on {nodo} / {sensor}."}

    # ------------------------------------------------------------------ fallos

    def apagar_nodo(self, nodo: str) -> dict[str, Any]:
        with self._candado:
            self._apagados.add(self._validar_nodo(nodo))
            self._evento("Fault", f"Node {nodo} powered off; it stops sending readings.")
        return {"ok": True, "message": f"{nodo} powered off."}

    def encender_nodo(self, nodo: str) -> dict[str, Any]:
        with self._candado:
            self._apagados.discard(self._validar_nodo(nodo))
            self._evento("Fault", f"Node {nodo} powered on.")
        return {"ok": True, "message": f"{nodo} powered on."}

    def silenciar_sensor(self, nodo: str, sensor: str) -> dict[str, Any]:
        with self._candado:
            self._silenciados.add((self._validar_nodo(nodo), resolver_sensor(sensor)))
            self._evento("Fault", f"Sensor {sensor} on {nodo} stopped responding.")
        return {"ok": True, "message": f"{sensor} on {nodo} stopped responding."}

    def reactivar_sensor(self, nodo: str, sensor: str) -> dict[str, Any]:
        with self._candado:
            self._silenciados.discard((self._validar_nodo(nodo), resolver_sensor(sensor)))
            self._evento("Fault", f"Sensor {sensor} on {nodo} responds again.")
        return {"ok": True, "message": f"{sensor} on {nodo} responds again."}

    def fallos(self) -> dict[str, Any]:
        with self._candado:
            return {
                "nodos_apagados": sorted(self._apagados),
                "sensores_silenciados": [
                    {"node": nodo, "sensor": tipo} for nodo, tipo in sorted(self._silenciados)],
                "anomalias": {nodo: sorted(valores) for nodo, valores in self._anomalias.items()},
            }

    # ------------------------------------------------------------------ escenarios

    def iniciar_escenario_desde(self, cuerpo: dict[str, Any]) -> dict[str, Any]:
        """Valida el cuerpo de la petición del panel y activa el escenario."""
        nombre = cuerpo.get("scenario")
        if not isinstance(nombre, str):
            raise ValueError("'scenario' must be a string.")
        nombre = nombre.strip().lower()
        if nombre not in ESCENARIOS:
            raise ValueError(
                "Unknown scenario. Use fire, earthquake, power_failure, candle, spray, "
                "faulty_sensor, total_blackout, network_outage, or intermittent_network."
            )

        nodos = self.normalizar_nodos(cuerpo.get("nodes", []))
        if nombre in UN_SOLO_NODO:
            if len(nodos) != 1:
                raise ValueError(f"{ESCENARIOS[nombre]['label']} requires exactly one selected node.")
        elif not nodos:
            nodos = nodos_por_defecto(nombre, self.nodos)

        duracion = cuerpo.get("duration_s")
        if duracion is not None:
            if isinstance(duracion, bool) or not isinstance(duracion, int) or duracion <= 0:
                raise ValueError("'duration_s' must be a positive integer or null.")
        return self.iniciar_escenario(nombre, nodos, duracion)

    def _es_token_activo(self, nombre: str, token: int) -> bool:
        activo = self._escenarios.get(nombre)
        return activo is not None and activo.get("token") == token and self._ejecutando

    def _liberar_pares_bloqueado(self, pares: list[tuple[str, str]]) -> None:
        """Limpia cada par (nodo, sensor) solo si ningún otro escenario activo lo reclama."""
        reclamados: dict[tuple[str, str], str] = {}
        for esc in self._escenarios.values():
            modo_esc = esc.get("mode", "fire")
            for par in esc.get("pairs", []):
                reclamados[(par[0], resolver_sensor(par[1]))] = modo_esc

        for nodo, alias in pares:
            tipo = resolver_sensor(alias)
            clave = (nodo, tipo)
            if clave in reclamados:
                # Otro escenario activo sigue usando este sensor: reaplica su modo.
                self._poner_anomalia_bloqueado(nodo, alias, reclamados[clave])
            elif tipo in self._anomalias[nodo]:
                self._reflejar(nodo, tipo, False, self._anomalias[nodo].pop(tipo))

    def _nodos_sin_otro_corte_red_bloqueado(self, nodos: list[str]) -> list[str]:
        en_uso: set[str] = set()
        for esc in self._escenarios.values():
            if esc.get("name") in {"network_outage", "intermittent_network"}:
                en_uso.update(esc.get("nodes", []))
        return [n for n in nodos if n not in en_uso]

    def iniciar_escenario(self, nombre: str, nodos: list[str], duracion_s: int | None) -> dict[str, Any]:
        with self._candado:
            if not self._ejecutando:
                return {"ok": False, "error": "Start the simulator before activating a scenario."}
            # Si este mismo escenario ya estaba corriendo, se reemplaza sin afectar a los demás.
            if nombre in self._escenarios:
                self._detener_escenario_bloqueado(nombre)

            self._token_escenario += 1
            token = self._token_escenario
            definicion = ESCENARIOS[nombre]
            sensores = tuple(definicion["sensors"])
            pares = [(nodo, sensor) for nodo in nodos for sensor in sensores]
            inicio_mono = time.monotonic()
            self._escenarios[nombre] = {
                "name": nombre,
                "label": definicion["label"],
                "mode": definicion["mode"],
                "nodes": list(nodos),
                "sensors": list(sensores),
                "pairs": pares,
                "duration_s": duracion_s,
                "started_at": utc_ahora(),
                "started_monotonic": inicio_mono,
                "token": token,
            }
            self._evento(
                "Scenario",
                f"Activated {nombre}; nodes={', '.join(nodos)}; "
                f"duration={'manual' if duracion_s is None else str(duracion_s) + ' s'}")

        threading.Thread(
            target=self._ejecutar_escenario,
            args=(nombre, list(nodos), pares, duracion_s, token, definicion["mode"], inicio_mono),
            name=f"escenario-{nombre}", daemon=True).start()
        return {"ok": True, "message": f"{definicion['label']} activated."}

    def _ejecutar_corte_red(self, nodos: list[str], duracion_s: int | None, token: int,
                            inicio_mono: float, nombre: str = "network_outage") -> None:
        """Simula pérdida de Wi-Fi/red en los bridges seleccionados (mantiene sensores y LoRa activos)."""
        for nodo in nodos:
            self.cliente.cambiar_red(nodo, False)
        self._evento("Scenario", f"Network outage active (Wi-Fi down): {', '.join(nodos)}")
        self._despertar.set()
        if duracion_s is None:
            return
        limite = inicio_mono + duracion_s
        while time.monotonic() < limite:
            with self._candado:
                if not self._es_token_activo(nombre, token):
                    return
            time.sleep(min(0.2, max(0.0, limite - time.monotonic())))
        restaurar: list[str] = []
        with self._candado:
            activo = self._escenarios.get(nombre)
            if activo is None or activo.get("token") != token:
                return
            self._escenarios.pop(nombre, None)
            restaurar = self._nodos_sin_otro_corte_red_bloqueado(nodos)
            self._evento("Scenario", f"Duration complete; network restored on {', '.join(nodos)}.")
            self._despertar.set()
        for nodo in restaurar:
            self.cliente.cambiar_red(nodo, True)

    def _ejecutar_intermitente(self, nodos: list[str], duracion_s: int | None,
                               token: int, ciclo_s: float = 3.0,
                               inicio_mono: float | None = None,
                               nombre: str = "intermittent_network") -> None:
        """Alterna desconexión y reconexión real de red en ciclos cortos (SCRUM-63)."""
        base = inicio_mono if inicio_mono is not None else time.monotonic()
        limite = (base + duracion_s) if duracion_s is not None else None
        caido = False
        try:
            while True:
                with self._candado:
                    if not self._es_token_activo(nombre, token):
                        return
                caido = not caido
                for nodo in nodos:
                    self.cliente.cambiar_red(nodo, not caido)
                with self._candado:
                    estado = "offline" if caido else "online"
                    self._evento("Scenario", f"Intermittent network cycle: {', '.join(nodos)} -> {estado}")
                    self._despertar.set()

                espera = ciclo_s
                if limite is not None:
                    restante = limite - time.monotonic()
                    if restante <= 0:
                        break
                    espera = min(espera, restante)
                paso_fin = time.monotonic() + espera
                while time.monotonic() < paso_fin:
                    with self._candado:
                        if not self._es_token_activo(nombre, token):
                            return
                    time.sleep(min(0.1, max(0.0, paso_fin - time.monotonic())))
        finally:
            restaurar: list[str] = []
            with self._candado:
                activo = self._escenarios.get(nombre)
                if activo is not None and activo.get("token") == token:
                    self._escenarios.pop(nombre, None)
                    self._evento("Scenario", "Duration complete; cleared intermittent_network.")
                restaurar = self._nodos_sin_otro_corte_red_bloqueado(nodos)
                self._despertar.set()
            for nodo in restaurar:
                self.cliente.cambiar_red(nodo, True)

    def _ejecutar_escenario(self, nombre: str, nodos: list[str], pares: list[tuple[str, str]],
                            duracion_s: int | None, token: int, modo: str = "fire",
                            inicio_mono: float | None = None) -> None:
        """Activa las anomalías una a una y administra la duración."""
        base = inicio_mono if inicio_mono is not None else time.monotonic()
        if modo == "network_outage":
            self._ejecutar_corte_red(nodos, duracion_s, token, base, nombre=nombre)
            return
        if modo == "intermittent":
            self._ejecutar_intermitente(nodos, duracion_s, token, inicio_mono=base, nombre=nombre)
            return

        for indice, (nodo, sensor) in enumerate(pares):
            with self._candado:
                if not self._es_token_activo(nombre, token):
                    return
                self._poner_anomalia_bloqueado(nodo, sensor, modo)
            if indice < len(pares) - 1:
                time.sleep(0.3)

        if duracion_s is None:
            return

        limite = base + duracion_s
        while time.monotonic() < limite:
            with self._candado:
                if not self._es_token_activo(nombre, token):
                    return
            time.sleep(min(0.2, max(0.0, limite - time.monotonic())))

        with self._candado:
            activo = self._escenarios.get(nombre)
            if activo is None or activo.get("token") != token:
                return
            self._escenarios.pop(nombre, None)
            self._liberar_pares_bloqueado(pares)
            self._evento("Scenario", f"Duration complete; cleared {nombre}.")
            # Envía de inmediato una lectura normal para cerrar la emergencia en bridge/backend.
            self._despertar.set()

    def _detener_escenario_bloqueado(self, nombre: str | None = None) -> None:
        """Detiene y limpia un escenario concreto (o el último activo si nombre es None)."""
        if nombre is None:
            if not self._escenarios:
                return
            nombre = list(self._escenarios.keys())[-1]
        escenario = self._escenarios.pop(nombre, None)
        if escenario is None:
            return
        if escenario.get("name") in {"network_outage", "intermittent_network"}:
            for nodo in self._nodos_sin_otro_corte_red_bloqueado(escenario.get("nodes", self.nodos)):
                self.cliente.cambiar_red(nodo, True)
        self._liberar_pares_bloqueado(escenario.get("pairs", []))
        self._evento("Scenario", f"Stopped and cleared {escenario.get('name', 'active scenario')}.")

    def _detener_todos_escenarios_bloqueado(self) -> None:
        for nombre in list(self._escenarios.keys()):
            self._detener_escenario_bloqueado(nombre)

    def _invalidar_escenario(self) -> None:
        self._token_escenario += 1
        self._escenarios.clear()

    def detener_escenario(self, nombre: str | None = None) -> dict[str, Any]:
        with self._candado:
            if nombre is not None:
                clave = nombre.strip().lower()
                if clave not in self._escenarios:
                    return {"ok": True, "message": f"{clave} is not active."}
                self._detener_escenario_bloqueado(clave)
                self._despertar.set()
                return {"ok": True, "message": f"Stopped {clave}."}
            if self._escenarios:
                self._detener_todos_escenarios_bloqueado()
            else:
                self._token_escenario += 1
            self._limpiar_todo_bloqueado()
            self._evento("Scenario", "All scenario sensor combinations cleared.")
            self._despertar.set()
        return {"ok": True, "message": "All scenarios stopped; sensors cleared."}

    # ------------------------------------------------------------------ estado

    @staticmethod
    def _serializar_escenario(escenario: dict[str, Any]) -> dict[str, Any]:
        transcurrido = time.monotonic() - escenario["started_monotonic"]
        duracion = escenario["duration_s"]
        return {
            "name": escenario["name"],
            "label": escenario["label"],
            "nodes": list(escenario["nodes"]),
            "sensors": list(escenario["sensors"]),
            "duration_s": duracion,
            "started_at": escenario["started_at"],
            "elapsed_s": round(max(0.0, transcurrido), 1),
            "countdown_s": None if duracion is None else max(0, int(duracion - transcurrido)),
        }

    def estado(self) -> dict[str, Any]:
        with self._candado:
            activos = [self._serializar_escenario(esc) for esc in self._escenarios.values()]
            info_escenario = activos[-1] if activos else None
            return {
                "simulator_running": self._ejecutando,
                # El simulador es este mismo servicio: nunca hay un proceso externo que avisar.
                "started_by_panel": self._ejecutando,
                "simulator_pid": None,
                "scenario": info_escenario,
                "scenarios": activos,
                "log": list(self._salida),
                "events": list(self._eventos),
                "last_process_exit": self._ultima_salida,
            }

    def estado_panel(self) -> dict[str, Any]:
        """Estado completo para el panel: el simulador más lo que informa el bridge por HTTP."""
        salud = self.cliente.estado()
        return {
            "status": self.estado(),
            "bridge": _metricas_bridge(salud),
            "bridge_active": salud is not None,
            "warning": "",
        }

    def registrar_error(self, detalle: str) -> None:
        self._linea(f"error={detalle}")

    def apagar(self) -> None:
        """Cierre ordenado del servicio: limpia anomalías y detiene el ciclo."""
        if self._ejecutando:
            self.detener()
