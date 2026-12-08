import { Link } from "react-router";
import { MdGridOn } from "react-icons/md";
import NodeInfo from "../../../../shared/ui/molecules/nodes/NodeInfo";
import styles from "./ZoneBox.module.css";

/**
 * Tarjeta de zona reutilizable (Atomic Design · Molécula):
 * - variant="compact": apoyo discreto dentro del card de piso en BuildingDetailPage.
 * - variant="featured": tarjeta protagonista y contrastada en FloorDetailPage (estilo estadisticas.png),
 *   sincronizada por color con el plano SVG y con botón de edición de grilla bajo demanda.
 */
function ZoneBox({
  zone,
  nodes,
  severity,
  variant = "compact",
  accentColor = null,
  showGridAction = true,
  gridActionLabel = "Marcar zona",
  active = false,
  onMouseEnter,
  onMouseLeave,
}) {
  const markedCount = zone.grid_cells?.length ?? 0;
  const resolvedSeverity =
    severity ??
    (nodes.some((n) => n.alertStatus === "alert")
      ? "alert"
      : nodes.some((n) => n.alertStatus === "warning")
        ? "warning"
        : "none");

  const cardStyle =
    accentColor && resolvedSeverity === "none"
      ? { "--zone-accent": accentColor }
      : undefined;

  return (
    <section
      className={styles.zone}
      style={cardStyle}
      data-alert={resolvedSeverity}
      data-variant={variant}
      data-active={active ? "true" : "false"}
      aria-label={`Zona ${zone.name}`}
      onMouseEnter={onMouseEnter}
      onMouseLeave={onMouseLeave}
    >
      <div className={styles.head}>
        <div className={styles.meta}>
          <div className={styles.titleRow}>
            {accentColor && (
              <span
                className={styles.colorSwatch}
                style={{ backgroundColor: accentColor }}
                aria-hidden="true"
              />
            )}
            <h3 className={styles.name}>{zone.name}</h3>
            {resolvedSeverity !== "none" ? (
              <span className={styles.alertTag} data-alert={resolvedSeverity}>
                {resolvedSeverity === "alert" ? "Alerta en zona" : "Revisión"}
              </span>
            ) : (
              variant === "featured" && (
                <span className={styles.normalTag}>Normal</span>
              )
            )}
          </div>
          <p className={styles.id}>
            {variant === "featured"
              ? `${nodes.length} nodo(s) · ${markedCount > 0 ? `${markedCount} celda(s) en plano` : "Sin marcar en plano"}`
              : `ID ${zone.zone_id}${markedCount > 0 ? ` · ${markedCount} celdas` : " · sin marcar"}`}
          </p>
        </div>

        {showGridAction && zone.floor_id != null && (
          <Link
            to={`/panel/zones/${zone.zone_id}/grid`}
            className={styles.markBtn}
            aria-label={`${gridActionLabel} ${zone.name}`}
          >
            <MdGridOn aria-hidden="true" />
            {gridActionLabel}
          </Link>
        )}
      </div>

      {nodes.length === 0 ? (
        <p className={styles.empty}>Sin nodos</p>
      ) : (
        <ul className={styles.nodes}>
          {nodes.map((node) => (
            <li key={node.node_id}>
              <Link
                to={`/panel/nodes/${node.node_id}`}
                className={styles.nodeLink}
                aria-label={`Ver métricas de ${node.name}`}
              >
                <NodeInfo node={node} status={node.alertStatus ?? null} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default ZoneBox;
