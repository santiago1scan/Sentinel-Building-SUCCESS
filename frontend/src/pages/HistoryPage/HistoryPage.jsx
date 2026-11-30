import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { alertsService } from "../../shared/services/alertsService";
import { buildingsService } from "../../shared/services/buildingsService";
import { zonesService } from "../../shared/services/zonesService";
import SelectInput from "../../shared/ui/atoms/selects/SelectInput";
import styles from "./HistoryPage.module.css";

const PAGE_SIZE = 25;

const STATUS_OPTIONS = [
  { value: "", label: "Todos los estados" },
  { value: "open", label: "Abiertas" },
  { value: "closed", label: "Cerradas" },
  { value: "unhandled", label: "Sin atender" },
  { value: "handled", label: "Atendidas" },
];

const SEVERITY_OPTIONS = [
  { value: "", label: "Todas las severidades" },
  { value: "emergencia", label: "Emergencia" },
  { value: "leve", label: "Leve" },
];

function formatDate(iso) {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("es-CO", { dateStyle: "short", timeStyle: "medium" });
}

function toIsoOrUndefined(localValue) {
  if (!localValue) return undefined;
  const date = new Date(localValue);
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}

/**
 * Vista de historial de alertas (/historial).
 * Consulta GET /alerts en monolito-consulta con filtros de edificio, zona, rango de fechas,
 * estado, severidad y paginación.
 */
