import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import FloorEditPage from "./FloorEditPage";

vi.mock("../../features/floors/services/floorsService", () => ({
  floorsService: {
    getMap: vi.fn(),
    update: vi.fn(),
    uploadFloorplan: vi.fn(),
    deleteFloorplan: vi.fn(),
  },
}));
vi.mock("../../shared/services/buildingsService", () => ({
  buildingsService: {
    getById: vi.fn(),
  },
}));
vi.mock("../../shared/services/zonesService", () => ({
  zonesService: {
    create: vi.fn(),
    clearGridCells: vi.fn(),
  },
}));
vi.mock("../../shared/services/nodesService", () => ({
  nodesService: { list: vi.fn() },
}));
vi.mock("../../features/nodes/hooks/useAlertedNodes", () => ({
  useAlertedNodes: () => ({ statusByNode: {} }),
}));
vi.mock("../../shared/hooks/useAuthImage", () => ({
  useAuthImage: (url) => url,
}));

import { floorsService } from "../../features/floors/services/floorsService";
import { buildingsService } from "../../shared/services/buildingsService";
import { zonesService } from "../../shared/services/zonesService";
import { nodesService } from "../../shared/services/nodesService";

afterEach(cleanup);

function renderEditPage(floorId = "10") {
  return render(
    <MemoryRouter initialEntries={[`/panel/floors/${floorId}/edit`]}>
      <Routes>
        <Route path="/panel/floors/:floorId/edit" element={<FloorEditPage />} />
        <Route path="/panel/zones/:zoneId/grid" element={<div>Editor de grilla</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("FloorEditPage (página dedicada con vistas Información, Plano HD y Zonas y grilla)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    buildingsService.getById.mockResolvedValue({ building_id: 1, name: "Sentinel Tower" });
    floorsService.getMap.mockResolvedValue({
      floor: {
        floor_id: 10,
        building_id: 1,
        level: 1,
        name: "Piso 1",
        floorplan_url: "/floors/10/floorplan",
        floorplan_width: 1920,
        floorplan_height: 1080,
        grid_rows: 12,
        grid_cols: 20,
      },
      zones: [
        { zone_id: 21, floor_id: 10, name: "Habitación 1", grid_cells: [{ row: 0, col: 0 }] },
      ],
    });
    nodesService.list.mockResolvedValue([]);
  });

  it("permite editar información del piso y navegar entre las 3 vistas (Información, Plano HD, Zonas y grilla)", async () => {
    floorsService.update.mockResolvedValue({
      floor_id: 10,
      building_id: 1,
      level: 2,
      name: "Piso 1 Renovado",
    });
    zonesService.create.mockResolvedValue({
      zone_id: 22,
      building_id: 1,
      floor_id: 10,
      name: "Cocina",
      grid_cells: [],
    });

    renderEditPage("10");
    await waitFor(() => expect(screen.getByLabelText("Nombre del piso")).toBeTruthy());

    // Vista 1: Información
    fireEvent.change(screen.getByLabelText("Nombre del piso"), { target: { value: "Piso 1 Renovado" } });
    fireEvent.change(screen.getByLabelText("Nivel"), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: /Guardar cambios/i }));
    await waitFor(() =>
      expect(floorsService.update).toHaveBeenCalledWith(10, { name: "Piso 1 Renovado", level: 2 }),
    );

    // Vista 3: Zonas y grilla -> crear nueva zona y ver enlaces al editor de grilla
    fireEvent.click(screen.getByRole("tab", { name: /Zonas y grilla/i }));
    expect(screen.getByRole("link", { name: /Editar grilla → Habitación 1/i }).getAttribute("href")).toBe(
      "/panel/zones/21/grid",
    );

    fireEvent.change(screen.getByLabelText("Nombre de la nueva zona"), { target: { value: "Cocina" } });
    fireEvent.click(screen.getByRole("button", { name: /Agregar zona/i }));
    await waitFor(() =>
      expect(zonesService.create).toHaveBeenCalledWith({
        building_id: 1,
        floor_id: 10,
        name: "Cocina",
      }),
    );
    expect(screen.getByText("Cocina")).toBeTruthy();
  });

  it("en vista Plano HD conserva las marcas si falla el reemplazo y las limpia después de subir si es válido (SCRUM-122)", async () => {
    floorsService.uploadFloorplan.mockRejectedValueOnce(
      new Error("La imagen debe tener resolución mínima HD (1280x720 px)."),
    );

    const { container } = renderEditPage("10");
    await waitFor(() => expect(screen.getByRole("tab", { name: /Plano HD/i })).toBeTruthy());
    fireEvent.click(screen.getByRole("tab", { name: /Plano HD/i }));

    const input = container.querySelector('input[type="file"]');
    fireEvent.change(input, {
      target: { files: [new File(["jpg"], "chico.jpg", { type: "image/jpeg" })] },
    });
    await waitFor(() => expect(screen.getByRole("dialog")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: /Confirmar y continuar/i }));

    await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/1280x720/i));
    expect(zonesService.clearGridCells).not.toHaveBeenCalled();

    // Segundo intento: reemplazo válido -> sube primero, limpia después y redirige al editor de grilla.
    const order = [];
    floorsService.uploadFloorplan.mockImplementationOnce(async () => {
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
    zonesService.clearGridCells.mockImplementationOnce(async () => {
      order.push("clear");
      return {};
    });

    fireEvent.change(input, {
      target: { files: [new File(["jpg"], "fhd.jpg", { type: "image/jpeg" })] },
    });
    await waitFor(() => expect(screen.getByRole("dialog")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: /Confirmar y continuar/i }));

    await waitFor(() => expect(screen.getByText("Editor de grilla")).toBeTruthy());
    expect(order).toEqual(["upload", "clear"]);
  });
});
