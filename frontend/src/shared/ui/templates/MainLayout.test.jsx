import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";

vi.mock("../../../features/login/services/authService", () => ({
  authService: {
    signOut: vi.fn(),
    onSessionChange: vi.fn(),
  },
}));

import { authService } from "../../../features/login/services/authService";
import MainLayout from "./MainLayout";

function renderLayout() {
  return render(
    <MemoryRouter initialEntries={["/panel"]}>
      <Routes>
        <Route
          path="/panel"
          element={
            <MainLayout title="Panel principal" subtitle="Monitoreo">
              <p>Contenido del panel</p>
            </MainLayout>
          }
        />
        <Route path="/login" element={<p>Pantalla de login</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("MainLayout (header superior estilo Home y logout)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authService.signOut.mockResolvedValue();
    authService.onSessionChange.mockImplementation((cb) => {
      cb({ displayName: "Santiago", email: "santiago@sentinel.local" });
      return () => {};
    });
  });

  afterEach(cleanup);

  it("muestra la navegación principal en el header superior con las 5 secciones", () => {
    renderLayout();

    expect(screen.getByRole("link", { name: "Sentinel Building" }).getAttribute("href")).toBe("/panel");
    expect(screen.getByRole("link", { name: "Panel" }).getAttribute("href")).toBe("/panel");
    expect(screen.getByRole("link", { name: "Edificios" }).getAttribute("href")).toBe("/edificios");
    expect(screen.getByRole("link", { name: "Nodos sensores" }).getAttribute("href")).toBe("/nodos");
    expect(screen.getByRole("link", { name: "Eventos" }).getAttribute("href")).toBe("/eventos");
    expect(screen.getByRole("link", { name: "Historial" }).getAttribute("href")).toBe("/historial");
    expect(screen.getByText("santiago@sentinel.local")).toBeTruthy();
  });

  it("cierra sesión al pulsar Cerrar sesión y redirige a /login", async () => {
    renderLayout();

    fireEvent.click(screen.getByRole("button", { name: /Cerrar sesión/i }));

    await waitFor(() => expect(authService.signOut).toHaveBeenCalledTimes(1));
    expect(await screen.findByText("Pantalla de login")).toBeTruthy();
  });
});
