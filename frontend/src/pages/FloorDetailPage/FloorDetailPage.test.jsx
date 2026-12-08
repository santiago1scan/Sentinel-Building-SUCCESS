import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import FloorDetailPage from "./FloorDetailPage";

vi.mock("../../features/floors/services/floorsService", () => ({
  floorsService: {
    getMap: vi.fn(),
  },
}));
vi.mock("../../shared/services/buildingsService", () => ({
  buildingsService: {
    getById: vi.fn(),
  },
}));
vi.mock("../../shared/services/nodesService", () => ({
  nodesService: { list: vi.fn() },
}));
vi.mock("../../shared/services/alertsService", () => ({
  alertsService: { list: vi.fn() },
}));
vi.mock("../../features/nodes/hooks/useAlertedNodes", () => ({
  useAlertedNodes: () => ({ statusByNode: {} }),
}));
vi.mock("../../shared/hooks/useAuthImage", () => ({
  useAuthImage: (url) => url,
}));

import { floorsService } from "../../features/floors/services/floorsService";
import { buildingsService } from "../../shared/services/buildingsService";
import { nodesService } from "../../shared/services/nodesService";
import { alertsService } from "../../shared/services/alertsService";

afterEach(cleanup);

function renderPage(floorId = "10") {
  return render(
    <MemoryRouter initialEntries={[`/panel/floors/${floorId}`]}>
      <Routes>
        <Route path="/panel/floors/:floorId" element={<FloorDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("FloorDetailPage (vista de monitoreo con enlace a edición dedicada)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    buildingsService.getById.mockResolvedValue({
      building_id: 1,
      name: "Sentinel Tower",
      address: "Calle 10 # 5-20",
      photo_url: "/buildings/1/photo",
    });
  });

  it("muestra foto del edificio, plano, zonas, nodos, alertas y enlace a /panel/floors/10/edit", async () => {
    floorsService.getMap.mockResolvedValue({
      floor: {
        floor_id: 10,
        building_id: 1,
        level: 1,
        name: "Piso 1",
        floorplan_url: "/floors/10/floorplan",
        floorplan_width: 1280,
        floorplan_height: 720,
        grid_rows: 4,
        grid_cols: 6,
      },
      zones: [
        { zone_id: 21, floor_id: 10, name: "Pasillo Norte", grid_cells: [{ row: 0, col: 0 }] },
      ],
    });
    nodesService.list.mockResolvedValue([
      { node_id: 31, code: "NODE-FLOOR-1", name: "Nodo 1", zone_id: 21 },
      { node_id: 99, code: "NODE-OTHER", name: "Otro Piso", zone_id: 999 },
    ]);
    alertsService.list.mockResolvedValue([
      { alert_id: 501, node_id: 31, zone_id: 21, alert_code: "HOTSPOT", started_at: "2026-12-06T12:00:00Z" },
      { alert_id: 502, node_id: 99, zone_id: 999, alert_code: "VIBRATION_HIGH", started_at: "2026-12-06T12:00:00Z" },
    ]);

    const { container } = renderPage("10");

    await waitFor(() => expect(screen.getByText("Piso 1")).toBeTruthy());
    expect(screen.getByAltText("Foto de Sentinel Tower").getAttribute("src")).toBe("/buildings/1/photo");
    expect(screen.getByRole("link", { name: /Editar piso/i }).getAttribute("href")).toBe("/panel/floors/10/edit");
    expect(container.querySelector('input[type="file"]')).toBeNull();
    expect(screen.getByRole("link", { name: /Ver métricas de Nodo 1/i }).getAttribute("href")).toBe("/panel/nodes/31");
    expect(screen.getByText("HOTSPOT")).toBeTruthy();
    expect(screen.queryByText("VIBRATION_HIGH")).toBeNull();
  });

  it("muestra estados vacíos claros cuando faltan plano, zonas, nodos y alertas (SCRUM-148)", async () => {
    floorsService.getMap.mockResolvedValue({
      floor: { floor_id: 11, building_id: 1, level: 2, name: "Piso 2", floorplan_url: null },
      zones: [],
    });
    nodesService.list.mockResolvedValue([]);
    alertsService.list.mockResolvedValue([]);

    renderPage("11");

    await waitFor(() => expect(screen.getByText("Piso 2")).toBeTruthy());
    expect(screen.getByText(/todavía no tiene un plano cargado/i)).toBeTruthy();
    expect(screen.getByText(/No hay zonas registradas en este piso/i)).toBeTruthy();
    expect(screen.getByText(/No hay nodos asignados/i)).toBeTruthy();
    expect(screen.getByText(/Sin alertas registradas para este piso/i)).toBeTruthy();
  });
});
