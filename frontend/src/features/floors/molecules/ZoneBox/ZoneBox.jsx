import { Link } from "react-router";
import { MdGridOn } from "react-icons/md";
import NodeInfo from "../../../../shared/ui/molecules/nodes/NodeInfo";
import styles from "./ZoneBox.module.css";

/**
 * Una zona del piso: información de apoyo discreta cuando opera normal;
 * se destaca visualmente solo cuando algún nodo de la zona presenta alerta o revisión.
 */
function ZoneBox({ zone, nodes, severity }) {
  const markedCount = zone.grid_cells?.length ?? 0;
  const resolvedSeverity =
    severity ??
    (nodes.some((n) => n.alertStatus === "alert")
      ? "alert"
      : nodes.some((n) => n.alertStatus === "warning")
        ? "warning"
        : "none");

  return (
    <section
      className={styles.zone}
      data-alert={resolvedSeverity}
      aria-label={`Zona ${zone.name}`}
    >
      <div className={styles.head}>
        <div className={styles.meta}>
          <div className={styles.titleRow}>
            <h3 className={styles.name}>{zone.name}</h3>
            {resolvedSeverity !== "none" && (
              <span className={styles.alertTag} data-alert={resolvedSeverity}>
                {resolvedSeverity === "alert" ? "Alerta en zona" : "Revisión"}
              </span>
            )}
          </div>
          <p className={styles.id}>
            ID {zone.zone_id}
            {markedCount > 0 ? ` · ${markedCount} celdas` : " · sin marcar"}
          </p>
        </div>

        {zone.floor_id != null && (
          <Link
            to={`/panel/zones/${zone.zone_id}/grid`}
            className={styles.markBtn}
            aria-label={`Marcar zona ${zone.name}`}
          >
            <MdGridOn aria-hidden="true" />
            Marcar zona
          </Link>
        )}
      </div>

      {nodes.length === 0 ? (
        <p className={styles.empty}>Sin nodos</p>
      ) : (
        <ul className={styles.nodes}>
          {nodes.map((node) => (
            <li key={node.node_id}>
              <Link to={`/panel/nodes/${node.node_id}`} className={styles.nodeLink} aria-label={`Ver métricas de ${node.name}`}>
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
