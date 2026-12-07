import styles from "./KpiMetric.module.css";

/**
 * Átomo de indicador numérico editorial (inspirado en estadisticas.png).
 * Reutilizable en la landing page y en el bloque de resumen del panel de administradores.
 */
function KpiMetric({ value, label, sublabel = null, tone = "default" }) {
  return (
    <div className={styles.kpi} data-tone={tone}>
      <strong className={styles.value}>{value}</strong>
      <span className={styles.label}>{label}</span>
      {sublabel && <span className={styles.sublabel}>{sublabel}</span>}
    </div>
  );
}

export default KpiMetric;
