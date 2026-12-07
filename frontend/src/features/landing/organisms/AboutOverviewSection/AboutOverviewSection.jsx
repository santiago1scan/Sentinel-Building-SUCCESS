import EyebrowLabel from "../../../../shared/ui/atoms/badges/EyebrowLabel";
import KpiMetric from "../../../../shared/ui/atoms/metrics/KpiMetric";
import { ABOUT_KPIS } from "../../landingData";
import styles from "./AboutOverviewSection.module.css";

/**
 * Sección "Sobre la plataforma" con KPIs editoriales (bloque 2 de estadisticas.png).
 */
function AboutOverviewSection() {
  return (
    <section id="nosotros" className={styles.section} aria-labelledby="about-title">
      <div className={styles.visualPanel} aria-hidden="true">
        <span className={styles.visualChip}>
          <span className={styles.liveDot} /> Telemetría activa
        </span>
        <div className={styles.orbitRing} />
        <div className={styles.orb} />
        <div className={styles.signalReadout}>
          <span>REST · MQTT TLS 8883 · LoRa 46B</span>
          <strong>Sin puntos ciegos ante corte de red</strong>
        </div>
      </div>

      <div className={styles.content}>
        <EyebrowLabel>Sobre Sentinel Building</EyebrowLabel>
        <h2 id="about-title" className={styles.title}>
          Infraestructura inteligente diseñada para{" "}
          <span className={styles.highlight}>responder cuando todo falla.</span>
        </h2>
        <p className={styles.body}>
          Cada nodo combina acelerómetro sísmico, cámara térmica 8×8, sensor ambiental de gas
          y monitor eléctrico sobre una arquitectura de borde con almacenamiento local SQLite,
          malla LoRa entre pisos y enlace cifrado directo hacia el brigadista.
        </p>

        <div className={styles.kpis}>
          {ABOUT_KPIS.map((item) => (
            <KpiMetric
              key={item.label}
              value={item.value}
              label={item.label}
              sublabel={item.sublabel}
              tone={item.tone}
            />
          ))}
        </div>
      </div>
    </section>
  );
}

export default AboutOverviewSection;
