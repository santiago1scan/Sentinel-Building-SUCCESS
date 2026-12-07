import { Link } from "react-router";
import { MdApartment, MdArrowForward, MdHistory, MdSensors, MdWarningAmber } from "react-icons/md";
import EyebrowLabel from "../../../../shared/ui/atoms/badges/EyebrowLabel";
import KpiMetric from "../../../../shared/ui/atoms/metrics/KpiMetric";
import PillLink from "../../../../shared/ui/atoms/navigation/PillLink";
import { useAdminOverview } from "../../hooks/useAdminOverview";
import styles from "./AdminStatsOverview.module.css";

/**
 * Organismo de resumen estadístico para administradores (/panel),
 * basado en la distribución editorial de estadisticas.png con paleta Midnight / Cobalto / Acid Lime.
 */
function AdminStatsOverview() {
  const {
    loading,
    buildingsCount,
    nodesCount,
    unhandledAlertsCount,
    affectedNodesCount,
    streamOnline,
    streamDown,
  } = useAdminOverview();

  const healthyNodes = Math.max(0, nodesCount - affectedNodesCount);

  return (
    <section className={styles.wrapper} aria-labelledby="admin-overview-title">
      <div className={styles.heroBanner}>
        <div className={styles.heroLeft}>
          <EyebrowLabel>Centro de monitoreo</EyebrowLabel>
          <h2 id="admin-overview-title" className={styles.title}>
            Estado operativo de la red{" "}
            <span className={styles.highlight}>bajo monitoreo.</span>
          </h2>
          <p className={styles.lead}>
            Supervisa edificios, planos por piso, nodos sensores y eventos críticos desde una sola vista.
          </p>
        </div>

        <div className={styles.heroActions}>
          <span
            className={styles.streamBadge}
            data-online={streamOnline ? "true" : "false"}
            role="status"
          >
            <span className={styles.streamDot} aria-hidden="true" />
            {streamDown ? "Reconectando monitoreo…" : streamOnline ? "Monitoreo SSE activo" : "Conectando monitoreo…"}
          </span>
          <PillLink to="/panel/builders/create" variant="lime">
            + Agregar edificio
          </PillLink>
        </div>
      </div>

      <div className={styles.kpiStrip}>
        <Link to="/edificios" className={styles.kpiCell}>
          <KpiMetric
            value={loading ? "—" : String(buildingsCount)}
            label="Edificios monitoreados"
            sublabel="Planos HD y zonas"
            tone="cobalt"
          />
        </Link>
        <Link to="/nodos" className={styles.kpiCell}>
          <KpiMetric
            value={loading ? "—" : String(nodesCount)}
            label="Nodos registrados"
            sublabel={`${healthyNodes} operando normal`}
            tone="lime"
          />
        </Link>
        <Link to="/eventos" className={styles.kpiCell}>
          <KpiMetric
            value={String(unhandledAlertsCount)}
            label="Alertas sin atender"
            sublabel={affectedNodesCount > 0 ? `${affectedNodesCount} nodo(s) afectados` : "Sin emergencias activas"}
            tone={unhandledAlertsCount > 0 ? "alert" : "default"}
          />
        </Link>
        <Link to="/historial" className={styles.kpiCell}>
          <KpiMetric
            value={streamOnline ? "ACTIVO" : "OFF"}
            label="Canal de monitoreo"
            sublabel="REST · MQTT TLS · LoRa"
            tone={streamOnline ? "lime" : "alert"}
          />
        </Link>
      </div>

      <div className={styles.cardsGrid}>
        <Link to="/eventos" className={styles.navCard} data-accent={unhandledAlertsCount > 0 ? "alert" : "cobalt"}>
          <div className={styles.cardHead}>
            <span className={styles.cardIcon} aria-hidden="true">
              <MdWarningAmber />
            </span>
            <MdArrowForward className={styles.cardArrow} aria-hidden="true" />
          </div>
          <h3>Alertas y eventos</h3>
          <p>
            {unhandledAlertsCount > 0
              ? `${unhandledAlertsCount} alerta(s) requieren atención inmediata.`
              : "Todos los eventos actuales están atendidos."}
          </p>
        </Link>

        <Link to="/edificios" className={styles.navCard} data-accent="lime">
          <div className={styles.cardHead}>
            <span className={styles.cardIcon} aria-hidden="true">
              <MdApartment />
            </span>
            <MdArrowForward className={styles.cardArrow} aria-hidden="true" />
          </div>
          <h3>Edificios y planos</h3>
          <p>Administra {buildingsCount} edificio(s), pisos, fotos y marcación de zonas en grilla.</p>
        </Link>

        <Link to="/nodos" className={styles.navCard} data-accent="cobalt">
          <div className={styles.cardHead}>
            <span className={styles.cardIcon} aria-hidden="true">
              <MdSensors />
            </span>
            <MdArrowForward className={styles.cardArrow} aria-hidden="true" />
          </div>
          <h3>Directorio de nodos</h3>
          <p>Inspecciona {nodesCount} nodo(s), sus planos con zona y gráficas crudas por sensor.</p>
        </Link>

        <Link to="/historial" className={styles.navCard} data-accent="cobalt">
          <div className={styles.cardHead}>
            <span className={styles.cardIcon} aria-hidden="true">
              <MdHistory />
            </span>
            <MdArrowForward className={styles.cardArrow} aria-hidden="true" />
          </div>
          <h3>Historial consolidado</h3>
          <p>Consulta la línea de tiempo completa de alertas cerradas y eventos pasados.</p>
        </Link>
      </div>
    </section>
  );
}

export default AdminStatsOverview;
