import { useCallback, useEffect, useMemo, useState } from "react";
import {
  MdAir,
  MdBolt,
  MdExpandMore,
  MdLocalFireDepartment,
  MdSensors,
  MdVibration,
} from "react-icons/md";
import { nodesService } from "../../../../shared/services/nodesService";
import { ESCUCHA_URL, subscribeToStream } from "../../../../shared/services/eventStream";
import MetricChartCard from "../../molecules/MetricChartCard/MetricChartCard";
import { groupReadings, markAffected } from "../../sensorMetrics";
import styles from "./SensorMetrics.module.css";

const RANGES = [
  { key: "15m", label: "Últimos 15 min", ms: 15 * 60_000 },
  { key: "1h", label: "Última hora", ms: 60 * 60_000 },
  { key: "24h", label: "Últimas 24 horas", ms: 24 * 60 * 60_000 },
];

const SENSOR_GROUPS = [
  { key: "temperature", title: "Sensores de fuego y temperatura", Icon: MdLocalFireDepartment },
  { key: "air", title: "Sensores de aire", Icon: MdAir },
  { key: "motion", title: "Sensores de movimiento", Icon: MdVibration },
  { key: "energy", title: "Sensores de energía", Icon: MdBolt },
  { key: "other", title: "Otros sensores", Icon: MdSensors },
];

const MODEL_GROUP = {
  AMG8833: "temperature",
  BME688: "air",
  ADXL355: "motion",
  INA219: "energy",
};

const METRIC_GROUP = {
  maximum_c: "temperature",
  average_c: "temperature",
  hot_pixels: "temperature",
  temperature_c: "temperature",
  humidity_percent: "air",
  pressure_hpa: "air",
  iaq_index: "air",
  tvoc_ppb: "air",
  x_g: "motion",
  y_g: "motion",
  z_g: "motion",
  rms_g: "motion",
  frequency_hz: "motion",
  bus_voltage_v: "energy",
  current_ma: "energy",
  power_mw: "energy",
  power_source: "energy",
  battery_low: "energy",
};

const MAX_LIVE_READINGS = 600;

function readingKey(reading) {
  if (reading.reading_id != null) return `id:${reading.reading_id}`;
  return `${reading.sensor_id}:${reading.metric_id ?? "none"}:${reading.aggregation ?? "raw"}:${reading.measured_at}`;
}

function mergeReadings(baseList, liveList) {
  if (!liveList || liveList.length === 0) return baseList;
  const seen = new Set(baseList.map(readingKey));
  const merged = [...baseList];
  for (const r of liveList) {
    const key = readingKey(r);
    if (!seen.has(key)) {
      seen.add(key);
      merged.push(r);
    }
  }
  return merged;
}

function sensorGroupKey(sensor, typeById) {
  const type = typeById.get(sensor.sensor_type_id);
  if (type?.name && MODEL_GROUP[type.name]) return MODEL_GROUP[type.name];
  const firstCode = type?.metrics?.[0]?.metric_code;
  if (firstCode && METRIC_GROUP[firstCode]) return METRIC_GROUP[firstCode];
  return "other";
}

/**
 * Sección "Métricas":
 * - Si recibe `readings` precargadas (p. ej. en tests), las muestra filtradas por rango.
 * - En modo bajo demanda (`nodeId` sin `readings` precargadas):
 *   1. Al inicio solo solicita y grafica las métricas de los sensores con alertas activas.
 *   2. Agrupa los demás sensores en desplegables por categoría (fuego/temperatura, aire,
 *      movimiento, energía) y solicita sus lecturas únicamente cuando el usuario los despliega.
 */
