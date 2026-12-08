import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render } from "@testing-library/react";
import LineChart from "./LineChart";

afterEach(cleanup);

describe("LineChart (US2 / SCRUM-8: huecos no_data y lecturas recuperadas)", () => {
  it("corta la línea en ventanas no_data en lugar de rellenar con ceros y marca en otro color las lecturas recuperadas", () => {
    const base = Date.parse("2026-12-07T10:00:00Z");
    const { container } = render(
      <LineChart
        title="Temperatura"
        unit="°C"
        series={[
          {
            id: "avg",
            label: "Promedio",
            points: [
              { x: base, y: 22.0 },
              { x: base + 1800_000, y: 23.0 },
              { x: base + 3600_000, y: null, no_data: true },
              { x: base + 5400_000, y: 24.5, recovered: true },
              { x: base + 7200_000, y: 25.0, recovered: true },
            ],
          },
        ]}
      />,
    );

    // Dos segmentos separados por el hueco no_data (no una sola línea continua ni ceros).
    const polylines = container.querySelectorAll("polyline");
    expect(polylines.length).toBe(2);

    // Los 2 puntos sincronizados tras la reconexión se destacan con data-recovered="true".
    const recoveredDots = container.querySelectorAll('circle[data-recovered="true"]');
    expect(recoveredDots.length).toBe(2);
  });
});
