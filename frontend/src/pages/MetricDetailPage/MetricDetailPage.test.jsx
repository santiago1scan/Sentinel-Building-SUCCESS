import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import MetricDetailPage from "./MetricDetailPage";

vi.mock("../../shared/services/nodesService", () => ({
  nodesService: {
    getById: vi.fn(),
    listSensors: vi.fn(),
    listReceivedReadings: vi.fn(),
  },
}));
vi.mock("../../shared/services/readingsService", () => ({
  sensorTypesService: { list: vi.fn() },
}));
vi.mock("../../shared/services/alertsService", () => ({
  alertsService: { list: vi.fn() },
}));

import { nodesService } from "../../shared/services/nodesService";
import { sensorTypesService } from "../../shared/services/readingsService";
import { alertsService } from "../../shared/services/alertsService";

afterEach(cleanup);

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/panel/nodes/1/metrics/10/100"]}>
      <Routes>
        <Route path="/panel/nodes/:nodeId/metrics/:sensorId/:metricId" element={<MetricDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("MetricDetailPage (SCRUM-138 / SCRUM-139)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    const nowIso = new Date().toISOString();
    nodesService.getById.mockResolvedValue({ node_id: 1, code: "NODE-FLOOR-1", name: "Nodo Piso 1" });
    nodesService.listSensors.mockResolvedValue([
      { sensor_id: 10, code: "AMG8833-1", sensor_type_id: 2 },
    ]);
    sensorTypesService.list.mockResolvedValue([
      {
        sensor_type_id: 2,
        name: "AMG8833",
        metrics: [{ metric_id: 100, metric_code: "maximum_c", name: "Temp. máxima", unit: "°C", normal_minimum: 15, normal_maximum: 40 }],
      },
    ]);
    nodesService.listReceivedReadings.mockResolvedValue([
      { reading_id: 1, sensor_id: 10, metric_id: 100, measured_at: nowIso, measured_value: 44.5, aggregation: "raw" },
    ]);
    alertsService.list.mockResolvedValue([
      { alert_id: 77, sensor_id: 10, metric_id: 100, alert_code: "HOTSPOT", peak_value: 44.5, started_at: nowIso },
    ]);
  });

  it("muestra la gráfica expandida, el último valor y el historial de alertas de la métrica (SCRUM-138)", async () => {
    renderPage();

    await waitFor(() =>
      expect(screen.getByRole("heading", { name: /Temp\. máxima · AMG8833-1/i })).toBeTruthy(),
    );
    expect(screen.getByText("HOTSPOT")).toBeTruthy();
    expect(screen.getByRole("button", { name: /Últimas 24 horas/i })).toBeTruthy();
  });

  it("muestra error de validación si start > end sin recargar ni borrar los datos visibles (SCRUM-139)", async () => {
    renderPage();

    await waitFor(() => expect(screen.getByText("HOTSPOT")).toBeTruthy());
    const callsBefore = nodesService.listReceivedReadings.mock.calls.length;

    fireEvent.change(screen.getByLabelText("Desde"), { target: { value: "2026-12-06T18:00" } });
    fireEvent.change(screen.getByLabelText("Hasta"), { target: { value: "2026-12-06T12:00" } });
    fireEvent.click(screen.getByRole("button", { name: /Aplicar rango/i }));

    expect(screen.getByRole("alert").textContent).toMatch(/no puede ser mayor/i);
    expect(nodesService.listReceivedReadings.mock.calls.length).toBe(callsBefore);
    expect(screen.getByText("HOTSPOT")).toBeTruthy();
  });
});
