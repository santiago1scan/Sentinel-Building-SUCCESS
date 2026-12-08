import { getZoneColor } from "../../zonePalette";
import styles from "./FloorZonesOverlay.module.css";

function zoneAlertTone(nodes = []) {
  if (nodes.some((n) => n.alertStatus === "alert")) return "alert";
  if (nodes.some((n) => n.alertStatus === "warning")) return "warning";
  return null;
}

function getZoneCentroid(cells) {
  let sumX = 0;
  let sumY = 0;
  for (const c of cells) {
    sumX += c.col + 0.5;
    sumY += c.row + 0.5;
  }
  return { x: sumX / cells.length, y: sumY / cells.length };
}

/**
 * Superposición SVG de las celdas marcadas de cada zona sobre el plano del piso.
 * - Comparte paleta con ZoneBox para correspondencia visual inmediata.
 * - Resalta zonas en alerta (rojo/ámbar) y responde al hover/selección (`activeZoneId`).
 * - Con `showLabels`, muestra el nombre de cada zona directamente sobre el plano.
 */
function FloorZonesOverlay({
  floor,
  zones = [],
  nodesByZone = {},
  activeZoneId = null,
  showLabels = false,
}) {
  const rows = floor?.grid_rows ?? 12;
  const cols = floor?.grid_cols ?? 20;
  const markedZones = zones
    .map((zone, index) => ({ zone, index }))
    .filter(({ zone }) => zone.grid_cells?.length > 0);
  if (markedZones.length === 0) return null;

  const hasActive = activeZoneId != null;

  return (
    <svg
      className={styles.svg}
      viewBox={`0 0 ${cols} ${rows}`}
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      {markedZones.map(({ zone, index }) => {
        const tone = zoneAlertTone(nodesByZone[zone.zone_id]);
        const colors = getZoneColor(index, tone);
        const isActive = activeZoneId === zone.zone_id;
        const opacity = hasActive && !isActive ? 0.34 : 1;
        const centroid = showLabels ? getZoneCentroid(zone.grid_cells) : null;
        const shortLabel =
          zone.name.length > 16 ? `${zone.name.slice(0, 15)}…` : zone.name;
        const pillW = Math.min(cols - 0.4, Math.max(2.6, shortLabel.length * 0.28 + 0.8));
        const pillH = Math.max(0.68, rows * 0.068);
        const labelX = centroid
          ? Math.min(Math.max(centroid.x, pillW / 2 + 0.15), cols - pillW / 2 - 0.15)
          : 0;
        const labelY = centroid
          ? Math.min(Math.max(centroid.y, pillH / 2 + 0.15), rows - pillH / 2 - 0.15)
          : 0;

        return (
          <g
            key={zone.zone_id}
            className={styles.zoneGroup}
            style={{ opacity }}
            data-zone-id={zone.zone_id}
            data-active={isActive ? "true" : "false"}
            data-tone={tone ?? "normal"}
          >
            {zone.grid_cells.map((cell) => (
              <rect
                key={`${cell.row}:${cell.col}`}
                x={cell.col}
                y={cell.row}
                width={1}
                height={1}
                fill={isActive ? colors.fillActive : colors.fill}
                stroke={colors.stroke}
                strokeWidth={isActive ? 0.11 : 0.065}
              />
            ))}

            {showLabels && centroid && (
              <g className={styles.labelGroup}>
                <rect
                  x={labelX - pillW / 2}
                  y={labelY - pillH / 2}
                  width={pillW}
                  height={pillH}
                  rx={pillH * 0.42}
                  fill="rgba(5, 8, 17, 0.86)"
                  stroke={colors.stroke}
                  strokeWidth={isActive ? 0.08 : 0.05}
                />
                <text
                  x={labelX}
                  y={labelY + pillH * 0.04}
                  textAnchor="middle"
                  dominantBaseline="middle"
                  fill="#f8fafc"
                  fontSize={pillH * 0.5}
                  fontWeight="700"
                  fontFamily="var(--font-sans, sans-serif)"
                >
                  {shortLabel}
                </text>
              </g>
            )}
          </g>
        );
      })}
    </svg>
  );
}

export default FloorZonesOverlay;
