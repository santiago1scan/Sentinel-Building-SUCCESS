import { Link } from "react-router";
import { MdGridOn } from "react-icons/md";
import NodeInfo from "../../../../shared/ui/molecules/nodes/NodeInfo";
import styles from "./ZoneBox.module.css";

/** Una zona del piso: su nombre, botón para marcar/editar su cuadrícula y los nodos que están en ella. */
function ZoneBox({ zone, nodes }) {
  const markedCount = zone.grid_cells?.length ?? 0;

  return (
    <section className={styles.zone} aria-label={`Zona ${zone.name}`}>
      <div className={styles.head}>
        <div>
          <h3 className={styles.name}>{zone.name}</h3>
          <p className={styles.id}>
            ID: {zone.zone_id}
            {markedCount > 0 ? ` · ${markedCount} celdas` : ""}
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
