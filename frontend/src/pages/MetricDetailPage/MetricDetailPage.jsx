import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { nodesService } from "../../shared/services/nodesService";
import { sensorTypesService } from "../../shared/services/readingsService";
import { alertsService } from "../../shared/services/alertsService";
import { ApiError } from "../../shared/services/httpClient";
import { groupReadings } from "../../features/sensors/sensorMetrics";
import LineChart from "../../shared/ui/molecules/charts/LineChart";
import styles from "./MetricDetailPage.module.css";

const DAY_MS = 24 * 60 * 60_000;
const formatDate = (ms) => new Date(ms).toLocaleString("es");

function toDatetimeLocal(ms) {
  const d = new Date(ms);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/**
 * Página expandida de una métrica (SCRUM-138 / SCRUM-139):
 * - Gráfica a pantalla completa con filtro rápido de 24h y rango de fechas personalizado.
 * - Validación de rango inválido (`start > end`): muestra error sin alterar los datos visibles.
 * - Historial de alertas específico de ese sensor y métrica.
 */
function MetricDetailPage() {
  const { nodeId, sensorId, metricId } = useParams();
  const parsedSensorId = Number(sensorId);
  const parsedMetricId = metricId === "none" ? null : Number(metricId);

  const [initialNow] = useState(() => Date.now());
  const [appliedRange, setAppliedRange] = useState(() => ({
    mode: "24h",
    fromMs: initialNow - DAY_MS,
    toMs: initialNow,
  }));
  const [startInput, setStartInput] = useState(() => toDatetimeLocal(initialNow - DAY_MS));
  const [endInput, setEndInput] = useState(() => toDatetimeLocal(initialNow));
  const [dateError, setDateError] = useState("");

  const [state, setState] = useState({ status: "loading" });

  useEffect(() => {
    let active = true;
    const sinceIso = new Date(appliedRange.fromMs).toISOString();
    const toIso = new Date(appliedRange.toMs).toISOString();

    Promise.all([
      nodesService.getById(nodeId),
      nodesService.listSensors(nodeId),
      sensorTypesService.list(),
      nodesService.listReceivedReadings(nodeId, {
        sensorIds: [parsedSensorId],
        since: sinceIso,
        limit: 500,
      }),
      alertsService.list({
        nodeId,
        from: sinceIso,
        to: toIso,
        limit: 200,
      }),
    ])
      .then(([node, sensors, sensorTypes, readings, alerts]) => {
        if (!active) return;
        const filteredReadings = (readings ?? []).filter((r) => {
          const ts = Date.parse(r.measured_at);
          if (Number.isNaN(ts)) return false;
          if (ts < appliedRange.fromMs || ts > appliedRange.toMs) return false;
          if (Number(r.sensor_id) !== parsedSensorId) return false;
          if (parsedMetricId != null && r.metric_id != null && Number(r.metric_id) !== parsedMetricId) {
            return false;
          }
          return true;
        });
        const filteredAlerts = (alerts ?? []).filter(
          (a) =>
            Number(a.sensor_id) === parsedSensorId &&
            (parsedMetricId == null || a.metric_id == null || Number(a.metric_id) === parsedMetricId),
        );
        setState({
          status: "ready",
          node,
          sensors: sensors ?? [],
          sensorTypes: sensorTypes ?? [],
          readings: filteredReadings,
          alerts: filteredAlerts,
        });
      })
      .catch((error) => {
        if (!active) return;
        const notFound = error instanceof ApiError && error.status === 404;
        setState({ status: notFound ? "notfound" : "error" });
      });

    return () => {
      active = false;
    };
  }, [nodeId, parsedSensorId, parsedMetricId, appliedRange]);

  const group = useMemo(() => {
    if (state.status !== "ready") return null;
    const groups = groupReadings(state.readings, state.sensors, state.sensorTypes);
    return (
      groups.find(
        (g) =>
          Number(g.sensorId) === parsedSensorId &&
          (parsedMetricId == null || g.metricId === parsedMetricId),
      ) ?? groups[0] ?? null
    );
  }, [state, parsedSensorId, parsedMetricId]);

  function handlePreset24h() {
    const now = Date.now();
    const fromMs = now - DAY_MS;
    setDateError("");
    setStartInput(toDatetimeLocal(fromMs));
    setEndInput(toDatetimeLocal(now));
    setAppliedRange({ mode: "24h", fromMs, toMs: now });
  }

  function handleApplyCustomRange(event) {
    event.preventDefault();
    const fromMs = Date.parse(startInput);
    const toMs = Date.parse(endInput);
    if (Number.isNaN(fromMs) || Number.isNaN(toMs)) {
      setDateError("Selecciona una fecha de inicio y una fecha final válidas.");
      return;
    }
    if (fromMs > toMs) {
      // SCRUM-139: muestra error de validación sin alterar los datos actuales.
      setDateError("La fecha inicial no puede ser mayor que la fecha final.");
      return;
    }
    setDateError("");
    setAppliedRange({ mode: "custom", fromMs, toMs });
  }

  if (state.status === "loading") return <p role="status">Cargando métrica…</p>;
  if (state.status === "notfound") {
    return (
      <p role="alert" className={styles.error}>
        No encontramos la métrica solicitada.
      </p>
    );
  }
  if (state.status === "error") {
    return (
      <p role="alert" className={styles.error}>
        No pudimos cargar la métrica. Intenta de nuevo.
      </p>
    );
  }

  const sensor = state.sensors.find((s) => Number(s.sensor_id) === parsedSensorId) ?? null;
  const type = sensor
    ? state.sensorTypes.find((t) => t.sensor_type_id === sensor.sensor_type_id) ?? null
    : null;
  const metric =
    group?.metric ??
    type?.metrics?.find((m) => m.metric_id === parsedMetricId) ??
    null;
  const unit = metric?.unit ?? type?.default_unit ?? "";
  const metricLabel =
    metric?.name || metric?.metric_code || (parsedMetricId != null ? `Métrica #${parsedMetricId}` : "Métrica");
  const title = `${metricLabel} · ${sensor?.code ?? `Sensor #${parsedSensorId}`}`;
  const band =
    metric && metric.normal_minimum != null && metric.normal_maximum != null
      ? { min: Number(metric.normal_minimum), max: Number(metric.normal_maximum) }
      : null;

  return (
    <div className={styles.page}>
      <Link to={`/panel/nodes/${nodeId}`} className={styles.back}>
        ← Volver al nodo {state.node?.code ?? `#${nodeId}`}
      </Link>

      <header className={styles.header}>
        <div>
          <h2 className={styles.title}>{title}</h2>
          <p className={styles.subtitle}>
            {state.node?.name ?? state.node?.code} · {type?.name ?? "Sensor"} · {state.readings.length} lecturas en el rango
          </p>
        </div>
        {group?.last && (
          <p className={styles.last}>
            {Number.isInteger(group.last.y) ? group.last.y : group.last.y.toFixed(2)} {unit}
            <span>último valor</span>
          </p>
        )}
      </header>

      <section className={styles.card} aria-label="Filtros de fecha">
        <form className={styles.filters} onSubmit={handleApplyCustomRange} noValidate>
          <button
            type="button"
            className={appliedRange.mode === "24h" ? styles.presetActive : styles.presetBtn}
            onClick={handlePreset24h}
          >
            Últimas 24 horas
          </button>

          <label className={styles.field}>
            <span>Desde</span>
            <input
              type="datetime-local"
              aria-label="Desde"
              value={startInput}
              onChange={(e) => setStartInput(e.target.value)}
            />
          </label>

          <label className={styles.field}>
            <span>Hasta</span>
            <input
              type="datetime-local"
              aria-label="Hasta"
              value={endInput}
              onChange={(e) => setEndInput(e.target.value)}
            />
          </label>

          <button type="submit" className={styles.applyBtn}>
            Aplicar rango
          </button>
        </form>

        {dateError && (
          <p role="alert" className={styles.error}>
            {dateError}
          </p>
        )}
      </section>

      <section className={styles.card} aria-labelledby="expanded-chart-title">
        <h3 id="expanded-chart-title" className={styles.sectionTitle}>
          Gráfica completa
        </h3>
        {group ? (
          <LineChart
            series={group.series}
            unit={unit}
            band={band}
            xRange={{ min: appliedRange.fromMs, max: appliedRange.toMs }}
            title={`Lecturas de ${title}`}
          />
        ) : (
          <p className={styles.empty}>No hay lecturas para esta métrica en el rango seleccionado.</p>
        )}
      </section>

      <section className={styles.card} aria-labelledby="metric-alerts-title">
        <h3 id="metric-alerts-title" className={styles.sectionTitle}>
          Historial de alertas de esta métrica
        </h3>
        {state.alerts.length === 0 ? (
          <p className={styles.empty}>Sin alertas registradas para esta métrica en el rango seleccionado.</p>
        ) : (
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Fecha</th>
                  <th>Código</th>
                  <th>Pico</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                {state.alerts.map((alert) => (
                  <tr key={alert.alert_id ?? `${alert.alert_code}-${alert.generated_at}`}>
                    <td>{formatDate(alert.started_at ?? alert.generated_at)}</td>
                    <td>{alert.alert_code}</td>
                    <td>{alert.peak_value != null ? `${alert.peak_value} ${unit}` : "—"}</td>
                    <td>{alert.ended_at ? "Cerrada" : alert.handled_by_user_id ? "Atendida" : "Activa"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

export default MetricDetailPage;
