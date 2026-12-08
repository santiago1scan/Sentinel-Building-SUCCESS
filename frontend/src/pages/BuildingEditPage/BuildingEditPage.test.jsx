import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import BuildingEditPage from "./BuildingEditPage";

vi.mock("../../shared/services/buildingsService", () => ({
  buildingsService: {
    getById: vi.fn(),
    update: vi.fn(),
    uploadPhoto: vi.fn(),
    deletePhoto: vi.fn(),
  },
}));
vi.mock("../../features/floors/services/floorsService", () => ({
  floorsService: {
    listByBuilding: vi.fn(),
    create: vi.fn(),
  },
}));
vi.mock("../../shared/services/zonesService", () => ({
  zonesService: { listByBuilding: vi.fn() },
}));
vi.mock("../../shared/hooks/useAuthImage", () => ({
  useAuthImage: (url) => url,
}));

import { buildingsService } from "../../shared/services/buildingsService";
import { floorsService } from "../../features/floors/services/floorsService";
import { zonesService } from "../../shared/services/zonesService";

afterEach(cleanup);

function renderEditPage() {
  return render(
    <MemoryRouter initialEntries={["/panel/builders/1/edit"]}>
      <Routes>
        <Route path="/panel/builders/:buildingId/edit" element={<BuildingEditPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("BuildingEditPage (página dedicada con vistas Información, Foto y Pisos)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    buildingsService.getById.mockResolvedValue({
      building_id: 1,
      name: "Sentinel Building",
      address: "Calle 5 # 10-20",
      photo_url: "/buildings/1/photo",
    });
    floorsService.listByBuilding.mockResolvedValue([
      { floor_id: 1, building_id: 1, level: 1, name: "Piso 1", floorplan_url: null },
    ]);
    zonesService.listByBuilding.mockResolvedValue([]);
  });

  it("edita información y foto del edificio en Información y agrega un nuevo piso en Pisos", async () => {
    buildingsService.update.mockResolvedValue({
      building_id: 1,
      name: "Sentinel Tower II",
      address: "Av. Principal 100",
    });
    floorsService.create.mockResolvedValue({
      floor_id: 2,
      building_id: 1,
      level: 2,
      name: "Piso 2 · Nuevo",
      floorplan_url: null,
    });

    const { container } = renderEditPage();
    await waitFor(() => expect(screen.getByLabelText("Nombre del edificio")).toBeTruthy());

    // Vista 1: Información (incluye formulario y foto del edificio, sin KPI "Foto: Sí")
    expect(container.querySelector('input[type="file"]')).toBeTruthy();
    expect(screen.queryByText("Sí")).toBeNull();
    fireEvent.change(screen.getByLabelText("Nombre del edificio"), {
      target: { value: "Sentinel Tower II" },
    });
    fireEvent.change(screen.getByLabelText("Dirección"), {
      target: { value: "Av. Principal 100" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Guardar edificio/i }));
    await waitFor(() =>
      expect(buildingsService.update).toHaveBeenCalledWith(1, {
        name: "Sentinel Tower II",
        address: "Av. Principal 100",
      }),
    );

    // Vista 2: Pisos -> agregar nuevo piso
    fireEvent.click(screen.getByRole("tab", { name: /Pisos/i }));
    fireEvent.change(screen.getByLabelText("Nombre del piso (opcional)"), {
      target: { value: "Piso 2 · Nuevo" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Agregar piso/i }));
    await waitFor(() =>
      expect(floorsService.create).toHaveBeenCalledWith({
        building_id: 1,
        level: 2,
        name: "Piso 2 · Nuevo",
      }),
    );
    expect(screen.getByText("Piso 2 · Nuevo")).toBeTruthy();
  });
});
