import { afterEach, describe, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import FloorAlertsHistory from "./FloorAlertsHistory";

afterEach(cleanup);

const ZONES = [
  { zone_id: 1, name: "Zona Norte" },
  { zone_id: 2, name: "Zona Sur" },
];

const NODES = [
  { node_id: 10, code: "NODE-10", name: "Nodo 10", zone_id: 1 },
  { node_id: 20, code: "NODE-20", name: "Nodo 20", zone_id: 2 },
];

const ALERTS = Array.from({ length: 12 }, (_, idx) => ({
  alert_id: idx + 1,
  node_id: idx % 2 === 0 ? 10 : 20,
  zone_id: idx % 2 === 0 ? 1 : 2,
  alert_code: idx === 0 ? "AAA_FIRST" : idx === 11 ? "ZZZ_LAST" : `ALERT_${String(idx + 1).padStart(2, "0")}`,
  severity: idx % 3 === 0 ? "emergencia" : "leve",
  alert_type: "out_of_range",
  started_at: `2026-12-07T${String(10 + idx).padStart(2, "0")}:00:00Z`,
  ended_at: idx >= 6 ? `2026-12-07T${String(10 + idx).padStart(2, "0")}:30:00Z` : null,
  handled_by_user_id: idx === 1 ? 7 : null,
}));

describe("FloorAlertsHistory (Trazabilidad: búsqueda, fechas, orden por columna y paginación)", () => {
  it("pagina con flechas y botones numerados", () => {
    render(
      <MemoryRouter>
        <FloorAlertsHistory alerts={ALERTS} zones={ZONES} nodes={NODES} />
      </MemoryRouter>,
    );

    // Por defecto ordena por Fecha descendente -> ZZZ_LAST (21:00) está en página 1, AAA_FIRST (10:00) en página 2.
    expect(screen.getByRole("button", { name: "Página 1" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByText("ZZZ_LAST")).toBeTruthy();
    expect(screen.queryByText("AAA_FIRST")).toBeNull();

    // Ir a página 2 por número de página.
    fireEvent.click(screen.getByRole("button", { name: "Página 2" }));
    expect(screen.getByRole("button", { name: "Página 2" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByText("AAA_FIRST")).toBeTruthy();

    // Volver a página 1 con la flecha anterior.
    fireEvent.click(screen.getByRole("button", { name: "Página anterior" }));
    expect(screen.getByRole("button", { name: "Página 1" }).getAttribute("aria-current")).toBe("page");
  });

  it("ordena de forma ascendente y descendente al hacer click en cualquier columna", () => {
    render(
      <MemoryRouter>
        <FloorAlertsHistory alerts={ALERTS} zones={ZONES} nodes={NODES} />
      </MemoryRouter>,
    );

    const codeBtn = screen.getByRole("button", { name: "Código" });
    // Primer click -> ascendente (AAA_FIRST primero).
    fireEvent.click(codeBtn);
    const firstRowAsc = screen.getAllByRole("row")[1];
    expect(firstRowAsc.textContent).toContain("AAA_FIRST");

    // Segundo click -> descendente (ZZZ_LAST primero).
    fireEvent.click(codeBtn);
    const firstRowDesc = screen.getAllByRole("row")[1];
    expect(firstRowDesc.textContent).toContain("ZZZ_LAST");
  });

  it("filtra por búsqueda y fechas, valida rango inválido y limpia filtros", () => {
    render(
      <MemoryRouter>
        <FloorAlertsHistory alerts={ALERTS} zones={ZONES} nodes={NODES} />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText("Buscar"), { target: { value: "AAA_FIRST" } });
    expect(screen.getByText("AAA_FIRST")).toBeTruthy();
    expect(screen.queryByText("ZZZ_LAST")).toBeNull();

    fireEvent.change(screen.getByLabelText("Desde"), { target: { value: "2026-12-07T18:00" } });
    fireEvent.change(screen.getByLabelText("Hasta"), { target: { value: "2026-12-07T10:00" } });
    expect(screen.getByRole("alert").textContent).toMatch(/posterior/i);

    fireEvent.click(screen.getByRole("button", { name: "Limpiar filtros" }));
    expect(screen.getByText("ZZZ_LAST")).toBeTruthy();
  });
});
