import { execFileSync } from "node:child_process";
import { jsonFetch, waitForCondition } from "./stackClients.js";

const DEFAULT_REFERENCE_CONTAINER = "sentinel-bridge";
const DEFAULT_BRIDGE3_CONTAINER = "sentinel-bridge-3";
const DEFAULT_BRIDGE3_PORT = 8768;
const DEFAULT_BRIDGE3_NODE_CODE = "NODE-FLOOR-3";

function runDocker(args, { ignoreError = false } = {}) {
  try {
    return execFileSync("docker", args, {
      encoding: "utf-8",
      stdio: ["ignore", "pipe", "pipe"],
    }).trim();
  } catch (error) {
    if (ignoreError) return "";
    const stderr = error?.stderr?.toString?.().trim() || error.message;
    throw new Error(`docker ${args.join(" ")} falló: ${stderr}`);
  }
}

function parseEnvList(envEntries = []) {
  const map = {};
  for (const entry of envEntries) {
    const idx = entry.indexOf("=");
    if (idx === -1) continue;
    map[entry.slice(0, idx)] = entry.slice(idx + 1);
  }
  return map;
}

/**
 * Inspecciona el contenedor `sentinel-bridge` ya levantado por `compose.yaml` para heredar
 * exactamente la misma imagen, red `sentinel-net`, certificados TLS y variables de Firebase.
 */
export function inspectReferenceBridge(
  referenceContainer = process.env.INTEGRATION_REFERENCE_BRIDGE || DEFAULT_REFERENCE_CONTAINER,
) {
  const raw = runDocker(["inspect", referenceContainer]);
  const [info] = JSON.parse(raw);
  if (!info) {
    throw new Error(`No se encontró el contenedor de referencia '${referenceContainer}'.`);
  }

  const envMap = parseEnvList(info.Config?.Env);
  const networkNames = Object.keys(info.NetworkSettings?.Networks || {});
  const sentinelNet =
    networkNames.find((name) => name.endsWith("sentinel-net") || name === "sentinel-net") ||
    networkNames[0];

  if (!sentinelNet) {
    throw new Error(`El contenedor '${referenceContainer}' no está conectado a ninguna red Docker.`);
  }

  const certsMount = (info.Mounts || []).find((mount) => mount.Destination === "/certs");

  const firebaseEnv = {};
  for (const [key, value] of Object.entries(envMap)) {
    if (key.startsWith("SENTINEL_FIREBASE_")) {
      firebaseEnv[key] = value;
    }
  }

  return {
    image: process.env.INTEGRATION_BRIDGE_IMAGE || info.Config?.Image,
    network: process.env.INTEGRATION_DOCKER_NETWORK || sentinelNet,
    certsDir: process.env.INTEGRATION_CERTS_DIR || certsMount?.Source || null,
    buildingCode: envMap.SENTINEL_BUILDING_CODE || "SB-001",
    consultaUrl: envMap.SENTINEL_CONSULTA_URL || "http://monolito-consulta:8089",
    apiUrl: envMap.SENTINEL_API_URL || "http://monolito-escucha:8089",
    apiPath: envMap.SENTINEL_API_PATH || "/telemetry/aggregate",
    mqttHost: envMap.SENTINEL_MQTT_HOST || "mosquitto",
    mqttPort: envMap.SENTINEL_MQTT_PORT || "8883",
    mqttTls: envMap.SENTINEL_MQTT_TLS || "true",
    mqttCaFile: envMap.SENTINEL_MQTT_CA_FILE || "/certs/ca.crt",
    firebaseEnv,
  };
}

export function getContainerLogs(containerName, tail = 80) {
  return runDocker(["logs", "--tail", String(tail), containerName], { ignoreError: true });
}

export function removeContainer(containerName) {
  runDocker(["rm", "-f", containerName], { ignoreError: true });
}

/**
 * Levanta un nuevo contenedor Docker independiente `sentinel-bridge-3` SIN credencial previa
 * (`SENTINEL_NODE_TOKENS=""`), listo para ejecutar el flujo completo de registro.
 */
export async function startBridge3Container({
  containerName = process.env.INTEGRATION_BRIDGE3_CONTAINER || DEFAULT_BRIDGE3_CONTAINER,
  hostPort = Number(process.env.INTEGRATION_BRIDGE3_PORT || DEFAULT_BRIDGE3_PORT),
  nodeCode = process.env.INTEGRATION_BRIDGE3_NODE_CODE || DEFAULT_BRIDGE3_NODE_CODE,
  referenceContainer,
  healthTimeoutMs = 45_000,
} = {}) {
  const ref = inspectReferenceBridge(referenceContainer);

  // Limpia cualquier instancia previa huérfana para arrancar con SQLite limpio.
  removeContainer(containerName);

  const envVars = {
    SENTINEL_NODE_CODE: nodeCode,
    SENTINEL_NODE_TOKENS: "",
    SENTINEL_DATA_DIR: "/app/data_bridge",
    SENTINEL_BUILDING_CODE: ref.buildingCode,
    SENTINEL_CONSULTA_URL: ref.consultaUrl,
    SENTINEL_API_URL: ref.apiUrl,
    SENTINEL_API_PATH: ref.apiPath,
    SENTINEL_INTERVAL: "30",
    SENTINEL_MQTT_HOST: ref.mqttHost,
    SENTINEL_MQTT_PORT: ref.mqttPort,
    SENTINEL_MQTT_TLS: ref.mqttTls,
    SENTINEL_MQTT_CA_FILE: ref.mqttCaFile,
    ...ref.firebaseEnv,
  };

  const args = [
    "run",
    "-d",
    "--name",
    containerName,
    "--network",
    ref.network,
    "-p",
    `${hostPort}:8766`,
  ];

  if (ref.certsDir) {
    args.push("-v", `${ref.certsDir}:/certs:ro`);
  }

  for (const [key, value] of Object.entries(envVars)) {
    args.push("-e", `${key}=${value}`);
  }

  args.push(ref.image);

  const containerId = runDocker(args);
  const baseUrl = `http://127.0.0.1:${hostPort}`;

  try {
    await waitForCondition(
      async () => {
        const res = await jsonFetch(`${baseUrl}/health`, { timeoutMs: 3_000 });
        return res.ok && res.data?.status === "ok" ? res.data : null;
      },
      {
        timeoutMs: healthTimeoutMs,
        intervalMs: 750,
        label: `health de ${containerName} (${baseUrl}/health)`,
      },
    );
  } catch (error) {
    const logs = getContainerLogs(containerName);
    removeContainer(containerName);
    throw new Error(`${error.message}\n--- Logs de ${containerName} ---\n${logs}`);
  }

  return {
    containerName,
    containerId,
    baseUrl,
    nodeCode,
    hostPort,
    network: ref.network,
    image: ref.image,
    stop: () => removeContainer(containerName),
    logs: (tail = 80) => getContainerLogs(containerName, tail),
  };
}
