import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { createLocalRegistrationHarness } from "./helpers/localRegistrationHarness.js";
import { jsonFetch } from "./helpers/stackClients.js";

/**
 * Carga dinámicamente el frontend real apuntando a las URLs del harness HTTP + SSE.
 * No mockea ningún servicio ni fetch: valida httpClient, authInterceptor, eventStream,
 * registrationsService, nodesService, PendingRegistrations y BuildingDetailPage de punta a punta.
 */
async function mountRealBuildingDetailPage({ consultaUrl, escuchaUrl, token, buildingId = 1 }) {
  vi.resetModules();
  vi.stubEnv("VITE_API_URL", consultaUrl);
  vi.stubEnv("VITE_ESCUCHA_URL", escuchaUrl);

  const { setAuthTokenProvider } = await import("../../src/shared/services/authToken.js");
  const { registerAuthInterceptor } = await import("../../src/shared/security/authInterceptor.js");
  const { default: BuildingDetailPage } = await import(
    "../../src/pages/BuildingDetailPage/BuildingDetailPage.jsx"
  );

  setAuthTokenProvider(async () => token);
  const unregisterInterceptor = registerAuthInterceptor();

  const view = render(
    <MemoryRouter initialEntries={[`/panel/builders/${buildingId}`]}>
      <Routes>
        <Route path="/panel/builders/:buildingId" element={<BuildingDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );

  return {
    ...view,
    teardown() {
      view.unmount();
      unregisterInterceptor();
      setAuthTokenProvider(null);
      vi.unstubAllEnvs();
    },
  };
}

describe("Integración Bridge-3 ↔ Backend ↔ Frontend (contrato HTTP + SSE real)", () => {
  let harness = null;
  let mounted = null;

  afterEach(async () => {
    mounted?.teardown();
    mounted = null;
    cleanup();
    if (harness) {
      await harness.close();
      harness = null;
    }
  });

  it("completa el flujo completo: bridge-3 solicita → frontend recibe SSE y aprueba → bridge-3 recoge token único y conecta MQTT", async () => {
    harness = await createLocalRegistrationHarness({ nodeCode: "NODE-FLOOR-3" });
    const authHeader = { Authorization: `Bearer ${harness.validToken}` };

    // 0. Estado inicial de bridge-3 recién levantado: sin credencial ni MQTT.
    const initialHealth = await jsonFetch(`${harness.bridgeUrl}/health`);
    expect(initialHealth.status).toBe(200);
    expect(initialHealth.data.status).toBe("ok");
    expect(initialHealth.data.nodes).toEqual(["NODE-FLOOR-3"]);
    expect(initialHealth.data.mqtt_connected["NODE-FLOOR-3"]).toBe(false);

    const initialReg = await jsonFetch(`${harness.bridgeUrl}/api/registro`, { headers: authHeader });
    expect(initialReg.status).toBe(200);
    expect(initialReg.data.registrado).toBe(false);
    expect(initialReg.data.credencial_activa).toBe(false);
    expect(initialReg.data.registro).toBeNull();

    // Montar pantalla real de detalle de edificio en el frontend (conecta SSE /registrations/stream).
    mounted = await mountRealBuildingDetailPage({
      consultaUrl: harness.consultaUrl,
      escuchaUrl: harness.escuchaUrl,
      token: harness.validToken,
      buildingId: 1,
    });

    await screen.findByText("Sentinel Building");
    expect(screen.queryByText("Nodo Piso 3")).toBeNull();

    // 1. Bridge-3 solicita el registro contra monolito-consulta.
    const requestRes = await jsonFetch(`${harness.bridgeUrl}/api/registro`, {
      method: "POST",
      headers: authHeader,
      body: { name: "Nodo Piso 3", building_id: 1, zone_id: 3 },
    });
    expect(requestRes.status).toBe(202);
    expect(requestRes.data.registrado).toBe(false);
    expect(requestRes.data.registro.status).toBe("pending");
    expect(requestRes.data.registro.registration_id).toBeTruthy();
    // El poll_secret nunca debe exponerse fuera del bridge.
    expect(requestRes.data.registro.poll_secret).toBeUndefined();

    const registrationId = requestRes.data.registro.registration_id;
    const pollSecret = harness.getBridgeSecret();
    expect(pollSecret).toBeTruthy();

    // Regla de negocio: el nodo NO existe hasta que el administrador apruebe.
    const nodeBeforeApprove = await jsonFetch(`${harness.consultaUrl}/nodes/code/NODE-FLOOR-3`, {
      headers: authHeader,
    });
    expect(nodeBeforeApprove.status).toBe(404);

    // Mientras nadie aprueba, el polling de bridge-3 mantiene el estado en pending.
    const stillPending = await jsonFetch(`${harness.bridgeUrl}/api/registro`, { headers: authHeader });
    expect(stillPending.status).toBe(200);
    expect(stillPending.data.registrado).toBe(false);
    expect(stillPending.data.registro.status).toBe("pending");

    // 2. El frontend recibe el evento SSE `pending` y muestra la solicitud en vivo.
    await screen.findByText("Solicitud de registro: Nodo Piso 3");
    expect(screen.getByText(/Código NODE-FLOOR-3/i)).toBeTruthy();
    expect(screen.getByText(/Zona Piso 3 \(ID 3\)/i)).toBeTruthy();

    // El administrador pulsa "Aprobar" en el frontend real.
    fireEvent.click(screen.getByRole("button", { name: "Aprobar" }));

    // La tarjeta pendiente desaparece y BuildingDetailPage recarga mostrando el nuevo nodo.
    await waitFor(() => {
      expect(screen.queryByText("Solicitud de registro: Nodo Piso 3")).toBeNull();
    });
    await screen.findByText("Nodo Piso 3");

    // 3. Bridge-3 recoge el token (una sola vez), lo persiste y conecta MQTT.
    const delivered = await jsonFetch(`${harness.bridgeUrl}/api/registro`, { headers: authHeader });
    expect(delivered.status).toBe(200);
    expect(delivered.data.registrado).toBe(true);
    expect(delivered.data.credencial_activa).toBe(true);
    expect(delivered.data.registro.status).toBe("delivered");

    // El nodo quedó persistido en consulta con token_hash y provisionado en el broker MQTT.
    const nodeAfterApprove = await jsonFetch(`${harness.consultaUrl}/nodes/code/NODE-FLOOR-3`, {
      headers: authHeader,
    });
    expect(nodeAfterApprove.status).toBe(200);
    expect(nodeAfterApprove.data.name).toBe("Nodo Piso 3");
    expect(nodeAfterApprove.data.zone_id).toBe(3);

    const brokerEntry = harness.getBrokerProvisionedNode("NODE-FLOOR-3");
    expect(brokerEntry).toEqual({
      username: "NODE-FLOOR-3",
      topic: "sentinel/v1/SB-001/NODE-FLOOR-3/telemetry/aggregate",
    });

    // 4. Health del bridge-3 confirma MQTT conectado tras aplicar la credencial.
    const finalHealth = await jsonFetch(`${harness.bridgeUrl}/health`);
    expect(finalHealth.status).toBe(200);
    expect(finalHealth.data.mqtt_connected["NODE-FLOOR-3"]).toBe(true);

    // 5. El token se entrega una sola vez: un segundo GET con el mismo poll_secret responde 410 Gone.
    const replayRes = await jsonFetch(
      `${harness.consultaUrl}/registrations/${encodeURIComponent(registrationId)}`,
      { headers: { "X-Poll-Secret": pollSecret } },
    );
    expect(replayRes.status).toBe(410);
  });

  it("si el administrador rechaza en el frontend, no crea el nodo y bridge-3 pasa a estado gone", async () => {
    harness = await createLocalRegistrationHarness({ nodeCode: "NODE-FLOOR-3" });
    const authHeader = { Authorization: `Bearer ${harness.validToken}` };

    mounted = await mountRealBuildingDetailPage({
      consultaUrl: harness.consultaUrl,
      escuchaUrl: harness.escuchaUrl,
      token: harness.validToken,
      buildingId: 1,
    });
    await screen.findByText("Sentinel Building");

    const requestRes = await jsonFetch(`${harness.bridgeUrl}/api/registro`, {
      method: "POST",
      headers: authHeader,
      body: { name: "Nodo Piso 3 Rechazado", building_id: 1, zone_id: 3 },
    });
    expect(requestRes.status).toBe(202);

    await screen.findByText("Solicitud de registro: Nodo Piso 3 Rechazado");
    fireEvent.click(screen.getByRole("button", { name: "Rechazar" }));

    await waitFor(() => {
      expect(screen.queryByText("Solicitud de registro: Nodo Piso 3 Rechazado")).toBeNull();
    });

    const nodeLookup = await jsonFetch(`${harness.consultaUrl}/nodes/code/NODE-FLOOR-3`, {
      headers: authHeader,
    });
    expect(nodeLookup.status).toBe(404);

    const pollAfterReject = await jsonFetch(`${harness.bridgeUrl}/api/registro`, {
      headers: authHeader,
    });
    expect(pollAfterReject.status).toBe(200);
    expect(pollAfterReject.data.registrado).toBe(false);
    expect(pollAfterReject.data.credencial_activa).toBe(false);
    expect(pollAfterReject.data.registro.status).toBe("gone");
  });

  it("rechaza con 409 una segunda solicitud mientras bridge-3 ya tiene una pendiente", async () => {
    harness = await createLocalRegistrationHarness({ nodeCode: "NODE-FLOOR-3" });
    const authHeader = { Authorization: `Bearer ${harness.validToken}` };

    const first = await jsonFetch(`${harness.bridgeUrl}/api/registro`, {
      method: "POST",
      headers: authHeader,
      body: { name: "Nodo Piso 3", building_id: 1, zone_id: 3 },
    });
    expect(first.status).toBe(202);

    const duplicate = await jsonFetch(`${harness.bridgeUrl}/api/registro`, {
      method: "POST",
      headers: authHeader,
      body: { name: "Nodo Piso 3", building_id: 1, zone_id: 3 },
    });
    expect(duplicate.status).toBe(409);
  });
});
