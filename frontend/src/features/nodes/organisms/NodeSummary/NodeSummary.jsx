import { useNodeZoneMap } from "../../hooks/useNodeZoneMap";
import { useAuthImage } from "../../../../shared/hooks/useAuthImage";
import FloorZonesOverlay from "../../../floors/molecules/FloorZonesOverlay/FloorZonesOverlay";
import StatTile from "../../molecules/StatTile/StatTile";
import { formatDuration } from "../../nodeMetrics";
import styles from "./NodeSummary.module.css";

/**
 * Encabezado del nodo y sus datos resumidos: si el piso de su zona tiene plano cargado,
 * lo muestra a la izquierda (30%) con la zona marcada y toda la información del nodo a la derecha (70%).
 */
function NodeSummary({ node, sensorCount, readingCount, connectivity, relay = null, alertStatus = null }) {
  const { zone, floor } = useNodeZoneMap(node.zone_id);
  const floorplanSrc = useAuthImage(floor?.floorplan_url ?? null);
  const hasMap = Boolean(floorplanSrc && floor);

  const nodesByZone =
    zone && alertStatus
      ? { [zone.zone_id]: [{ node_id: node.node_id, alertStatus }] }
      : {};

  return (
    <div className={styles.wrapper} data-has-map={hasMap ? "true" : "false"}>
      {hasMap && (
        <figure className={styles.mapCol} style={{ margin: 0 }}>
          <div className={styles.mapStage}>
            <img
              src={floorplanSrc}
              alt={`Plano de ${floor.name}`}
              className={styles.mapImg}
            />
            {zone && (
              <FloorZonesOverlay
                floor={floor}
                zones={[zone]}
                nodesByZone={nodesByZone}
              />
            )}
          </div>
          <figcaption className={styles.mapCaption}>
            {[floor.name, zone?.name].filter(Boolean).join(" · ")}
          </figcaption>
        </figure>
      )}

      <div className={styles.infoCol}>
        <header className={styles.header}>
          <h2 className={styles.name}>{node.name}</h2>
          <p className={styles.sub}>
            ID {node.node_id} · {node.code} · {zone?.name ?? `Zona #${node.zone_id}`}
          </p>
        </header>

        <dl className={styles.stats}>
          <StatTile
            label="Conexión"
            value={relay ? "Modo relay" : connectivity.connected ? "Conectado" : "Desconectado"}
            hint={
              relay
                ? relay.relayNode
                  ? `Sin Wi-Fi · Enviando información por ${relay.relayNode}`
                  : "Sin Wi-Fi · Enviando información por nodo vecino"
                : connectivity.connected
                  ? `Desde ${new Date(connectivity.connectedSince).toLocaleString("es")}`
                  : "Sin sesión abierta"
            }
          />
          <StatTile
            label="Tiempo conectado"
            value={formatDuration(connectivity.connectedMs)}
            hint={`${connectivity.sessions} sesiones`}
          />
          <StatTile label="Sensores" value={sensorCount} />
          <StatTile label="Lecturas recibidas" value={readingCount} />
          <StatTile label="Registrado" value={new Date(node.registered_at).toLocaleDateString("es")} />
        </dl>
      </div>
    </div>
  );
}

export default NodeSummary;
