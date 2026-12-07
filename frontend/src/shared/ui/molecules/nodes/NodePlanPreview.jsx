import { MdMap } from "react-icons/md";
import { useNodeZoneMap } from "../../../../features/nodes/hooks/useNodeZoneMap";
import FloorZonesOverlay from "../../../../features/floors/molecules/FloorZonesOverlay/FloorZonesOverlay";
import { useAuthImage } from "../../../hooks/useAuthImage";
import styles from "./NodePlanPreview.module.css";

/**
 * Vista previa compacta del plano del piso del nodo con su zona marcada en la grilla.
 * Reutilizable en las cards de nodo (/panel y /nodos).
 */
function NodePlanPreview({ node, alertStatus = null }) {
  const { zone, floor } = useNodeZoneMap(node?.zone_id ?? null);
  const planSrc = useAuthImage(floor?.floorplan_url ?? null);

  if (!planSrc || !floor) {
    return (
      <div className={styles.placeholder} aria-hidden="true">
        <MdMap className={styles.icon} />
        <span>Sin plano del piso</span>
      </div>
    );
  }

  const zones = zone ? [zone] : [];
  const nodesByZone = zone
    ? { [zone.zone_id]: [{ ...node, alertStatus }] }
    : {};

  return (
    <div className={styles.wrap}>
      <img
        src={planSrc}
        alt={`Plano del piso de ${node.name || node.code}`}
        className={styles.image}
      />
      <FloorZonesOverlay floor={floor} zones={zones} nodesByZone={nodesByZone} />
    </div>
  );
}

export default NodePlanPreview;