function HistoryPage() {
  const [buildings, setBuildings] = useState([]);
  const [zones, setZones] = useState([]);

  const [buildingId, setBuildingId] = useState("");
  const [zoneId, setZoneId] = useState("");
  const [status, setStatus] = useState("");
  const [severity, setSeverity] = useState("");
  const [fromLocal, setFromLocal] = useState("");
  const [toLocal, setToLocal] = useState("");

  const [applied, setApplied] = useState({
    buildingId: "",
    zoneId: "",
    status: "",
    severity: "",
    from: undefined,
    to: undefined,
  });
  const [offset, setOffset] = useState(0);

  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    buildingsService.list()
      .then((list) => {
        if (active) setBuildings(list ?? []);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    const req = buildingId ? zonesService.listByBuilding(buildingId) : zonesService.list();
    req
      .then((list) => {
        if (active) setZones(list ?? []);
      })
      .catch(() => {
        if (active) setZones([]);
      });
    return () => {
      active = false;
    };
  }, [buildingId]);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const list = await alertsService.list({
        limit: PAGE_SIZE,
        offset,
        buildingId: applied.buildingId || undefined,
        zoneId: applied.zoneId || undefined,
        status: applied.status || undefined,
        severity: applied.severity || undefined,
        from: applied.from,
        to: applied.to,
      });
      setAlerts(list ?? []);
    } catch (err) {
      setError(err?.message ?? "No pudimos cargar el historial de eventos.");
    } finally {
      setLoading(false);
    }
  }, [applied, offset]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  function handleApply(event) {
    event.preventDefault();
    const fromIso = toIsoOrUndefined(fromLocal);
    const toIso = toIsoOrUndefined(toLocal);
    if (fromIso && toIso && new Date(fromIso) > new Date(toIso)) {
      setError("La fecha inicial no puede ser posterior a la fecha final.");
      return;
    }
    setError("");
    setOffset(0);
    setApplied({
      buildingId,
      zoneId,
      status,
      severity,
      from: fromIso,
      to: toIso,
    });
  }

  function handleClear() {
    setBuildingId("");
    setZoneId("");
    setStatus("");
    setSeverity("");
    setFromLocal("");
    setToLocal("");
    setError("");
    setOffset(0);
    setApplied({
      buildingId: "",
      zoneId: "",
      status: "",
      severity: "",
      from: undefined,
      to: undefined,
    });
  }

  const buildingOptions = [
    { value: "", label: "Todos los edificios" },
    ...buildings.map((b) => ({ value: String(b.building_id), label: b.name })),
  ];
  const zoneOptions = [
    { value: "", label: "Todas las zonas" },
    ...zones.map((z) => ({ value: String(z.zone_id), label: z.name })),
  ];

  return (
    <div className={styles.page}>
      <form className={styles.filters} onSubmit={handleApply}>
        <SelectInput
          id="history-building"
          label="Edificio"
          value={buildingId}
          onChange={(value) => {
            setBuildingId(value);
            setZoneId("");
          }}
          options={buildingOptions}
        />
        <SelectInput
          id="history-zone"
          label="Zona"
          value={zoneId}
          onChange={setZoneId}
          options={zoneOptions}
        />
        <SelectInput
          id="history-status"
          label="Estado"
          value={status}
          onChange={setStatus}
          options={STATUS_OPTIONS}
        />
        <SelectInput
          id="history-severity"
          label="Severidad"
          value={severity}
          onChange={setSeverity}
          options={SEVERITY_OPTIONS}
        />
        <div className={styles.field}>
          <label htmlFor="history-from" className={styles.label}>
            Desde
          </label>
          <input
            id="history-from"
            type="datetime-local"
            className={styles.dateInput}
            value={fromLocal}
            onChange={(e) => setFromLocal(e.target.value)}
          />
        </div>
        <div className={styles.field}>
          <label htmlFor="history-to" className={styles.label}>
            Hasta
          </label>
          <input
            id="history-to"
            type="datetime-local"
            className={styles.dateInput}
            value={toLocal}
            onChange={(e) => setToLocal(e.target.value)}
          />
        </div>
        <div className={styles.filterActions}>
          <button type="submit" className={styles.applyBtn}>
            Filtrar
          </button>
          <button type="button" className={styles.clearBtn} onClick={handleClear}>
            Limpiar
          </button>
        </div>
      </form>

      {error && (
        <p role="alert" className={styles.error}>
          {error}
        </p>
      )}

      {loading ? (
        <p role="status">Cargando historial…</p>
      ) : alerts.length === 0 ? (
        <p className={styles.empty}>No existen eventos para los filtros seleccionados.</p>
      ) : (
        <>
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Inicio</th>
                  <th>Fin</th>
                  <th>Código</th>
                  <th>Severidad</th>
                  <th>Nodo</th>
                  <th>Pico</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                {alerts.map((alert) => {
                  const tone =
                    alert.severity === "emergencia"
                      ? "emergencia"
                      : alert.severity === "leve"
                        ? "leve"
                        : "neutral";
                  const sevLabel =
                    alert.severity === "emergencia"
                      ? "▲ Emergencia"
                      : alert.severity === "leve"
                        ? "● Leve"
                        : "◆ Técnico";
                  const isClosed = Boolean(alert.ended_at);
                  const isHandled = Boolean(alert.handled_by_user_id);

                  return (
                    <tr key={alert.alert_id}>
                      <td>{formatDate(alert.started_at)}</td>
                      <td>{formatDate(alert.ended_at)}</td>
                      <td>{alert.alert_code}</td>
                      <td>
                        <span className={styles.badge} data-tone={tone}>
                          {sevLabel}
                        </span>
                      </td>
                      <td>
                        {alert.node_id != null ? (
                          <Link to={`/panel/nodes/${alert.node_id}`} className={styles.nodeLink}>
                            Nodo #{alert.node_id}
                          </Link>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>{alert.peak_value ?? "—"}</td>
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

          <div className={styles.pagination}>
            <span>
              Mostrando {offset + 1}–{offset + alerts.length}
            </span>
            <div className={styles.filterActions}>
              <button
                type="button"
                className={styles.pageBtn}
                disabled={offset === 0}
                onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
              >
                Anterior
              </button>
              <button
                type="button"
                className={styles.pageBtn}
                disabled={alerts.length < PAGE_SIZE}
                onClick={() => setOffset((o) => o + PAGE_SIZE)}
              >
                Siguiente
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export default HistoryPage;
