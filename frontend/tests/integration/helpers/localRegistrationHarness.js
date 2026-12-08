import crypto from "node:crypto";
import http from "node:http";

function sendJson(res, status, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Authorization, Content-Type, X-Poll-Secret",
    "Access-Control-Allow-Methods": "GET, POST, PATCH, PUT, DELETE, OPTIONS",
  });
  res.end(body);
}

async function readJsonBody(req) {
  const chunks = [];
  for await (const chunk of req) {
    chunks.push(chunk);
  }
  const text = Buffer.concat(chunks).toString("utf-8");
  return text ? JSON.parse(text) : {};
}

function listenOnEphemeralPort(server) {
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      resolve(`http://127.0.0.1:${address.port}`);
    });
  });
}

function closeServer(server, activeStreams = new Set()) {
  for (const res of activeStreams) {
    try {
      res.end();
    } catch {
      // ignore closed stream
    }
  }
  activeStreams.clear();
  return new Promise((resolve) => server.close(() => resolve()));
}

/**
 * Levanta en localhost (puertos efímeros) un harness HTTP + SSE real que reproduce
 * el contrato exacto de:
 * - `monolito-consulta` (/buildings, /floors, /zones, /nodes, /registrations, /registrations/stream)
 * - `monolito-escucha` (/alerts/stream)
 * - `bridge-3` (/health, POST /api/registro, GET /api/registro)
 *
 * Permite validar el flujo completo Bridge-3 ↔ Backend ↔ Frontend (HTTP + SSE real)
 * sin depender de Docker ni de credenciales Firebase en la máquina de CI.
 */
