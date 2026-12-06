import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { alertsService } from "../../shared/services/alertsService";
import { nodesService } from "../../shared/services/nodesService";
import { sensorTypesService } from "../../shared/services/readingsService";
import { buildCatalog, formatTechnicalAlert } from "../../features/nodes/alertGroups";
import TextInput from "../../shared/ui/atoms/inputs/TextInput";
import SelectInput from "../../shared/ui/atoms/selects/SelectInput";
import styles from "./NodeAlertsHistoryPage.module.css";

const STATUS_OPTIONS = [
  { value: "all", label: "Todos los estados" },
  { value: "open", label: "Activas" },
  { value: "closed", label: "Cerradas" },
  { value: "unhandled", label: "Sin atender" },
  { value: "handled", label: "Atendidas" },
];

const SEVERITY_OPTIONS = [
  { value: "all", label: "Todas las severidades" },
  { value: "emergencia", label: "Emergencia" },
  { value: "leve", label: "Leve" },
  { value: "technical", label: "Aviso técnico" },
];

function formatDate(iso) {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("es-CO", { dateStyle: "short", timeStyle: "medium" });
}

/**
 * Historial de alertas de un nodo específico (/panel/nodes/:nodeId/alerts).
 * Trae las alertas del nodo una sola vez y aplica todos los filtros de búsqueda de forma local.
 */
