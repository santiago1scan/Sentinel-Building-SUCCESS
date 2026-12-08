import { afterAll, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { startBridge3Container } from "./helpers/dockerBridge.js";
import {
  cleanupNodeByCode,
  jsonFetch,
  resolveBuildingAndZone,
  resolveFirebaseIdToken,
  waitForCondition,
} from "./helpers/stackClients.js";

/**
 * Prueba de integración E2E real (Docker + Bridge-3 + Backend + Mosquitto + Frontend):
 *
 * 1. Levanta un contenedor Docker nuevo `sentinel-bridge-3` (sin token previo) conectado a `sentinel-net`.
 * 2. Dispara `POST /api/registro` en bridge-3 (el mismo endpoint que usa `/perfil` del bridge).
 * 3. Monta `BuildingDetailPage` real del frontend (con `PendingRegistrations` escuchando SSE `/registrations/stream`
 *    en `monolito-consulta`), espera la solicitud en vivo y hace clic en "Aprobar".
 * 4. Verifica que el nodo aparece en `BuildingDetailPage`, que bridge-3 recoge el token único (`GET /api/registro`),
 *    lo guarda/aplica y establece conexión MQTT TLS con Mosquitto (`mqtt_connected["NODE-FLOOR-3"] === true`).
 * 5. Limpia el contenedor `sentinel-bridge-3` y elimina el nodo de prueba en `monolito-consulta`.
 *
 * Activación:
 *   RUN_DOCKER_INTEGRATION=1 INTEGRATION_FIREBASE_ID_TOKEN="<token>" npm run test:integration:docker
 *   (o definiendo INTEGRATION_FIREBASE_EMAIL + INTEGRATION_FIREBASE_PASSWORD + VITE_FIREBASE_API_KEY)
 */

const RUN_DOCKER_INTEGRATION = process.env.RUN_DOCKER_INTEGRATION === "1";
const CONSULTA_URL = process.env.INTEGRATION_CONSULTA_URL || "http://127.0.0.1:8090";
const ESCUCHA_URL = process.env.INTEGRATION_ESCUCHA_URL || "http://127.0.0.1:8089";
const BRIDGE3_CODE = process.env.INTEGRATION_BRIDGE3_NODE_CODE || "NODE-FLOOR-3";
const BRIDGE3_NAME = process.env.INTEGRATION_BRIDGE3_NODE_NAME || "Nodo Piso 3 (Integración)";
const BRIDGE3_PORT = Number(process.env.INTEGRATION_BRIDGE3_PORT || 8768);

describe.skipIf(!RUN_DOCKER_INTEGRATION)(
  "Integración Docker real: levantar bridge-3 → registro → aprobación en Frontend → MQTT activo",
  () => {
    let bridge3 = null;
    let firebaseToken = null;
    let unregisterInterceptor = null;
    let unmountPage = null;

    afterAll(async () => {
      if (unmountPage) {
        unmountPage();
        unmountPage = null;
      }
      if (unregisterInterceptor) {
        unregisterInterceptor();
        unregisterInterceptor = null;
      }
      cleanup();
      vi.unstubAllEnvs();

      if (bridge3) {
        bridge3.stop();
        bridge3 = null;
      }
      if (firebaseToken && process.env.INTEGRATION_KEEP_NODE !== "1") {
        await cleanupNodeByCode({
          consultaUrl: CONSULTA_URL,
          token: firebaseToken,
          code: BRIDGE3_CODE,
        }).catch(() => {});
      }
    });

    it("levanta el contenedor Docker bridge-3, solicita registro, el frontend lo aprueba por SSE y el bridge conecta MQTT", async () => {
      // 0. Precondiciones: token de Firebase y stack backend saludable.
      firebaseToken = await resolveFirebaseIdToken();
      if (!firebaseToken) {
        throw new Error(
          "Falta credencial Firebase para la prueba Docker real. Define INTEGRATION_FIREBASE_ID_TOKEN " +
            "o INTEGRATION_FIREBASE_EMAIL + INTEGRATION_FIREBASE_PASSWORD (+ VITE_FIREBASE_API_KEY).",
        );
      }

      const authHeaders = { Authorization: `Bearer ${firebaseToken}` };

      const [consultaHealth, escuchaHealth] = await Promise.all([
        jsonFetch(`${CONSULTA_URL}/health`, { timeoutMs: 5_000 }),
        jsonFetch(`${ESCUCHA_URL}/health`, { timeoutMs: 5_000 }),
      ]);
      expect(consultaHealth.ok).toBe(true);
      expect(escuchaHealth.ok).toBe(true);

      // Limpieza previa por si una corrida anterior dejó el nodo creado.
      await cleanupNodeByCode({
        consultaUrl: CONSULTA_URL,
        token: firebaseToken,
        code: BRIDGE3_CODE,
      });

      const { building, zone } = await resolveBuildingAndZone({
        consultaUrl: CONSULTA_URL,
        token: firebaseToken,
      });

      // 1. Levantar el nuevo contenedor Docker `sentinel-bridge-3` SIN token previo.
      bridge3 = await startBridge3Container({
        nodeCode: BRIDGE3_CODE,
        hostPort: BRIDGE3_PORT,
      });

      const initialHealth = await jsonFetch(`${bridge3.baseUrl}/health`);
      expect(initialHealth.status).toBe(200);
      expect(initialHealth.data.status).toBe("ok");
      expect(initialHealth.data.nodes).toContain(BRIDGE3_CODE);
      expect(initialHealth.data.mqtt_connected?.[BRIDGE3_CODE]).toBe(false);

      const initialReg = await jsonFetch(`${bridge3.baseUrl}/api/registro`, {
        headers: authHeaders,
      });
      expect(initialReg.status).toBe(200);
      expect(initialReg.data.nodo).toBe(BRIDGE3_CODE);
      expect(initialReg.data.registrado).toBe(false);
      expect(initialReg.data.credencial_activa).toBe(false);
      expect(initialReg.data.registro).toBeNull();

      // 2. Montar el frontend real (`BuildingDetailPage` + `PendingRegistrations`) conectado a consulta y escucha.
      vi.resetModules();
      vi.stubEnv("VITE_API_URL", CONSULTA_URL);
      vi.stubEnv("VITE_ESCUCHA_URL", ESCUCHA_URL);

      const { setAuthTokenProvider } = await import("../../src/shared/services/authToken.js");
      const { registerAuthInterceptor } = await import("../../src/shared/security/authInterceptor.js");
      const { default: BuildingDetailPage } = await import(
        "../../src/pages/BuildingDetailPage/BuildingDetailPage.jsx"
      );

      setAuthTokenProvider(async () => firebaseToken);
      unregisterInterceptor = registerAuthInterceptor();

      const view = render(
        <MemoryRouter initialEntries={[`/panel/builders/${building.building_id}`]}>
          <Routes>
            <Route path="/panel/builders/:buildingId" element={<BuildingDetailPage />} />
          </Routes>
        </MemoryRouter>,
      );
      unmountPage = () => {
        view.unmount();
        setAuthTokenProvider(null);
      };

      await screen.findByText(building.name, {}, { timeout: 15_000 });

      // 3. Bridge-3 solicita el registro a `monolito-consulta`.
      const reqRes = await jsonFetch(`${bridge3.baseUrl}/api/registro`, {
        method: "POST",
        headers: authHeaders,
        body: {
          name: BRIDGE3_NAME,
          building_id: building.building_id,
          zone_id: zone.zone_id,
        },
      });
      expect(reqRes.status).toBe(202);
      expect(reqRes.data.registrado).toBe(false);
      expect(reqRes.data.registro?.status).toBe("pending");
      expect(reqRes.data.registro?.registration_id).toBeTruthy();
      expect(reqRes.data.registro?.poll_secret).toBeUndefined();

      // El nodo aún NO debe existir en BD hasta que el administrador apruebe.
      const beforeApprove = await jsonFetch(
        `${CONSULTA_URL}/nodes/code/${encodeURIComponent(BRIDGE3_CODE)}`,
        { headers: authHeaders },
      );
      expect(beforeApprove.status).toBe(404);

      // 4. El frontend recibe la solicitud en vivo vía SSE `/registrations/stream` y el administrador la aprueba.
      await screen.findByText(`Solicitud de registro: ${BRIDGE3_NAME}`, {}, { timeout: 15_000 });
      expect(screen.getByText(new RegExp(`Código ${BRIDGE3_CODE}`, "i"))).toBeTruthy();

      fireEvent.click(screen.getByRole("button", { name: "Aprobar" }));

      // La tarjeta pendiente desaparece y el nodo recién aprobado aparece en el edificio.
      await waitFor(
        () => {
          expect(screen.queryByText(`Solicitud de registro: ${BRIDGE3_NAME}`)).toBeNull();
        },
        { timeout: 15_000 },
      );
      await screen.findByText(BRIDGE3_NAME, {}, { timeout: 15_000 });

      // 5. Bridge-3 consulta su estado y recoge el token de entrega única, aplicándolo en caliente.
      const delivered = await waitForCondition(
        async () => {
          const res = await jsonFetch(`${bridge3.baseUrl}/api/registro`, { headers: authHeaders });
          return res.ok && res.data?.registro?.status === "delivered" ? res.data : null;
        },
        {
          timeoutMs: 15_000,
          intervalMs: 500,
          label: `entrega de credencial en ${bridge3.containerName}`,
        },
      );
      expect(delivered.registrado).toBe(true);
      expect(delivered.credencial_activa).toBe(true);

      // Verificar en monolito-consulta que el nodo quedó registrado en la zona aprobada.
      const nodeInConsulta = await jsonFetch(
        `${CONSULTA_URL}/nodes/code/${encodeURIComponent(BRIDGE3_CODE)}`,
        { headers: authHeaders },
      );
      expect(nodeInConsulta.status).toBe(200);
      expect(nodeInConsulta.data.code).toBe(BRIDGE3_CODE);
      expect(nodeInConsulta.data.name).toBe(BRIDGE3_NAME);
      expect(nodeInConsulta.data.zone_id).toBe(zone.zone_id);

      // 6. Verificar que bridge-3 se autenticó y conectó por MQTT TLS contra Mosquitto.
      const mqttConnected = await waitForCondition(
        async () => {
          const health = await jsonFetch(`${bridge3.baseUrl}/health`, { timeoutMs: 3_000 });
          return health.ok && health.data?.mqtt_connected?.[BRIDGE3_CODE] === true
            ? health.data
            : null;
        },
        {
          timeoutMs: 25_000,
          intervalMs: 750,
          label: `conexión MQTT TLS de ${BRIDGE3_CODE} en ${bridge3.containerName}`,
        },
      );
      expect(mqttConnected.mqtt_connected[BRIDGE3_CODE]).toBe(true);
    });
  },
);
