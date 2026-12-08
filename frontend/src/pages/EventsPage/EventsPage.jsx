import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { alertsService } from "../../shared/services/alertsService";
import { buildingsService } from "../../shared/services/buildingsService";
import { zonesService } from "../../shared/services/zonesService";
import { useAlertStream } from "../../features/nodes/hooks/useAlertStream";
import { formatTechnicalAlert } from "../../features/nodes/alertGroups";
import SelectInput from "../../shared/ui/atoms/selects/SelectInput";
import styles from "./EventsPage.module.css";

const SEVERITY_OPTIONS = [
  { value: "", label: "Todas las severidades" },
  { value: "emergencia", label: "Emergencia" },
  { value: "leve", label: "Leve" },
];

function severityMeta(alert) {
  if (alert.severity === "emergencia") {
    return { key: "emergencia", icon: "▲", label: "Emergencia" };
  }
  if (alert.severity === "leve") {
    return { key: "leve", icon: "●", label: "Leve" };
  }
  if (alert.alert_type === "technical") {
    return { key: "technical", icon: "◆", label: "Aviso técnico" };
  }
  return { key: "leve", icon: "●", label: "Fuera de rango" };
}

function formatDate(iso) {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("es-CO", { dateStyle: "short", timeStyle: "medium" });
}

function formatRange(alert) {
  if (alert.normal_minimum == null && alert.normal_maximum == null) return null;
  const unit = alert.unit ? ` ${alert.unit}` : "";
  return `${alert.normal_minimum ?? "—"} – ${alert.normal_maximum ?? "—"}${unit}`;
}

/**
 * Vista de eventos activos (/eventos).
 * Carga alertas abiertas enriquecidas desde GET /alerts/open (piso, zona, sensor y rango normal)
 * filtrables por edificio, zona y severidad, y se actualiza automáticamente con el stream SSE.
 */
function EventsPage() {
  const { streamDown, version, applyUpdate } = useAlertStream();
  const [buildings, setBuildings] = useState([]);
  const [zones, setZones] = useState([]);
  const [buildingId, setBuildingId] = useState("");
  const [zoneId, setZoneId] = useState("");
  const [severity, setSeverity] = useState("");

  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [handling, setHandling] = useState({});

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

  const loadOpenAlerts = useCallback(async () => {
    setError("");
    try {
      const list = await alertsService.listOpen({
        buildingId: buildingId || undefined,
        zoneId: zoneId || undefined,
        severity: severity || undefined,
      });
      setAlerts(list ?? []);
    } catch {
      setError("No pudimos cargar los eventos activos.");
    } finally {
      setLoading(false);
    }
  }, [buildingId, zoneId, severity]);

  useEffect(() => {
    loadOpenAlerts();
  }, [loadOpenAlerts, version]);

  async function handleAlert(alertId) {
    setActionError("");
    setHandling((prev) => ({ ...prev, [alertId]: true }));
    try {
      const updated = await alertsService.handle(alertId);
      applyUpdate(updated);
      await loadOpenAlerts();
    } catch {
      setActionError("No pudimos marcar la alerta como atendida. Intenta de nuevo.");
    } finally {
      setHandling((prev) => {
        const next = { ...prev };
        delete next[alertId];
        return next;
      });
    }
  }

  function onBuildingChange(value) {
    setBuildingId(value);
    setZoneId("");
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
      {streamDown && (
        <p role="status" className={styles.notice}>
          Sin actualizaciones en vivo. Reintentando la conexión…
        </p>
      )}

      <div className={styles.toolbar}>
        <SelectInput
          id="events-building"
          label="Edificio"
          value={buildingId}
          onChange={onBuildingChange}
          options={buildingOptions}
        />
        <SelectInput
          id="events-zone"
          label="Zona"
          value={zoneId}
          onChange={setZoneId}
          options={zoneOptions}
        />
        <SelectInput
          id="events-severity"
          label="Severidad"
          value={severity}
          onChange={setSeverity}
          options={SEVERITY_OPTIONS}
        />
      </div>

      {actionError && (
        <p role="alert" className={styles.notice}>
          {actionError}
        </p>
      )}

      {error && (
        <section className={styles.error} role="alert">
          <p>{error}</p>
          <button type="button" className={styles.retry} onClick={loadOpenAlerts}>
            Reintentar
          </button>
        </section>
      )}

      {loading ? (
        <p role="status">Cargando eventos activos…</p>
      ) : alerts.length === 0 ? (
        <p className={styles.empty}>No hay eventos activos para los filtros seleccionados.</p>
      ) : (
        <ul className={styles.list}>
          {alerts.map((alert) => {
            const sev = severityMeta(alert);
            const range = formatRange(alert);
            const location = [
              alert.floor_name ?? (alert.floor != null ? `Piso ${alert.floor}` : null),
              alert.zone_name,
            ]
              .filter(Boolean)
              .join(" · ");

            return (
              <li key={alert.alert_id} className={styles.card} data-severity={sev.key}>
                <div className={styles.main}>
                  <div className={styles.header}>
                    <span className={styles.badge} data-severity={sev.key}>
                      <span aria-hidden="true">{sev.icon}</span>
                      {sev.label}
                    </span>
                    {alert.handled_by_user_id && (
                      <span className={styles.attended}>
                        <span aria-hidden="true">✓</span> Atendida
                        {` · Usuario #${alert.handled_by_user_id}`}
                        {alert.handled_at ? ` (${formatDate(alert.handled_at)})` : ""}
                      </span>
                    )}
                    <h3 className={styles.title}>
                      {alert.metric_code ?? formatTechnicalAlert(alert.alert_code)?.label ?? alert.alert_code}
                      {alert.peak_value != null &&
                        ` (${alert.peak_value}${alert.unit ? ` ${alert.unit}` : ""})`}
                    </h3>
                  </div>

                  <p className={styles.meta}>
                    <span>Nodo: {alert.node_code ?? `#${alert.node_id ?? "—"}`}</span>
                    {location && <span>Ubicación: {location}</span>}
                    {alert.sensor_code && <span>Sensor: {alert.sensor_code}</span>}
                    {range && <span>Rango normal: {range}</span>}
                    {alert.deviation != null && (
                      <span>
                        Desviación: {Number(alert.deviation).toFixed(2)}
                        {alert.unit ? ` ${alert.unit}` : ""}
                      </span>
                    )}
                    <span>Inicio: {formatDate(alert.started_at)}</span>
                  </p>
                </div>

                <div className={styles.actions}>
                  {alert.node_id != null && (
                    <Link to={`/panel/nodes/${alert.node_id}`} className={styles.linkBtn}>
                      Ver nodo
                    </Link>
                  )}
                  {!alert.handled_by_user_id && (
                    <button
                      type="button"
                      className={styles.handleBtn}
                      disabled={Boolean(handling[alert.alert_id])}
                      onClick={() => handleAlert(alert.alert_id)}
                    >
                      {handling[alert.alert_id] ? "Guardando…" : "Marcar atendida"}
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

export default EventsPage;
