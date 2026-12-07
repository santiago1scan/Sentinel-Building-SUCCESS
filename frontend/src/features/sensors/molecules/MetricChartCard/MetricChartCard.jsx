import { Link } from "react-router";
import LineChart from "../../../../shared/ui/molecules/charts/LineChart";
import styles from "./MetricChartCard.module.css";

/**
 * Tarjeta intuitiva de una métrica de un sensor: título, último valor y gráfica interactiva.
 * Hacer clic en cualquier parte de la gráfica abre la vista ampliada con filtros históricos.
 */
function MetricChartCard({ group, xRange = null, nodeId = null }) {
  const metric = group.metric ?? null;
  const unit = metric?.unit ?? group.type?.default_unit ?? "";
  const sensorName = group.sensor?.code ?? `Sensor #${group.sensorId}`;
  // Nombre legible de la variable; si el catálogo no la describe, su código y, en último caso, el número.
  const metricLabel = metric?.name || metric?.metric_code || (group.metricId != null ? `métrica #${group.metricId}` : null);
  const title = metricLabel ? `${metricLabel} · ${sensorName}` : sensorName;

  // El rango normal es de la métrica. Un tipo de sensor con una única métrica puede usar el rango del tipo.
  const range =
    metric && metric.normal_minimum != null && metric.normal_maximum != null
      ? metric
      : group.type && group.singleMetric
        ? group.type
        : null;
  const band =
    range && range.normal_minimum != null && range.normal_maximum != null
      ? { min: Number(range.normal_minimum), max: Number(range.normal_maximum) }
      : null;

  const rawSeries = group.series.find((s) => s.id === "raw");
  const incidentStart = group.alert?.startedAt ?? (rawSeries?.points?.[0]?.x ?? null);

  return (
    <article className={styles.card} data-alert={group.alert ? group.alert.tone : undefined}>
      <header className={styles.header}>
        <div>
          {group.alert && (
            <p className={styles.alertBadge}>
              <span aria-hidden="true">⚠</span> {group.alert.label}
            </p>
          )}
          <h3 className={styles.title}>{title}</h3>
          <p className={styles.subtitle}>
            {group.type?.name ?? "Tipo desconocido"} · {group.count} lecturas
          </p>
        </div>
        {group.last && (
          <p className={styles.last}>
            {Number.isInteger(group.last.y) ? group.last.y : group.last.y.toFixed(2)} {unit}
            <span>último valor</span>
          </p>
        )}
      </header>

      {nodeId != null ? (
        <Link
          to={`/panel/nodes/${nodeId}/metrics/${group.sensorId}/${group.metricId ?? "none"}`}
          aria-label={`Ampliar gráfica de ${title}`}
          style={{ display: "block", color: "inherit", textDecoration: "none", cursor: "pointer" }}
        >
          <LineChart
            series={group.series}
            unit={unit}
            band={band}
            xRange={xRange}
            incidentStart={incidentStart}
            title={`Lecturas de ${title}`}
          />
        </Link>
      ) : (
        <LineChart
          series={group.series}
          unit={unit}
          band={band}
          xRange={xRange}
          incidentStart={incidentStart}
          title={`Lecturas de ${title}`}
        />
      )}
    </article>
  );
}

export default MetricChartCard;
