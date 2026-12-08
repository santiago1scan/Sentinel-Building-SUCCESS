/**
 * Paleta compartida entre el plano SVG (FloorZonesOverlay) y las tarjetas de zona (ZoneBox)
 * para identificar visualmente cada zona de un vistazo.
 */
export const ZONE_PALETTE = [
  {
    accent: "#3b82f6",
    fill: "rgba(59, 130, 246, 0.36)",
    fillActive: "rgba(59, 130, 246, 0.58)",
    stroke: "#60a5fa",
  },
  {
    accent: "#c8ff00",
    fill: "rgba(200, 255, 0, 0.26)",
    fillActive: "rgba(200, 255, 0, 0.48)",
    stroke: "#c8ff00",
  },
  {
    accent: "#14b8a6",
    fill: "rgba(20, 184, 166, 0.36)",
    fillActive: "rgba(20, 184, 166, 0.58)",
    stroke: "#2dd4bf",
  },
  {
    accent: "#a855f7",
    fill: "rgba(168, 85, 247, 0.36)",
    fillActive: "rgba(168, 85, 247, 0.58)",
    stroke: "#c084fc",
  },
  {
    accent: "#f97316",
    fill: "rgba(249, 115, 22, 0.36)",
    fillActive: "rgba(249, 115, 22, 0.58)",
    stroke: "#fb923c",
  },
  {
    accent: "#06b6d4",
    fill: "rgba(6, 182, 212, 0.36)",
    fillActive: "rgba(6, 182, 212, 0.58)",
    stroke: "#22d3ee",
  },
];

export const ALERT_ZONE_COLORS = {
  alert: {
    accent: "#f87171",
    fill: "rgba(239, 68, 68, 0.48)",
    fillActive: "rgba(239, 68, 68, 0.72)",
    stroke: "#fca5a5",
  },
  warning: {
    accent: "#fbbf24",
    fill: "rgba(245, 158, 11, 0.44)",
    fillActive: "rgba(245, 158, 11, 0.68)",
    stroke: "#fcd34d",
  },
};

export function getZoneColor(index, alertTone = null) {
  if (alertTone && ALERT_ZONE_COLORS[alertTone]) {
    return ALERT_ZONE_COLORS[alertTone];
  }
  return ZONE_PALETTE[index % ZONE_PALETTE.length];
}
