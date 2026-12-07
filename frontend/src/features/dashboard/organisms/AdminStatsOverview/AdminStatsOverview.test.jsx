import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import AdminStatsOverview from "./AdminStatsOverview";

vi.mock("../../../../shared/services/buildingsService", () => ({
  buildingsService: { list: vi.fn() },
}));
vi.mock("../../../../shared/services/nodesService", () => ({
  nodesService: { list: vi.fn() },
}));
vi.mock("../../../nodes/hooks/useAlertStream", () => ({
  useAlertStream: vi.fn(),
}));

import { buildingsService } from "../../../../shared/services/buildingsService";
import { nodesService } from "../../../../shared/services/nodesService";
import { useAlertStream } from "../../../nodes/hooks/useAlertStream";

afterEach(cleanup);

describe("AdminStatsOverview", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    buildingsService.list.mockResolvedValue([{ building_id: 1 }, { building_id: 2 }]);
    nodesService.list.mockResolvedValue([{ node_id: 1 }, { node_id: 2 }, { node_id: 3 }]);
  });

  it("muestra los KPIs consolidados en vivo y los enlaces a las secciones del panel", async () => {
    useAlertStream.mockReturnValue({
      alerts: {
        10: { alert_id: 10, node_id: 1, ended_at: null, handled_by_user_id: null },
      },
      ready: true,
      streamDown: false,
    });

    render(
      <MemoryRouter>
        <AdminStatsOverview />
      </MemoryRouter>,
    );

    await waitFor(() => expect(screen.getByText("2")).toBeTruthy());
    expect(screen.getByText("3")).toBeTruthy();
    expect(screen.getByText("1")).toBeTruthy();
    expect(screen.getByText(/Monitoreo SSE activo/i)).toBeTruthy();
    expect(screen.getByRole("link", { name: /Alertas y eventos/i }).getAttribute("href")).toBe("/eventos");
    expect(screen.getByRole("link", { name: /Edificios y planos/i }).getAttribute("href")).toBe("/edificios");
    expect(screen.getByRole("link", { name: /Directorio de nodos/i }).getAttribute("href")).toBe("/nodos");
  });
});
