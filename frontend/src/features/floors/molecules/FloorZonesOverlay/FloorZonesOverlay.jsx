import styles from "./FloorZonesOverlay.module.css";

const ZONE_PALETTE = [
  { fill: "rgba(30, 64, 175, 0.45)", stroke: "rgba(30, 64, 175, 0.9)" },
  { fill: "rgba(13, 148, 136, 0.45)", stroke: "rgba(13, 148, 136, 0.9)" },
  { fill: "rgba(124, 58, 237, 0.45)", stroke: "rgba(124, 58, 237, 0.9)" },
  { fill: "rgba(21, 128, 61, 0.45)", stroke: "rgba(21, 128, 61, 0.9)" },
];

const ALERT_COLORS = {
  alert: { fill: "rgba(153, 27, 27, 0.55)", stroke: "rgba(153, 27, 27, 0.95)" },
  warning: { fill: "rgba(161, 98, 7, 0.5)", stroke: "rgba(161, 98, 7, 0.95)" },
};

function zoneAlertTone(nodes = []) {
  if (nodes.some((n) => n.alertStatus === "alert")) return "alert";
  if (nodes.some((n) => n.alertStatus === "warning")) return "warning";
  return null;
}

/**
 * Superposición SVG ligera de las celdas marcadas de cada zona sobre el plano del piso.
 * Si algún nodo de la zona tiene alerta activa, pinta esa zona en rojo o ámbar en vivo.
 */
function FloorZonesOverlay({ floor, zones = [], nodesByZone = {} }) {
  const rows = floor?.grid_rows ?? 12;
  const cols = floor?.grid_cols ?? 20;
  const markedZones = zones.filter((z) => z.grid_cells?.length > 0);
  if (markedZones.length === 0) return null;

  return (
    <svg
      className={styles.svg}
      viewBox={`0 0 ${cols} ${rows}`}
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      {markedZones.map((zone, index) => {
        const tone = zoneAlertTone(nodesByZone[zone.zone_id]);
        const colors = tone ? ALERT_COLORS[tone] : ZONE_PALETTE[index % ZONE_PALETTE.length];
        return (
          <g key={zone.zone_id}>
            {zone.grid_cells.map((cell) => (
              <rect
                key={`${cell.row}:${cell.col}`}
                x={cell.col}
                y={cell.row}
                width={1}
                height={1}
                fill={colors.fill}
                stroke={colors.stroke}
                strokeWidth={0.06}
              />
            ))}
          </g>
        );
      })}
    </svg>
  );
}

export default FloorZonesOverlay;