export async function createLocalRegistrationHarness({
  validToken = "test-firebase-admin-token",
  nodeCode = "NODE-FLOOR-3",
} = {}) {
  const buildings = [
    { building_id: 1, name: "Sentinel Building", address: "Campus Principal", photo_url: null },
  ];
  const floors = [
    { floor_id: 1, building_id: 1, level: 1, name: "Piso 1" },
    { floor_id: 2, building_id: 1, level: 2, name: "Piso 2" },
    { floor_id: 3, building_id: 1, level: 3, name: "Piso 3" },
  ];
  const zones = [
    { zone_id: 1, building_id: 1, floor_id: 1, name: "Zona Piso 1", floor: 1, grid_cells: [] },
    { zone_id: 2, building_id: 1, floor_id: 2, name: "Zona Piso 2", floor: 2, grid_cells: [] },
    { zone_id: 3, building_id: 1, floor_id: 3, name: "Zona Piso 3", floor: 3, grid_cells: [] },
  ];
  const nodes = [
    { node_id: 1, code: "NODE-FLOOR-1", name: "Nodo Piso 1", zone_id: 1, ip_address: null, token_hash: "seeded-1" },
    { node_id: 2, code: "NODE-FLOOR-2", name: "Nodo Piso 2", zone_id: 2, ip_address: null, token_hash: "seeded-2" },
  ];

  let nextNodeId = 3;
  const registrations = new Map();
  const brokerProvisionedNodes = new Map();
  const registrationStreams = new Set();
  const alertStreams = new Set();

  function isAuthorized(req, url) {
    const auth = req.headers.authorization || "";
    if (auth === `Bearer ${validToken}`) return true;
    if (url.searchParams.get("access_token") === validToken) return true;
    return false;
  }

  function serializePending(item) {
    return {
      registration_id: item.id,
      code: item.code,
      name: item.name,
      building_id: item.building_id,
      zone_id: item.requested_zone_id,
      sensors: item.sensors,
      status: item.status,
      created_at: item.created_at,
      expires_at: item.expires_at,
    };
  }

  function listPending() {
    return [...registrations.values()]
      .filter((item) => item.status === "pending")
      .map(serializePending);
  }

  function broadcastPending() {
    const payload = `event: pending\ndata: ${JSON.stringify(listPending())}\n\n`;
    for (const res of registrationStreams) {
      res.write(payload);
    }
  }

  // -------------------- Servidor monolito-consulta --------------------
  const consultaServer = http.createServer(async (req, res) => {
    const url = new URL(req.url, "http://127.0.0.1");
    const pathname = url.pathname;

    if (req.method === "OPTIONS") {
      res.writeHead(204, {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Headers": "Authorization, Content-Type, X-Poll-Secret",
        "Access-Control-Allow-Methods": "GET, POST, PATCH, PUT, DELETE, OPTIONS",
      });
      res.end();
      return;
    }

    if (req.method === "GET" && pathname === "/health") {
      sendJson(res, 200, { status: "ok" });
      return;
    }

    // Rutas del bridge (sin Firebase Bearer; usan poll_secret en GET /{id})
    if (req.method === "POST" && pathname === "/registrations") {
      const body = await readJsonBody(req);
      if (nodes.some((n) => n.code === body.code)) {
        sendJson(res, 409, { status: 409, error: "ConflictError", message: `Ya existe un nodo con código ${body.code}` });
        return;
      }
      if ([...registrations.values()].some((r) => r.code === body.code && (r.status === "pending" || r.status === "approved"))) {
        sendJson(res, 409, { status: 409, error: "ConflictError", message: `Ya hay una solicitud abierta para ${body.code}` });
        return;
      }
      const building = buildings.find((b) => b.building_id === body.building_id);
      if (!building) {
        sendJson(res, 404, { status: 404, error: "NotFoundError", message: `El edificio ${body.building_id} no existe` });
        return;
      }
      const zone = zones.find((z) => z.zone_id === body.zone_id);
      if (!zone) {
        sendJson(res, 404, { status: 404, error: "NotFoundError", message: `La zona ${body.zone_id} no existe` });
        return;
      }
      if (zone.building_id !== body.building_id) {
        sendJson(res, 422, { status: 422, error: "UnprocessableEntityError", message: "La zona no pertenece al edificio indicado" });
        return;
      }

      const id = crypto.randomBytes(16).toString("hex");
      const pollSecret = crypto.randomBytes(24).toString("base64url");
      const now = new Date();
      const expiresAt = new Date(now.getTime() + 300_000).toISOString();
      registrations.set(id, {
        id,
        pollSecret,
        code: body.code,
        name: body.name,
        building_id: body.building_id,
        requested_zone_id: body.zone_id,
        zone_id: null,
        node_id: null,
        sensors: body.sensors ?? [],
        status: "pending",
        created_at: now.toISOString(),
        expires_at: expiresAt,
      });

      broadcastPending();
      sendJson(res, 202, {
        registration_id: id,
        poll_secret: pollSecret,
        status: "pending",
        expires_at: expiresAt,
      });
      return;
    }

    const pollMatch = pathname.match(/^\/registrations\/([^/]+)$/);
    if (req.method === "GET" && pollMatch && pollMatch[1] !== "pending" && pollMatch[1] !== "stream") {
      const regId = decodeURIComponent(pollMatch[1]);
      const secret = req.headers["x-poll-secret"];
      const item = registrations.get(regId);
      if (!item || !secret || item.pollSecret !== secret) {
        sendJson(res, 404, { status: 404, error: "NotFoundError", message: "Solicitud de registro no encontrada" });
        return;
      }
      if (item.status === "pending") {
        sendJson(res, 202, { status: "pending" });
        return;
      }
      if (item.status !== "approved") {
        sendJson(res, 410, {
          status: 410,
          error: "GoneError",
          message: `La solicitud está ${item.status}; el token no está disponible`,
        });
        return;
      }

      const token = `tok_${crypto.randomBytes(24).toString("base64url")}`;
      const node = nodes.find((n) => n.node_id === item.node_id);
      node.token_hash = crypto.createHash("sha256").update(token).digest("hex");
      brokerProvisionedNodes.set(item.code, {
        username: item.code,
        topic: `sentinel/v1/SB-001/${item.code}/telemetry/aggregate`,
      });
      item.status = "delivered";
      sendJson(res, 200, {
        node_id: node.node_id,
        node_code: item.code,
        token,
      });
      return;
    }

    // Rutas de administración (exigen Bearer Firebase)
    if (!isAuthorized(req, url)) {
      sendJson(res, 401, { status: 401, error: "UnauthorizedError", message: "Missing or invalid bearer token" });
      return;
    }

    if (req.method === "GET" && pathname === "/registrations/pending") {
      sendJson(res, 200, listPending());
      return;
    }

    if (req.method === "GET" && pathname === "/registrations/stream") {
      res.writeHead(200, {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache",
        Connection: "keep-alive",
        "Access-Control-Allow-Origin": "*",
      });
      registrationStreams.add(res);
      res.write(`event: pending\ndata: ${JSON.stringify(listPending())}\n\n`);
      req.on("close", () => registrationStreams.delete(res));
      return;
    }

    const approveMatch = pathname.match(/^\/registrations\/([^/]+)\/approve$/);
    if (req.method === "POST" && approveMatch) {
      const regId = decodeURIComponent(approveMatch[1]);
      const body = await readJsonBody(req);
      const item = registrations.get(regId);
      if (!item) {
        sendJson(res, 404, { status: 404, error: "NotFoundError", message: "Solicitud de registro no encontrada" });
        return;
      }
      if (item.status !== "pending") {
        sendJson(res, 409, { status: 409, error: "ConflictError", message: `La solicitud está ${item.status}` });
        return;
      }
      const targetZoneId = body.zone_id ?? item.requested_zone_id;
      const zone = zones.find((z) => z.zone_id === targetZoneId);
      if (!zone) {
        sendJson(res, 404, { status: 404, error: "NotFoundError", message: `La zona ${targetZoneId} no existe` });
        return;
      }
      const createdNode = {
        node_id: nextNodeId++,
        code: item.code,
        name: item.name,
        zone_id: targetZoneId,
        ip_address: null,
        token_hash: null,
      };
      nodes.push(createdNode);
      item.status = "approved";
      item.zone_id = targetZoneId;
      item.node_id = createdNode.node_id;
      broadcastPending();
      sendJson(res, 200, {
        registration_id: item.id,
        status: "approved",
        node_id: createdNode.node_id,
        zone_id: targetZoneId,
        sensor_ids: [],
      });
      return;
    }

    const rejectMatch = pathname.match(/^\/registrations\/([^/]+)\/reject$/);
    if (req.method === "POST" && rejectMatch) {
      const regId = decodeURIComponent(rejectMatch[1]);
      const item = registrations.get(regId);
      if (!item) {
        sendJson(res, 404, { status: 404, error: "NotFoundError", message: "Solicitud de registro no encontrada" });
        return;
      }
      if (item.status !== "pending") {
        sendJson(res, 409, { status: 409, error: "ConflictError", message: `La solicitud está ${item.status}` });
        return;
      }
      item.status = "rejected";
      broadcastPending();
      sendJson(res, 200, serializePending(item));
      return;
    }

    const buildingMatch = pathname.match(/^\/buildings\/(\d+)$/);
    if (req.method === "GET" && buildingMatch) {
      const building = buildings.find((b) => b.building_id === Number(buildingMatch[1]));
      if (!building) {
        sendJson(res, 404, { status: 404, error: "NotFoundError", message: "Edificio no encontrado" });
        return;
      }
      sendJson(res, 200, building);
      return;
    }

    const floorsMatch = pathname.match(/^\/floors\/building\/(\d+)$/);
    if (req.method === "GET" && floorsMatch) {
      const id = Number(floorsMatch[1]);
      sendJson(res, 200, floors.filter((f) => f.building_id === id));
      return;
    }

    const zonesMatch = pathname.match(/^\/zones\/building\/(\d+)$/);
    if (req.method === "GET" && zonesMatch) {
      const id = Number(zonesMatch[1]);
      sendJson(res, 200, zones.filter((z) => z.building_id === id));
      return;
    }

    if (req.method === "GET" && pathname === "/nodes") {
      sendJson(res, 200, nodes.map(({ token_hash: _ignored, ...pub }) => pub));
      return;
    }

    const nodeCodeMatch = pathname.match(/^\/nodes\/code\/([^/]+)$/);
    if (req.method === "GET" && nodeCodeMatch) {
      const code = decodeURIComponent(nodeCodeMatch[1]);
      const found = nodes.find((n) => n.code === code);
      if (!found) {
        sendJson(res, 404, { status: 404, error: "NotFoundError", message: `Nodo ${code} no encontrado` });
        return;
      }
      const { token_hash: _ignored, ...pub } = found;
      sendJson(res, 200, pub);
      return;
    }

    sendJson(res, 404, { status: 404, error: "NotFoundError", message: `Ruta no encontrada: ${pathname}` });
  });

  // -------------------- Servidor monolito-escucha (SSE alertas) --------------------
  const escuchaServer = http.createServer((req, res) => {
    const url = new URL(req.url, "http://127.0.0.1");
    if (req.method === "GET" && url.pathname === "/alerts/stream") {
      if (!isAuthorized(req, url)) {
        sendJson(res, 401, { status: 401, error: "UnauthorizedError", message: "Unauthorized" });
        return;
      }
      res.writeHead(200, {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache",
        Connection: "keep-alive",
        "Access-Control-Allow-Origin": "*",
      });
      alertStreams.add(res);
      res.write("event: alerts_ready\ndata: {}\n\n");
      req.on("close", () => alertStreams.delete(res));
      return;
    }
    sendJson(res, 200, { status: "ok" });
  });

  const consultaUrl = await listenOnEphemeralPort(consultaServer);
  const escuchaUrl = await listenOnEphemeralPort(escuchaServer);

  // -------------------- Servidor bridge-3 (mismo contrato que simulator/bridge) --------------------
  const bridgeState = {
    nodeCode,
    credential: null,
    mqttConnected: false,
    registration: null,
    pollSecret: null,
  };

  function bridgePublicState() {
    return {
      nodo: bridgeState.nodeCode,
      consulta_configurada: true,
      registrado: bridgeState.credential !== null,
      credencial_activa: bridgeState.credential !== null,
      registro: bridgeState.registration ? { ...bridgeState.registration } : null,
    };
  }

  const bridgeServer = http.createServer(async (req, res) => {
    const url = new URL(req.url, "http://127.0.0.1");
    const pathname = url.pathname;

    if (req.method === "GET" && pathname === "/health") {
      sendJson(res, 200, {
        status: "ok",
        component: "bridge",
        nodes: [bridgeState.nodeCode],
        mqtt_connected: { [bridgeState.nodeCode]: bridgeState.mqttConnected },
        storage: { raw_readings: 0, pending: 0, sent: 0 },
      });
      return;
    }

    if (pathname === "/api/registro") {
      if (!isAuthorized(req, url)) {
        sendJson(res, 401, { detail: "Missing or invalid bearer token" });
        return;
      }

      if (req.method === "POST") {
        if (bridgeState.credential) {
          sendJson(res, 409, { detail: "Este nodo ya está registrado." });
          return;
        }
        if (bridgeState.registration?.status === "pending") {
          sendJson(res, 409, { detail: "Ya hay una solicitud pendiente de aprobación." });
          return;
        }
        const body = await readJsonBody(req);
        const upstream = await fetch(`${consultaUrl}/registrations`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            code: bridgeState.nodeCode,
            name: body.name,
            building_id: body.building_id,
            zone_id: body.zone_id,
          }),
        });
        const upstreamData = await upstream.json();
        if (!upstream.ok) {
          sendJson(res, upstream.status, { detail: upstreamData.message || "Error al solicitar registro" });
          return;
        }
        const now = new Date().toISOString();
        bridgeState.pollSecret = upstreamData.poll_secret;
        bridgeState.registration = {
          registration_id: upstreamData.registration_id,
          name: body.name,
          building_id: body.building_id,
          zone_id: body.zone_id,
          status: "pending",
          detail: "Esperando aprobación del administrador",
          requested_at: now,
          expires_at: upstreamData.expires_at,
          updated_at: now,
        };
        sendJson(res, 202, bridgePublicState());
        return;
      }

      if (req.method === "GET") {
        if (bridgeState.registration?.status === "pending" && bridgeState.pollSecret) {
          const upstream = await fetch(
            `${consultaUrl}/registrations/${encodeURIComponent(bridgeState.registration.registration_id)}`,
            { headers: { "X-Poll-Secret": bridgeState.pollSecret } },
          );
          const upstreamData = await upstream.json();
          const now = new Date().toISOString();
          if (upstream.status === 202) {
            bridgeState.registration.detail = "Esperando aprobación del administrador";
            bridgeState.registration.updated_at = now;
          } else if (upstream.status === 200 && upstreamData.token) {
            bridgeState.credential = {
              node_id: upstreamData.node_id,
              token: upstreamData.token,
            };
            bridgeState.mqttConnected = true;
            bridgeState.pollSecret = null;
            bridgeState.registration.status = "delivered";
            bridgeState.registration.detail = "Credencial recibida y aplicada: REST y MQTT ya la usan.";
            bridgeState.registration.updated_at = now;
          } else if (upstream.status === 410) {
            bridgeState.pollSecret = null;
            bridgeState.registration.status = "gone";
            bridgeState.registration.detail = upstreamData.message || "La solicitud fue rechazada o el token ya se entregó.";
            bridgeState.registration.updated_at = now;
          } else if (upstream.status === 404) {
            bridgeState.pollSecret = null;
            bridgeState.registration.status = "expired";
            bridgeState.registration.detail = "La solicitud ya no existe en consulta.";
            bridgeState.registration.updated_at = now;
          }
        }
        sendJson(res, 200, bridgePublicState());
        return;
      }
    }

    sendJson(res, 404, { detail: `Ruta no encontrada en bridge-3: ${pathname}` });
  });

  const bridgeUrl = await listenOnEphemeralPort(bridgeServer);

  return {
    consultaUrl,
    escuchaUrl,
    bridgeUrl,
    validToken,
    nodeCode,
    getBridgeSecret: () => bridgeState.pollSecret,
    getBridgeCredential: () => bridgeState.credential,
    getBrokerProvisionedNode: (code) => brokerProvisionedNodes.get(code) ?? null,
    getNodeRecord: (code) => nodes.find((n) => n.code === code) ?? null,
    async close() {
      await Promise.all([
        closeServer(bridgeServer),
        closeServer(consultaServer, registrationStreams),
        closeServer(escuchaServer, alertStreams),
      ]);
    },
  };
}
