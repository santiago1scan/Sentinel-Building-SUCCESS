import { useMemo } from "react";
import { Link, useParams } from "react-router";
import { MdArrowBack, MdHistory } from "react-icons/md";
import { useNodeDetail } from "../../features/nodes/hooks/useNodeDetail";
import { useNodeAlerts } from "../../features/nodes/hooks/useNodeAlerts";
import { buildCatalog, findActiveRelay, groupAlerts } from "../../features/nodes/alertGroups";
import EyebrowLabel from "../../shared/ui/atoms/badges/EyebrowLabel";
import NodeSummary from "../../features/nodes/organisms/NodeSummary/NodeSummary";
import ConnectivityHistory from "../../features/nodes/organisms/ConnectivityHistory/ConnectivityHistory";
import SensorMetrics from "../../features/sensors/organisms/SensorMetrics/SensorMetrics";
import SensorList from "../../features/sensors/organisms/SensorList/SensorList";
import NodeAlerts from "../../shared/ui/molecules/nodes/NodeAlerts";
import styles from "./NodeDetailPage.module.css";

/**
 * Detalle completo de un nodo. Prioriza las alertas activas en la parte superior,
 * seguido del resumen visual con plano, gráficas de métricas, sensores y conectividad.
 */
function NodeDetailPage() {
  const { nodeId } = useParams();
  const detail = useNodeDetail(nodeId, { includeReadings: false });
  const { alerts, streamDown, handling, actionError, handleGroup } = useNodeAlerts(nodeId);

  const ready = detail.status === "ready";
  const alertGroups = useMemo(
    () => groupAlerts(alerts, ready ? buildCatalog(detail.sensors, detail.sensorTypes) : buildCatalog()),
    [alerts, ready, detail.sensors, detail.sensorTypes],
  );

  // Solo lo pendiente pinta rojo: una alerta atendida sigue listada, pero neutra.
  const pending = useMemo(() => alerts.filter((alert) => !alert.handled_by_user_id), [alerts]);
  const activeRelay = useMemo(() => findActiveRelay(alerts), [alerts]);

  if (detail.status === "loading") return <p role="status">Cargando nodo…</p>;
  if (detail.status === "notfound") return <p role="alert" className={styles.error}>No encontramos este nodo.</p>;
  if (detail.status === "error") {
    return <p role="alert" className={styles.error}>No pudimos cargar el nodo. Intenta de nuevo.</p>;
  }

  const pendingGroups = alertGroups.filter((group) => !group.attended);
  const severity = pendingGroups.length === 0
    ? "attended"
    : pendingGroups.some((group) => group.severity === "alert") ? "alert" : "warning";

  return (
    <div className={styles.page}>
      <div className={styles.topBar}>
        <Link to={-1} className={styles.back}>
          <MdArrowBack aria-hidden="true" />
          Volver
        </Link>

        <Link to={`/panel/nodes/${nodeId}/alerts`} className={styles.historyButton}>
          <MdHistory aria-hidden="true" />
          Historial de alertas
        </Link>
      </div>

      {streamDown && (
        <p role="status" className={styles.notice}>
          Sin actualizaciones de alertas en vivo. Reintentando la conexión…
        </p>
      )}
      {actionError && (
        <p role="alert" className={styles.notice}>
          {actionError}
        </p>
      )}

      {alertGroups.length > 0 && (
        <section className={styles.alerts} data-status={severity} aria-labelledby="node-alerts-title">
          <div className={styles.alertsHead}>
            <div>
              <EyebrowLabel tone={severity === "attended" ? "cobalt" : "lime"}>
                {pendingGroups.length > 0 ? "Atención prioritaria" : "Seguimiento"}
              </EyebrowLabel>
              <h3 id="node-alerts-title" className={styles.alertsTitle}>
                Alertas del nodo
              </h3>
            </div>
            <span className={styles.alertsCount} data-status={severity}>
              {pendingGroups.length > 0
                ? `${pendingGroups.length} pendiente(s)`
                : "Todas atendidas"}
            </span>
          </div>
          <NodeAlerts groups={alertGroups} handling={handling} onHandle={handleGroup} />
        </section>
      )}

      <NodeSummary
        node={detail.node}
        sensorCount={detail.sensors.length}
        readingCount={detail.readings.length}
        connectivity={detail.connectivity}
        relay={activeRelay}
        alertStatus={pendingGroups.length > 0 ? severity : null}
      />

      <SensorMetrics
        nodeId={nodeId}
        readings={detail.readings}
        sensors={detail.sensors}
        sensorTypes={detail.sensorTypes}
        alerts={pending}
        now={detail.now}
      />

      <div className={styles.secondaryGrid}>
        <SensorList sensors={detail.sensors} sensorTypes={detail.sensorTypes} />
        <ConnectivityHistory logs={detail.logs} now={detail.now} />
      </div>
    </div>
  );
}

export default NodeDetailPage;
