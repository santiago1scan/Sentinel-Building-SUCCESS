import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import EventsPage from "./EventsPage";
import ZoneBox from "../../features/floors/molecules/ZoneBox/ZoneBox";

vi.mock("../../shared/services/alertsService", () => ({
  alertsService: {
    listOpen: vi.fn(),
    handle: vi.fn(),
  },
}));
vi.mock("../../shared/services/buildingsService", () => ({
  buildingsService: { list: vi.fn() },
}));
vi.mock("../../shared/services/zonesService", () => ({
  zonesService: { list: vi.fn(), listByBuilding: vi.fn() },
}));
vi.mock("../../features/nodes/hooks/useAlertStream", () => ({
  useAlertStream: () => ({ streamDown: false, version: 0, applyUpdate: vi.fn() }),
}));

import { alertsService } from "../../shared/services/alertsService";
import { buildingsService } from "../../shared/services/buildingsService";
import { zonesService } from "../../shared/services/zonesService";

afterEach(cleanup);

describe("EventsPage y ZoneBox (US1 / SCRUM-5 / SCRUM-40)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    buildingsService.list.mockResolvedValue([{ building_id: 1, name: "Torre Central" }]);
    zonesService.list.mockResolvedValue([
      { zone_id: 10, name: "Zona Afectada" },
      { zone_id: 11, name: "Zona Vacía" },
    ]);
    zonesService.listByBuilding.mockResolvedValue([
      { zone_id: 10, name: "Zona Afectada" },
      { zone_id: 11, name: "Zona Vacía" },
    ]);
  });

  it("muestra eventos ordenados con severidad y desviación y soporta zona sin eventos sin errores", async () => {
    alertsService.listOpen
      .mockResolvedValueOnce([
        {
          alert_id: 1,
          severity: "emergencia",
          alert_type: "out_of_range",
          metric_code: "maximum_c",
          peak_value: 62.5,
          deviation: 22.5,
          unit: "°C",
          node_id: 3,
          node_code: "NODE-1",
          zone_name: "Zona Afectada",
          floor: 1,
          started_at: "2026-12-07T10:00:00Z",
        },
        {
          alert_id: 2,
          severity: "leve",
          alert_type: "out_of_range",
          metric_code: "iaq_index",
          peak_value: 180,
          deviation: 30,
          unit: "IAQ",
          node_id: 4,
          node_code: "NODE-2",
          zone_name: "Zona Afectada",
          floor: 1,
          started_at: "2026-12-07T10:01:00Z",
        },
      ])
      .mockResolvedValueOnce([]);

    render(
      <MemoryRouter>
        <EventsPage />
      </MemoryRouter>,
    );

    await waitFor(() => expect(screen.getByText(/maximum_c \(62.5 °C\)/i)).toBeTruthy());
    expect(screen.getByText(/Desviación: 22\.50 °C/i)).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Zona"), { target: { value: "11" } });
    await waitFor(() =>
      expect(screen.getByText(/No hay eventos activos para los filtros seleccionados/i)).toBeTruthy(),
    );
  });

  it("ZoneBox resalta visualmente la zona afectada y deja normal la zona sin alertas", () => {
    render(
      <MemoryRouter>
        <ZoneBox
          zone={{ zone_id: 10, name: "Zona Afectada", floor_id: 1, grid_cells: [] }}
          nodes={[{ node_id: 1, name: "Nodo 1", code: "N1", alertStatus: "alert" }]}
        />
        <ZoneBox
          zone={{ zone_id: 11, name: "Zona Normal", floor_id: 1, grid_cells: [] }}
          nodes={[{ node_id: 2, name: "Nodo 2", code: "N2", alertStatus: null }]}
        />
      </MemoryRouter>,
    );

    const affected = screen.getByLabelText("Zona Zona Afectada");
    const normal = screen.getByLabelText("Zona Zona Normal");

    expect(affected.getAttribute("data-alert")).toBe("alert");
    expect(screen.getByText("Alerta en zona")).toBeTruthy();
    expect(normal.getAttribute("data-alert")).toBe("none");
  });
});
