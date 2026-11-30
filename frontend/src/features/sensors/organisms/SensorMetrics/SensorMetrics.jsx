import { useMemo, useState } from "react";
import MetricChartCard from "../../molecules/MetricChartCard/MetricChartCard";
import { groupReadings, markAffected } from "../../sensorMetrics";
import styles from "./SensorMetrics.module.css";

const RANGES = [
  { key: "1h", label: "Última hora", ms: 60 * 60_000 },
  { key: "24h", label: "Últimas 24 horas", ms: 24 * 60 * 60_000 },
];

/**
 * Sección "Métricas": una gráfica por sensor y métrica a partir de sus lecturas filtradas a la
 * ventana elegida (últimas 24 horas por defecto, o última hora). Las gráficas afectadas por una
 * alerta del nodo van primero y se marcan en rojo.
 */
function SensorMetrics({ readings, sensors, sensorTypes, alerts = [], now }) {
  const [rangeKey, setRangeKey] = useState("24h");
  const range = RANGES.find((r) => r.key === rangeKey) ?? RANGES[1];

  const [fallbackNow] = useState(() => Date.now());
  const refNow = now ?? fallbackNow;
  const xRange = useMemo(
    () => ({ min: refNow - range.ms, max: refNow }),
    [refNow, range.ms],
  );

  const filteredReadings = useMemo(() => {
    const cutoff = xRange.min;
    return (readings ?? []).filter((r) => {
      const ts = Date.parse(r.measured_at ?? r.received_at ?? "");
      return Number.isFinite(ts) && ts >= cutoff;
    });
  }, [readings, xRange]);

  const groups = useMemo(
    () => markAffected(groupReadings(filteredReadings, sensors, sensorTypes), alerts),
    [filteredReadings, sensors, sensorTypes, alerts],
  );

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
              onClick={() => setRangeKey(opt.key)}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {groups.length === 0 ? (
        <p className={styles.empty}>
          {readings?.length > 0
            ? `No hay lecturas en ${range.label.toLowerCase()}.`
            : "Este nodo aún no ha recibido lecturas."}
        </p>
      ) : (
        <div className={styles.grid}>
          {groups.map((group) => (
            <MetricChartCard key={group.key} group={group} xRange={xRange} />
          ))}
        </div>
      )}
    </section>
  );
}

export default SensorMetrics;
