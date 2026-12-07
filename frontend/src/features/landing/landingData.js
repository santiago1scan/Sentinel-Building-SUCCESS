/** Datos reales del ecosistema Sentinel Building para la landing page pública. */

export const HERO_NAV = [
  { href: "#inicio", label: "Inicio" },
  { href: "#nosotros", label: "Plataforma" },
  { href: "#servicios", label: "Servicios" },
  { href: "#ecosistema", label: "Ecosistema" },
  { href: "#proceso", label: "Proceso" },
];

export const HERO_PILLARS = [
  "Telemetría IoT en borde",
  "Resiliencia LoRa cifrada",
  "Monitoreo continuo por piso",
];

export const HERO_HOTSPOTS = [
  {
    id: "thermal",
    label: "Cámara térmica AMG8833",
    x: "48%",
    y: "44%",
    title: "Detección térmica por zonas",
    rows: [
      { key: "Sensor", value: "AMG8833 (matriz 8×8) + BME688" },
      { key: "Umbral alerta", value: "≥ 40 °C · IAQ ≥ 250" },
      { key: "Frecuencia emergencia", value: "Datos crudos cada 14 s" },
      { key: "Ubicación", value: "Plano HD + grilla de zonas" },
    ],
  },
  {
    id: "seismic",
    label: "Acelerómetro ADXL355",
    x: "64%",
    y: "34%",
    title: "Monitoreo estructural sísmico",
    rows: [
      { key: "Sensor", value: "ADXL355 triaxial (X, Y, Z, RMS)" },
      { key: "Umbral crítico", value: "≥ 0.25 g · disparo inmediato" },
      { key: "Prioridad", value: "Crítica (sin promedios en alerta)" },
      { key: "Trazabilidad", value: "Alertas SSE + historial por piso" },
    ],
  },
  {
    id: "lora",
    label: "Respaldo LoRa SX1262",
    x: "76%",
    y: "62%",
    title: "Continuidad total sin Internet",
    rows: [
      { key: "Protocolo", value: "Trama binaria 46 B + HMAC-SHA256" },
      { key: "Malla entre pisos", value: "NODE_RELAY_MODE automático" },
      { key: "Brigadista", value: "Proximidad RSSI/SNR + mapa 32×24" },
      { key: "Confirmación", value: "RADIO_ACK + HUMAN_ACK en campo" },
    ],
  },
];

export const ABOUT_KPIS = [
  { value: "4", label: "Sensores por nodo", sublabel: "ADXL355 · AMG8833 · BME688 · INA219", tone: "lime" },
  { value: "46 B", label: "Trama LoRa segura", sublabel: "Cifrado + HMAC-SHA256", tone: "cobalt" },
  { value: "100%", label: "Operación offline", sublabel: "SQLite local + MQTT TLS + LoRa", tone: "default" },
];

export const SERVICES = [
  {
    id: "monitoring",
    icon: "sensors",
    title: "Monitoreo Estructural y Ambiental",
    description:
      "Lectura continua de vibración sísmica, puntos calientes térmicos, calidad del aire y energía en cada piso, con diferenciación entre incidentes reales y falsas alarmas.",
    tag: "Monitoreo · SSE + REST",
    to: "/login",
  },
  {
    id: "resilience",
    icon: "mesh",
    title: "Resiliencia Offline y Malla LoRa",
    description:
      "Si cae el Wi-Fi o la energía, cada bridge retiene eventos críticos en SQLite, reenvía alertas por malla LoRa a nodos vecinos y sincroniza por MQTT TLS 8883 al reconectar.",
    tag: "NODE_RELAY_MODE · MQTT TLS",
    to: "/login",
  },
  {
    id: "response",
    icon: "radar",
    title: "Coordinación de Emergencias y Brigadistas",
    description:
      "Planos HD con zonas marcadas en grilla para administradores y mini-front móvil con barras de proximidad RSSI/SNR y mapa esquemático 32×24 para rescatistas sin red.",
    tag: "Panel Admin + Receptor LoRa",
    to: "/login",
  },
];

export const ECOSYSTEM_MODULES = [
  {
    id: "admin-panel",
    category: "Coordinación central",
    title: "Panel Web y Planos por Zonas",
    summary: "Gestión de edificios, planos HD, grilla de zonas, métricas ampliables y cierre trazable de alertas.",
    accent: "cobalt",
    metrics: ["Planos HD .jpg", "Alertas de monitoreo SSE", "Gráficas por sensor"],
    to: "/login",
  },
  {
    id: "edge-bridge",
    category: "Nodos de borde (Raspberry Pi)",
    title: "Bridge Autónomo con SQLite",
    summary: "Aprobación segura por token, envío crudo en emergencia sin promedios y respaldo automático por malla.",
    accent: "lime",
    metrics: ["Token por nodo", "Cola priorizada", "Plano local offline"],
    to: "/login",
  },
  {
    id: "brigadist-receiver",
    category: "Respuesta en campo (Heltec SX1262)",
    title: "Receptor Móvil del Brigadista",
    summary: "Opera sin Internet ni backend: recibe alertas cifradas, estima proximidad por señal y reconstruye el mapa del piso.",
    accent: "cobalt",
    metrics: ["Barras RSSI/SNR", "Mapa 32×24 (96 B)", "Confirmación HUMAN_ACK"],
    to: "/login",
  },
];

export const PROCESS_STEPS = [
  {
    number: "01",
    title: "Detección inmediata en cada piso",
    description:
      "Los nodos evalúan vibración, temperatura, gas y energía. En operación normal consolidan tráfico; ante un pico crítico transmiten datos crudos de inmediato.",
  },
  {
    number: "02",
    title: "Contingencia automática sin puntos ciegos",
    description:
      "Si falla el enlace REST, el bridge activa cola SQLite, drenaje por MQTT TLS, relay por malla LoRa entre pisos y respaldo directo hacia el brigadista.",
  },
  {
    number: "03",
    title: "Respuesta coordinada y trazable",
    description:
      "Coordinadores ubican la zona exacta en el plano del edificio y brigadistas confirman recepción en campo, dejando registro histórico de cada evento.",
  },
];
