import fs from "node:fs";
import path from "node:path";

/**
 * Lee pares KEY=VALUE de un archivo .env sin sobrescribir variables ya presentes en process.env.
 */
function readEnvFile(filePath) {
  if (!fs.existsSync(filePath)) return {};
  const result = {};
  const lines = fs.readFileSync(filePath, "utf-8").split(/\r?\n/);
  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const eqIndex = line.indexOf("=");
    if (eqIndex === -1) continue;
    const key = line.slice(0, eqIndex).trim();
    let value = line.slice(eqIndex + 1).trim();
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1);
    }
    result[key] = value;
  }
  return result;
}

export async function jsonFetch(url, { method = "GET", headers = {}, body, timeoutMs = 10_000 } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const requestHeaders = { Accept: "application/json", ...headers };
    if (body !== undefined) {
      requestHeaders["Content-Type"] = "application/json";
    }
    const response = await fetch(url, {
      method,
      headers: requestHeaders,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });
    const rawText = await response.text();
    let data = null;
    try {
      data = rawText ? JSON.parse(rawText) : null;
    } catch {
      data = null;
    }
    return { status: response.status, ok: response.ok, data, rawText };
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Reintenta `check()` hasta obtener un valor truthy o agotar `timeoutMs`.
 */
export async function waitForCondition(
  check,
  { timeoutMs = 30_000, intervalMs = 500, label = "condición" } = {},
) {
  const deadline = Date.now() + timeoutMs;
  let lastError = null;
  let lastResult = null;

  while (Date.now() < deadline) {
    try {
      const value = await check();
      if (value) return value;
      lastResult = value;
    } catch (error) {
      lastError = error;
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }

  const detail = lastError
    ? `último error: ${lastError.message}`
    : `último resultado: ${JSON.stringify(lastResult)}`;
  throw new Error(`Timeout esperando ${label} tras ${timeoutMs}ms (${detail})`);
}

/**
 * Obtiene el ID token de Firebase para las pruebas contra el stack real:
 * 1) `INTEGRATION_FIREBASE_ID_TOKEN` directo, o
 * 2) Sign-in automático con `INTEGRATION_FIREBASE_EMAIL` + `INTEGRATION_FIREBASE_PASSWORD`
 *    usando `VITE_FIREBASE_API_KEY` (de env o `frontend/.env`).
 */
export async function resolveFirebaseIdToken() {
  if (process.env.INTEGRATION_FIREBASE_ID_TOKEN) {
    return process.env.INTEGRATION_FIREBASE_ID_TOKEN.trim();
  }

  const localEnv = readEnvFile(path.resolve(process.cwd(), ".env"));
  const email = process.env.INTEGRATION_FIREBASE_EMAIL || localEnv.INTEGRATION_FIREBASE_EMAIL;
  const password = process.env.INTEGRATION_FIREBASE_PASSWORD || localEnv.INTEGRATION_FIREBASE_PASSWORD;
  const apiKey = process.env.VITE_FIREBASE_API_KEY || localEnv.VITE_FIREBASE_API_KEY;

  if (!email || !password || !apiKey) {
    return null;
  }

  const response = await jsonFetch(
    `https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=${encodeURIComponent(apiKey)}`,
    {
      method: "POST",
      body: { email, password, returnSecureToken: true },
      timeoutMs: 15_000,
    },
  );

  if (!response.ok || !response.data?.idToken) {
    throw new Error(
      `No se pudo autenticar en Firebase (${response.status}): ${response.rawText}`,
    );
  }

  return response.data.idToken;
}

/**
 * Elimina el nodo por código en monolito-consulta si quedó de una corrida anterior.
 */
export async function cleanupNodeByCode({ consultaUrl, token, code }) {
  const auth = { Authorization: `Bearer ${token}` };
  const lookup = await jsonFetch(
    `${consultaUrl}/nodes/code/${encodeURIComponent(code)}`,
    { headers: auth },
  );
  if (lookup.status === 404) return false;
  if (!lookup.ok || !lookup.data?.node_id) {
    throw new Error(
      `No se pudo consultar nodo ${code} para limpieza (${lookup.status}): ${lookup.rawText}`,
    );
  }
  const del = await jsonFetch(`${consultaUrl}/nodes/${lookup.data.node_id}`, {
    method: "DELETE",
    headers: auth,
  });
  if (!del.ok && del.status !== 404) {
    throw new Error(
      `No se pudo eliminar nodo ${code} (#${lookup.data.node_id}) (${del.status}): ${del.rawText}`,
    );
  }
  return true;
}

/**
 * Resuelve edificio y zona destino en monolito-consulta para aprobar el registro.
 */
export async function resolveBuildingAndZone({
  consultaUrl,
  token,
  buildingId = process.env.INTEGRATION_BUILDING_ID ? Number(process.env.INTEGRATION_BUILDING_ID) : null,
  zoneId = process.env.INTEGRATION_ZONE_ID ? Number(process.env.INTEGRATION_ZONE_ID) : null,
}) {
  const auth = { Authorization: `Bearer ${token}` };

  let building;
  if (buildingId) {
    const res = await jsonFetch(`${consultaUrl}/buildings/${buildingId}`, { headers: auth });
    if (!res.ok) {
      throw new Error(`Edificio ${buildingId} no encontrado (${res.status}): ${res.rawText}`);
    }
    building = res.data;
  } else {
    const res = await jsonFetch(`${consultaUrl}/buildings?limit=10`, { headers: auth });
    if (!res.ok || !Array.isArray(res.data) || res.data.length === 0) {
      throw new Error(
        `No hay edificios en monolito-consulta para registrar bridge-3 (${res.status}): ${res.rawText}`,
      );
    }
    building = res.data[0];
  }

  const zonesRes = await jsonFetch(
    `${consultaUrl}/zones/building/${building.building_id}`,
    { headers: auth },
  );
  if (!zonesRes.ok || !Array.isArray(zonesRes.data) || zonesRes.data.length === 0) {
    throw new Error(
      `El edificio ${building.building_id} no tiene zonas configuradas (${zonesRes.status}): ${zonesRes.rawText}`,
    );
  }

  const zone = zoneId
    ? zonesRes.data.find((item) => item.zone_id === zoneId)
    : zonesRes.data[0];

  if (!zone) {
    throw new Error(`La zona ${zoneId} no pertenece al edificio ${building.building_id}.`);
  }

  return { building, zone, zones: zonesRes.data };
}