function SensorMetrics({ nodeId, readings = [], sensors = [], sensorTypes = [], alerts = [], now }) {
  const [rangeKey, setRangeKey] = useState("1h");
  const range = RANGES.find((r) => r.key === rangeKey) ?? RANGES[1];

  const [fallbackNow] = useState(() => Date.now());
  const [liveReadings, setLiveReadings] = useState([]);
  const [latestLiveMs, setLatestLiveMs] = useState(0);

  const refNow = Math.max(now ?? fallbackNow, latestLiveMs);
  const xRange = useMemo(
    () => ({ min: refNow - range.ms, max: refNow }),
    [refNow, range.ms],
  );
  // sinceIso usa la hora inicial para no re-disparar consultas REST en cada punto SSE en vivo.
  const initialNow = now ?? fallbackNow;
  const sinceIso = useMemo(() => new Date(initialNow - range.ms).toISOString(), [initialNow, range.ms]);

  const lazyMode = Boolean(nodeId) && readings.length === 0 && sensors.length > 0;

  const alertSensorIds = useMemo(() => {
    const ids = new Set();
    for (const alert of alerts) {
      if (alert.sensor_id != null) ids.add(alert.sensor_id);
    }
    return [...ids].sort((a, b) => a - b);
  }, [alerts]);
  const alertSensorKey = alertSensorIds.join(",");

  const [alertReadings, setAlertReadings] = useState([]);
  const [alertLoading, setAlertLoading] = useState(false);

  // Estado por desplegable: { [groupKey]: { open, loading, loadedRange, readings, error } }
  const [groupState, setGroupState] = useState({});

  // Carga automática únicamente de los sensores con alertas
  useEffect(() => {
    if (!lazyMode || alertSensorIds.length === 0) return undefined;
    let active = true;
    const req = nodesService.listReceivedReadings(nodeId, {
      sensorIds: alertSensorIds,
      since: sinceIso,
      limit: 1200,
    });
    Promise.resolve()
      .then(() => {
        if (active) setAlertLoading(true);
        return req;
      })
      .then((list) => {
        if (active) setAlertReadings(list ?? []);
      })
      .catch(() => {
        if (active) setAlertReadings([]);
      })
      .finally(() => {
        if (active) setAlertLoading(false);
      });
    return () => {
      active = false;
    };
  }, [lazyMode, nodeId, alertSensorKey, sinceIso, alertSensorIds]);

  // Stream SSE en vivo mientras haya alertas activas en este nodo (mantiene la fecha/hora exacta).
  useEffect(() => {
    if (!lazyMode || !nodeId || alertSensorIds.length === 0) return undefined;
    const unsubscribe = subscribeToStream(`/telemetry/node/${nodeId}/stream`, {
      baseUrl: ESCUCHA_URL,
      onEvent(eventName, data) {
        if (eventName !== "reading" || !data) return;
        const ts = Date.parse(data.measured_at ?? "");
        if (Number.isFinite(ts)) {
          setLatestLiveMs((prev) => (ts > prev ? ts : prev));
        }
        setLiveReadings((prev) => {
          const key = readingKey(data);
          if (prev.some((item) => readingKey(item) === key)) return prev;
          const next = [...prev, data];
          return next.length > MAX_LIVE_READINGS ? next.slice(next.length - MAX_LIVE_READINGS) : next;
        });
      },
    });
    return () => {
      unsubscribe();
    };
  }, [lazyMode, nodeId, alertSensorKey, alertSensorIds.length]);

  // Agrupación de sensores por categoría para los desplegables
  const categorizedGroups = useMemo(() => {
    const typeById = new Map(sensorTypes.map((t) => [t.sensor_type_id, t]));
    const byGroup = new Map();
    for (const sensor of sensors) {
      const key = sensorGroupKey(sensor, typeById);
      const list = byGroup.get(key) ?? [];
      list.push(sensor);
      byGroup.set(key, list);
    }
    return SENSOR_GROUPS.filter((g) => byGroup.has(g.key)).map((g) => ({
      ...g,
      sensors: byGroup.get(g.key),
      sensorIds: byGroup.get(g.key).map((s) => s.sensor_id),
    }));
  }, [sensors, sensorTypes]);

  const fetchGroup = useCallback(
    (groupKey, sensorIds, targetRangeKey, targetSinceIso) => {
      if (!nodeId || sensorIds.length === 0) return;
      setGroupState((prev) => ({
        ...prev,
        [groupKey]: { ...(prev[groupKey] ?? {}), open: true, loading: true, error: "" },
      }));
      nodesService
        .listReceivedReadings(nodeId, {
          sensorIds,
          since: targetSinceIso,
          limit: 1200,
        })
        .then((list) => {
          setGroupState((prev) => ({
            ...prev,
            [groupKey]: {
              ...(prev[groupKey] ?? {}),
              open: true,
              loading: false,
              loadedRange: targetRangeKey,
              readings: list ?? [],
              error: "",
            },
          }));
        })
        .catch(() => {
          setGroupState((prev) => ({
            ...prev,
            [groupKey]: {
              ...(prev[groupKey] ?? {}),
              open: true,
              loading: false,
              error: "No pudimos cargar las lecturas de este grupo.",
            },
          }));
        });
    },
    [nodeId],
  );

  function handleRangeChange(nextKey) {
    setRangeKey(nextKey);
    const nextRange = RANGES.find((r) => r.key === nextKey) ?? RANGES[1];
    const nextSince = new Date(refNow - nextRange.ms).toISOString();
    // Refresca únicamente los desplegables que ya están abiertos
    for (const group of categorizedGroups) {
      if (groupState[group.key]?.open) {
        fetchGroup(group.key, group.sensorIds, nextKey, nextSince);
      }
    }
  }

  function handleToggle(group, isOpen) {
    setGroupState((prev) => ({
      ...prev,
      [group.key]: { ...(prev[group.key] ?? {}), open: isOpen },
    }));
    const current = groupState[group.key];
    if (isOpen && current?.loadedRange !== rangeKey && !current?.loading) {
      fetchGroup(group.key, group.sensorIds, rangeKey, sinceIso);
    }
  }

  // Modo precargado (tests unitarios o cuando el padre entrega readings)
  const preloadedGroups = useMemo(() => {
    if (lazyMode) return [];
    const cutoff = xRange.min;
    const filtered = (readings ?? []).filter((r) => {
      const ts = Date.parse(r.measured_at ?? r.received_at ?? "");
      return Number.isFinite(ts) && ts >= cutoff;
    });
    return markAffected(groupReadings(filtered, sensors, sensorTypes), alerts);
  }, [lazyMode, readings, xRange.min, sensors, sensorTypes, alerts]);

  // Gráficas de alertas en modo perezoso (solo métricas realmente afectadas por alerta)
  const alertedCharts = useMemo(() => {
    if (!lazyMode || alertSensorIds.length === 0) return [];
    const alertSensorSet = new Set(alertSensorIds);
    const liveForAlert = liveReadings.filter((r) => alertSensorSet.has(r.sensor_id));
    const combined = mergeReadings(alertReadings, liveForAlert);
    const filtered = combined.filter((r) => {
      const ts = Date.parse(r.measured_at ?? r.received_at ?? "");
      return Number.isFinite(ts) && ts >= xRange.min;
    });
    return markAffected(groupReadings(filtered, sensors, sensorTypes), alerts).filter((g) => g.alert);
  }, [lazyMode, alertSensorIds, alertReadings, liveReadings, xRange.min, sensors, sensorTypes, alerts]);

  return (
    <section className={styles.section} aria-labelledby="metrics-title">
      <div className={styles.header}>
        <h3 id="metrics-title" className={styles.title}>
          Métricas
        </h3>
        <div className={styles.rangeGroup} role="group" aria-label="Rango de tiempo">
          {RANGES.map((opt) => (
            <button
              key={opt.key}
              type="button"
              className={styles.rangeBtn}
              aria-pressed={rangeKey === opt.key}
              onClick={() => handleRangeChange(opt.key)}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {!lazyMode ? (
        preloadedGroups.length === 0 ? (
          <p className={styles.empty}>
            {readings?.length > 0
              ? `No hay lecturas en ${range.label.toLowerCase()}.`
              : "Este nodo aún no ha recibido lecturas."}
          </p>
        ) : (
          <div className={styles.grid}>
            {preloadedGroups.map((group) => (
              <MetricChartCard key={group.key} group={group} nodeId={nodeId} />
            ))}
          </div>
        )
      ) : (
        <>
          {alertSensorIds.length > 0 && (
            <div>
              <p className={styles.subtitle}>Métricas con alerta</p>
              {alertLoading && alertedCharts.length === 0 ? (
                <p role="status" className={styles.empty}>
                  Cargando métricas con alerta…
                </p>
              ) : alertedCharts.length === 0 ? (
                <p className={styles.empty}>
                  No hay lecturas con alerta en {range.label.toLowerCase()}.
                </p>
              ) : (
                <div className={styles.grid}>
                  {alertedCharts.map((group) => (
                    <MetricChartCard key={group.key} group={group} nodeId={nodeId} />
                  ))}
                </div>
              )}
            </div>
          )}

          {categorizedGroups.length > 0 && (
            <div className={styles.groups}>
              {categorizedGroups.map((group) => {
                const st = groupState[group.key] ?? {};
                const groupSensorSet = new Set(group.sensorIds);
                const groupCombined = st.open
                  ? mergeReadings(
                      st.readings ?? [],
                      liveReadings.filter((r) => groupSensorSet.has(r.sensor_id)),
                    )
                  : [];
                const charts = st.open
                  ? markAffected(
                      groupReadings(
                        groupCombined.filter((r) => {
                          const ts = Date.parse(r.measured_at ?? r.received_at ?? "");
                          return Number.isFinite(ts) && ts >= xRange.min;
                        }),
                        group.sensors,
                        sensorTypes,
                      ),
                      alerts,
                    ).filter((g) => !g.alert)
                  : [];

                return (
                  <details
                    key={group.key}
                    className={styles.accordion}
                    onToggle={(e) => handleToggle(group, e.currentTarget.open)}
                  >
                    <summary className={styles.accordionSummary}>
                      <span className={styles.accordionTitle}>
                        <group.Icon className={styles.groupIcon} aria-hidden="true" />
                        <span className={styles.accordionText}>
                          <span className={styles.groupTitle}>{group.title}</span>
                          <span className={styles.groupSub}>
                            {group.sensors.length === 1
                              ? "1 sensor"
                              : `${group.sensors.length} sensores`}
                          </span>
                        </span>
                      </span>
                      <MdExpandMore className={styles.chevron} aria-hidden="true" />
                    </summary>
                    <div className={styles.accordionBody}>
                      {st.loading ? (
                        <p role="status" className={styles.empty}>
                          Cargando métricas…
                        </p>
                      ) : st.error ? (
                        <p role="alert" className={styles.empty}>
                          {st.error}
                        </p>
                      ) : charts.length === 0 ? (
                        <p className={styles.empty}>
                          No hay lecturas en {range.label.toLowerCase()}.
                        </p>
                      ) : (
                        <div className={styles.grid}>
                          {charts.map((chart) => (
                            <MetricChartCard key={chart.key} group={chart} nodeId={nodeId} />
                          ))}
                        </div>
                      )}
                    </div>
                  </details>
                );
              })}
            </div>
          )}
        </>
      )}
    </section>
  );
}

export default SensorMetrics;
