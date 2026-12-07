import { describe, it, expect, afterEach } from "vitest";
import { render, screen, cleanup, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import HomePage from "./HomePage";

function renderHome() {
  return render(
    <MemoryRouter>
      <HomePage />
    </MemoryRouter>,
  );
}

describe("HomePage (landing page pública)", () => {
  afterEach(() => {
    cleanup();
  });

  it("presenta el proyecto con su propuesta de valor y secciones de servicios", () => {
    renderHome();

    expect(screen.getByRole("link", { name: "Sentinel Building" })).toBeTruthy();
    expect(screen.getByText(/conecta los sensores de cada edificio/i)).toBeTruthy();
    expect(screen.getByRole("heading", { name: /Monitoreo Estructural y Ambiental/i })).toBeTruthy();
    expect(screen.getByRole("heading", { name: /Resiliencia Offline y Malla LoRa/i })).toBeTruthy();
    expect(screen.getByRole("heading", { name: /Coordinación de Emergencias y Brigadistas/i })).toBeTruthy();
  });

  it("permite alternar hotspots interactivos sobre el edificio en el hero", () => {
    renderHome();

    expect(screen.getByText(/Detección térmica por zonas/i)).toBeTruthy();
    fireEvent.click(screen.getAllByRole("button", { name: /Respaldo LoRa SX1262/i })[0]);
    expect(screen.getByText(/Continuidad total sin Internet/i)).toBeTruthy();
  });

  it("el encabezado y los llamados a la acción llevan al login", () => {
    renderHome();

    const headerLogin = screen.getByRole("banner").querySelector("a[href='/login']");
    expect(headerLogin).toBeTruthy();
    expect(headerLogin.textContent).toMatch(/Iniciar sesión/i);

    const cta = screen.getByRole("link", { name: /Acceder al panel/i });
    expect(cta.getAttribute("href")).toBe("/login");
  });
});