function NodeAlertsHistoryPage() {
  const { nodeId } = useParams();
  const [node, setNode] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [catalog, setCatalog] = useState(() => buildCatalog());
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  // Filtros locales (no disparan peticiones al backend)
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [severityFilter, setSeverityFilter] = useState("all");
  const [fromLocal, setFromLocal] = useState("");
  const [toLocal, setToLocal] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([
      alertsService.list({ nodeId, limit: 1000, offset: 0 }),
      nodesService.getById(nodeId).catch(() => null),
      nodesService.listSensors(nodeId).catch(() => []),
      sensorTypesService.list().catch(() => []),
    ])
      .then(([alertList, nodeInfo, sensorList, typeList]) => {
        if (!active) return;
        setAlerts(alertList ?? []);
        setNode(nodeInfo);
        setCatalog(buildCatalog(sensorList, typeList));
        setLoadError("");
      })
      .catch(() => {
        if (!active) return;
        setLoadError("No pudimos cargar el historial de alertas de este nodo.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [nodeId]);

  const enriched = useMemo(
    () =>
      alerts.map((alert) => {
        const sensor = catalog.sensorById.get(alert.sensor_id);
        const metric = catalog.metricById.get(alert.metric_id);
        const sensorLabel = sensor?.code ?? (alert.sensor_id != null ? `Sensor #${alert.sensor_id}` : "Nodo completo");
        const metricLabel =
          metric?.name ?? metric?.metric_code ?? formatTechnicalAlert(alert.alert_code)?.label ?? alert.alert_code;
        const unit = metric?.unit ?? "";
        const sevKey =
          alert.severity === "emergencia"
            ? "emergencia"
            : alert.severity === "leve"
              ? "leve"
              : alert.alert_type === "technical"
                ? "technical"
                : "leve";
        return { ...alert, sensorLabel, metricLabel, unit, sevKey };
      }),
    [alerts, catalog],
  );

  const rangeError = useMemo(() => {
    if (!fromLocal || !toLocal) return "";
    const fromMs = Date.parse(fromLocal);
    const toMs = Date.parse(toLocal);
    if (Number.isFinite(fromMs) && Number.isFinite(toMs) && fromMs > toMs) {
      return "La fecha inicial no puede ser posterior a la fecha final.";
    }
    return "";
  }, [fromLocal, toLocal]);

  const filtered = useMemo(() => {
    if (rangeError) return enriched;
    const term = query.trim().toLowerCase();
    const fromMs = fromLocal ? Date.parse(fromLocal) : null;
    const toMs = toLocal ? Date.parse(toLocal) : null;

    return enriched.filter((item) => {
      if (statusFilter === "open" && item.ended_at != null) return false;
      if (statusFilter === "closed" && item.ended_at == null) return false;
      if (statusFilter === "handled" && item.handled_by_user_id == null) return false;
      if (statusFilter === "unhandled" && item.handled_by_user_id != null) return false;

      if (severityFilter !== "all" && item.sevKey !== severityFilter) return false;

      const startedMs = Date.parse(item.started_at);
      if (fromMs != null && Number.isFinite(fromMs) && startedMs < fromMs) return false;
      if (toMs != null && Number.isFinite(toMs) && startedMs > toMs) return false;

      if (term) {
        const haystack = [
          item.alert_code,
          item.sensorLabel,
          item.metricLabel,
          item.severity ?? "",
          item.alert_type,
        ]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(term)) return false;
      }

      return true;
    });
  }, [enriched, query, statusFilter, severityFilter, fromLocal, toLocal, rangeError]);

  function clearFilters() {
    setQuery("");
    setStatusFilter("all");
    setSeverityFilter("all");
    setFromLocal("");
    setToLocal("");
  }

  return (
    <div className={styles.page}>
      <div className={styles.topBar}>
        <Link to={`/panel/nodes/${nodeId}`} className={styles.back}>
          ← Volver a {node?.name ?? node?.code ?? `Nodo #${nodeId}`}
        </Link>
        {!loading && !loadError && (
          <p className={styles.count}>
            Mostrando {filtered.length} de {alerts.length} alertas
          </p>
        )}
      </div>

      <div className={styles.filters}>
        <TextInput
          id="node-alerts-search"
          label="Buscar"
          type="search"
          value={query}
          onChange={setQuery}
          placeholder="Sensor, métrica o código…"
        />
        <SelectInput
          id="node-alerts-status"
          label="Estado"
          value={statusFilter}
          onChange={setStatusFilter}
          options={STATUS_OPTIONS}
        />
        <SelectInput
          id="node-alerts-severity"
          label="Severidad"
          value={severityFilter}
          onChange={setSeverityFilter}
          options={SEVERITY_OPTIONS}
        />
        <div className={styles.field}>
          <label htmlFor="node-alerts-from" className={styles.label}>
            Desde
          </label>
          <input
            id="node-alerts-from"
            type="datetime-local"
            className={styles.dateInput}
            value={fromLocal}
            onChange={(e) => setFromLocal(e.target.value)}
          />
        </div>
        <div className={styles.field}>
          <label htmlFor="node-alerts-to" className={styles.label}>
            Hasta
          </label>
          <input
            id="node-alerts-to"
            type="datetime-local"
            className={styles.dateInput}
            value={toLocal}
            onChange={(e) => setToLocal(e.target.value)}
          />
        </div>
        <button type="button" className={styles.clearBtn} onClick={clearFilters}>
          Limpiar filtros
        </button>
      </div>

      {(loadError || rangeError) && (
        <p role="alert" className={styles.error}>
          {loadError || rangeError}
        </p>
      )}

      {loading ? (
        <p role="status">Cargando historial de alertas…</p>
      ) : filtered.length === 0 ? (
        <p className={styles.empty}>
          {alerts.length === 0
            ? "Este nodo no tiene alertas registradas."
            : "Ninguna alerta coincide con los filtros."}
        </p>
      ) : (
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Inicio</th>
                <th>Fin</th>
                <th>Sensor</th>
                <th>Variable / Código</th>
                <th>Severidad</th>
                <th>Pico</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((item) => {
                const tone =
                  item.sevKey === "emergencia"
                    ? "emergencia"
                    : item.sevKey === "leve"
                      ? "leve"
                      : "neutral";
                const sevLabel =
                  item.sevKey === "emergencia"
                    ? "▲ Emergencia"
                    : item.sevKey === "leve"
                      ? "● Leve"
                      : "◆ Técnico";
                const isClosed = Boolean(item.ended_at);
                const isHandled = Boolean(item.handled_by_user_id);

                return (
                  <tr key={item.alert_id}>
                    <td>{formatDate(item.started_at)}</td>
                    <td>{formatDate(item.ended_at)}</td>
                    <td>{item.sensorLabel}</td>
                    <td>{item.metricLabel}</td>
                    <td>
                      <span className={styles.badge} data-tone={tone}>
                        {sevLabel}
                      </span>
                    </td>
                    <td>
                      {item.peak_value != null
                        ? `${item.peak_value}${item.unit ? ` ${item.unit}` : ""}`
                        : "—"}
                    </td>
                    <td>
                      <span
                        className={styles.badge}
                        data-tone={isClosed && isHandled ? "ok" : "leve"}
                      >
                        {isClosed ? "Cerrada" : "Activa"} · {isHandled ? "Atendida" : "Pendiente"}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default NodeAlertsHistoryPage;
