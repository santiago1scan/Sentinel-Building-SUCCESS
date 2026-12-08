import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import FloorDetailPage from "./FloorDetailPage";

vi.mock("../../features/floors/services/floorsService", () => ({
  floorsService: {
    getMap: vi.fn(),
    update: vi.fn(),
    uploadFloorplan: vi.fn(),
    deleteFloorplan: vi.fn(),
  },
}));
vi.mock("../../shared/services/zonesService", () => ({
  zonesService: {
    clearGridCells: vi.fn(),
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
import { zonesService } from "../../shared/services/zonesService";
import { nodesService } from "../../shared/services/nodesService";
import { alertsService } from "../../shared/services/alertsService";

afterEach(cleanup);

function renderPage(floorId = "10") {
  return render(
    <MemoryRouter initialEntries={[`/panel/floors/${floorId}`]}>
      <Routes>
        <Route path="/panel/floors/:floorId" element={<FloorDetailPage />} />
        <Route path="/panel/zones/:zoneId/grid" element={<div>Editor de grilla</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("FloorDetailPage (US35 / SCRUM-143..148 y modo edición)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("muestra plano, zonas, nodos y alertas; al pulsar Editar piso muestra edición de info, plano y grilla", async () => {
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
    floorsService.update.mockResolvedValue({
      floor_id: 10,
      building_id: 1,
      level: 2,
      name: "Piso 1 Renovado",
    });

    const { container } = renderPage("10");

    await waitFor(() => expect(screen.getByText("Piso 1")).toBeTruthy());
    // En modo lectura no se muestran controles de edición todavía.
    expect(container.querySelector('input[type="file"]')).toBeNull();
    expect(screen.queryByRole("link", { name: /Editar grilla/i })).toBeNull();
    expect(screen.getByRole("link", { name: /Ver métricas de Nodo 1/i }).getAttribute("href")).toBe("/panel/nodes/31");
    expect(screen.getByText("HOTSPOT")).toBeTruthy();
    expect(screen.queryByText("VIBRATION_HIGH")).toBeNull();

    // Al activar "Editar piso" aparecen las 3 opciones: info del piso, plano y grilla de zonas.
    fireEvent.click(screen.getByRole("button", { name: /Editar piso/i }));
    expect(container.querySelector('input[type="file"]')).toBeTruthy();
    const gridLinks = screen.getAllByRole("link", { name: /Editar grilla/i });
    expect(gridLinks.some((el) => el.getAttribute("href") === "/panel/zones/21/grid")).toBe(true);

    // Editar información del piso y guardar.
    fireEvent.change(screen.getByLabelText("Nombre del piso"), { target: { value: "Piso 1 Renovado" } });
    fireEvent.change(screen.getByLabelText("Nivel"), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: /Guardar cambios/i }));

    await waitFor(() => expect(floorsService.update).toHaveBeenCalledWith(10, { name: "Piso 1 Renovado", level: 2 }));
    expect(screen.getByText("Piso 1 Renovado")).toBeTruthy();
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

  it("si falla el reemplazo del plano no borra las zonas marcadas existentes (SCRUM-122)", async () => {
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
      zones: [{ zone_id: 21, floor_id: 10, name: "Pasillo Norte", grid_cells: [{ row: 0, col: 0 }] }],
    });
    nodesService.list.mockResolvedValue([]);
    alertsService.list.mockResolvedValue([]);
    floorsService.uploadFloorplan.mockRejectedValue(
      new Error("La imagen debe tener resolución mínima HD (1280x720 px)."),
    );

    const { container } = renderPage("10");
    await waitFor(() => expect(screen.getByText("Piso 1")).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: /Editar piso/i }));
    const input = container.querySelector('input[type="file"]');
    const file = new File(["jpg-bytes"], "plano-chico.jpg", { type: "image/jpeg" });
    fireEvent.change(input, { target: { files: [file] } });

    await waitFor(() => expect(screen.getByRole("dialog")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: /Confirmar y continuar/i }));

    await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/1280x720/i));
    expect(zonesService.clearGridCells).not.toHaveBeenCalled();
    expect(screen.queryByText("Editor de grilla")).toBeNull();
  });

  it("al confirmar un reemplazo válido limpia las zonas después de subir y redirige al editor (SCRUM-122)", async () => {
    const order = [];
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
      zones: [{ zone_id: 21, floor_id: 10, name: "Pasillo Norte", grid_cells: [{ row: 0, col: 0 }] }],
    });
    nodesService.list.mockResolvedValue([]);
    alertsService.list.mockResolvedValue([]);
    floorsService.uploadFloorplan.mockImplementation(async () => {
      order.push("upload");
      return {
        floor_id: 10,
        building_id: 1,
        level: 1,
        name: "Piso 1",
        floorplan_url: "/floors/10/floorplan",
        floorplan_width: 1920,
        floorplan_height: 1080,
      };
    });
    zonesService.clearGridCells.mockImplementation(async () => {
      order.push("clear");
      return {};
    });

    const { container } = renderPage("10");
    await waitFor(() => expect(screen.getByText("Piso 1")).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: /Editar piso/i }));
    const input = container.querySelector('input[type="file"]');
    const file = new File(["jpg-bytes"], "plano-hd.jpg", { type: "image/jpeg" });
    fireEvent.change(input, { target: { files: [file] } });

    await waitFor(() => expect(screen.getByRole("dialog")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: /Confirmar y continuar/i }));

    await waitFor(() => expect(screen.getByText("Editor de grilla")).toBeTruthy());
    expect(order).toEqual(["upload", "clear"]);
    expect(zonesService.clearGridCells).toHaveBeenCalledWith(21);
  });
});
