// Mantiene al día el componente estado_red (#red) con /api/conectividad. Sin #red no hace nada.
(() => {
  const red = document.getElementById("red");
  if (!red) return;
  const TITULOS = {
    en_linea: "En línea",
    relay: "Modo relay (LoRa Mesh)",
    parcial: "Conexión parcial",
    sin_conexion: "Sin conexión",
  };
  const NOMBRES = {
    rest: "REST",
    mqtt: "MQTT",
    lora_mesh: "LoRa Mesh",
    lora: "LoRa Brigadista",
  };
  const PUNTO_CLASE = {
    en_linea: "online",
    relay: "warning",
    parcial: "warning",
    sin_conexion: "offline",
  };
  const INTERVALO_MS = 10000;

  function pintar(estado, titulo, detalle) {
    red.dataset.estado = estado;
    const punto = document.getElementById("redPunto");
    if (punto) punto.className = "status-dot " + (PUNTO_CLASE[estado] || "");
    document.getElementById("redTitulo").textContent = titulo;
    document.getElementById("redDetalle").textContent = detalle;
  }

  // Estado y texto de cada chip: uso (entregando ahora), activo (conectado), caido o respaldo (LoRa Brigadista).
  function chip(canal, info, relayVecino) {
    if (info.en_uso) {
      if (canal === "lora_mesh" && relayVecino) return ["uso", "vía " + relayVecino];
      return ["uso", "en uso"];
    }
    if (canal === "lora") return ["respaldo", "respaldo"];
    if (canal === "rest" && info.motivo === "sin_registro") return ["caido", "sin registrar"];
    if (info.conectado === null || info.conectado === undefined) return ["desconocido", "sin configurar"];
    if (canal === "lora_mesh") {
      return info.conectado
        ? ["activo", relayVecino ? "vecino " + relayVecino : "vecino activo"]
        : ["caido", "sin vecinos"];
    }
    return info.conectado ? ["activo", "disponible"] : ["caido", "caído"];
  }

  function pintarCanales(canales, relayVecino) {
    for (const [canal, info] of Object.entries(canales || {})) {
      const li = red.querySelector(`[data-canal="${canal}"]`);
      if (!li) continue;
      const [estado, texto] = chip(canal, info, relayVecino);
      li.dataset.estado = estado;
      li.querySelector(".chip-estado").textContent = texto;
    }
  }

  function pintarAvisos(d) {
    const avisoRegistro = document.getElementById("avisoRegistro");
    const avisoRegistroTexto = document.getElementById("avisoRegistroTexto");
    if (avisoRegistro && avisoRegistroTexto) {
      if (d.registro && d.registro.registrado === false) {
        avisoRegistro.hidden = false;
        avisoRegistroTexto.textContent =
          d.registro.motivo || "Este nodo todavía no está registrado. REST y MQTT permanecerán inactivos hasta aprobarlo.";
      } else {
        avisoRegistro.hidden = true;
      }
    }

    const avisoRelay = document.getElementById("avisoRelay");
    const avisoRelayTexto = document.getElementById("avisoRelayTexto");
    if (avisoRelay && avisoRelayTexto) {
      if (d.modo_relay) {
        avisoRelay.hidden = false;
        avisoRelayTexto.textContent = d.relay_vecino
          ? `Sin conexión Wi-Fi directa; transmitiendo al backend a través de ${d.relay_vecino}.`
          : "Sin conexión Wi-Fi directa; transmitiendo al backend por malla LoRa.";
      } else {
        avisoRelay.hidden = true;
      }
    }

    const avisoAlertas = document.getElementById("avisoAlertas");
    const avisoAlertasTexto = document.getElementById("avisoAlertasTexto");
    const alertas = Array.isArray(d.alertas) ? d.alertas : [];
    if (avisoAlertas && avisoAlertasTexto) {
      if (alertas.length > 0) {
        avisoAlertas.hidden = false;
        const resumen = alertas
          .map((a) => `${a.sensor || a.codigo || "sensor"} (${a.nivel || a.priority || "alerta"})`)
          .join(" · ");
        avisoAlertasTexto.textContent = `${alertas.length} activa(s): ${resumen}`;
      } else {
        avisoAlertas.hidden = true;
      }
    }
  }

  function pintarMalla(malla) {
    const panel = document.getElementById("panelMalla");
    const resumen = document.getElementById("mallaResumen");
    const lista = document.getElementById("mallaVecinos");
    if (!panel || !resumen || !lista) return;
    if (!malla) {
      panel.hidden = true;
      return;
    }
    panel.hidden = false;
    const enviados = malla.relayed_sent || 0;
    const recibidos = malla.relayed_received || 0;
    const saltos = malla.relayed_forwarded || 0;
    const rechazos = malla.security_rejections || 0;
    resumen.textContent =
      `Enviados: ${enviados} · Recibidos: ${recibidos} · Multi-hop: ${saltos} · Rechazos seguridad: ${rechazos}`;

    lista.textContent = "";
    const vecinos = Object.values(malla.neighbors || {});
    if (vecinos.length === 0) {
      const li = document.createElement("li");
      li.className = "malla-vacio";
      li.textContent = "Sin vecinos descubiertos todavía.";
      lista.appendChild(li);
      return;
    }
    for (const v of vecinos) {
      const li = document.createElement("li");
      li.className = "malla-item";
      const verificado = v.verified ? "Verificado ✓" : "Sin verificar";
      let rutaTxt = "Sin red";
      if (v.network_up) rutaTxt = "Con red (directo)";
      else if (typeof v.hops === "number") rutaTxt = `Ruta multi-hop (${v.hops} salto${v.hops === 1 ? "" : "s"})`;
      const rssi = v.rssi_dbm !== undefined ? `${v.rssi_dbm} dBm` : "—";
      li.textContent = `${v.node_code} · ${verificado} · ${rutaTxt} · ${rssi}`;
      lista.appendChild(li);
    }
  }

  function titulo(d) {
    if (d.modo_relay) {
      return d.relay_vecino ? "Sin Wi-Fi · Vía " + d.relay_vecino : TITULOS.relay;
    }
    if (d.en_uso) return "Enviando por " + (NOMBRES[d.en_uso] || d.en_uso);
    return TITULOS[d.estado] || d.estado;
  }

  function detalleDe(d) {
    if (d.modo_relay) return "NODE_RELAY_MODE · Malla LoRa activa hacia el backend";
    if (d.estado === "sin_conexion") return "Sin Wi-Fi ni vecinos · Guardando en cola local";
    return d.en_uso ? (TITULOS[d.estado] || d.estado) : "Sin envíos recientes";
  }

  function pintarSeccionPlano(d) {
    const seccion = document.getElementById("seccionPlano");
    if (!seccion) return;
    const conectadoBackend = Boolean(d && d.canales && d.canales.rest && d.canales.rest.conectado === true);
    const estabaOculta = seccion.hidden;
    seccion.hidden = !conectadoBackend;
    if (conectadoBackend && estabaOculta && typeof window.__sincronizarPlanoAuto === "function") {
      window.__sincronizarPlanoAuto();
    }
  }

  async function actualizar() {
    try {
      const r = await fetch("/api/conectividad", { cache: "no-store" });
      if (!r.ok) throw new Error(r.status);
      const d = await r.json();
      pintar(d.estado, titulo(d), detalleDe(d));
      pintarCanales(d.canales, d.relay_vecino);
      pintarAvisos(d);
      pintarMalla(d.malla);
      pintarSeccionPlano(d);
    } catch (e) {
      pintar("sin_conexion", "Sin conexión", "El bridge no responde");
      pintarCanales(
        { rest: { conectado: false }, mqtt: { conectado: false }, lora_mesh: { conectado: false }, lora: {} },
        null
      );
      pintarAvisos({ modo_relay: false, alertas: [] });
      pintarMalla(null);
      pintarSeccionPlano(null);
    }
  }

  actualizar();
  setInterval(actualizar, INTERVALO_MS);
})();
