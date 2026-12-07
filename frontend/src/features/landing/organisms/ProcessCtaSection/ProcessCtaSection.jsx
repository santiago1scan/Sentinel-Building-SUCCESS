import { MdArrowForward } from "react-icons/md";
import EyebrowLabel from "../../../../shared/ui/atoms/badges/EyebrowLabel";
import PillLink from "../../../../shared/ui/atoms/navigation/PillLink";
import ProcessStep from "../../molecules/ProcessStep/ProcessStep";
import { PROCESS_STEPS } from "../../landingData";
import styles from "./ProcessCtaSection.module.css";

/**
 * Proceso operativo 01-02-03 + banner CTA final + footer (bloques 5 y 6 de estadisticas.png).
 */
function ProcessCtaSection() {
  return (
    <section id="proceso" className={styles.section} aria-labelledby="process-title">
      <div className={styles.processGrid}>
        <div className={styles.processLead}>
          <EyebrowLabel tone="cobalt">Cómo funciona</EyebrowLabel>
          <h2 id="process-title" className={styles.title}>
            Un flujo simple.{" "}
            <span className={styles.highlight}>Respuesta crítica inmediata.</span>
          </h2>
          <p className={styles.desc}>
            Sin intervención manual: cada nodo se registra con aprobación de administrador,
            protege el tráfico con tokens y conmuta de canal automáticamente ante caídas.
          </p>
        </div>

        <ol className={styles.steps}>
          {PROCESS_STEPS.map((step) => (
            <ProcessStep key={step.number} step={step} />
          ))}
        </ol>
      </div>

      <div className={styles.ctaBanner}>
        <div className={styles.ctaText}>
          <h3>
            Monitorea tus edificios con{" "}
            <span className={styles.highlight}>Sentinel Building</span> hoy.
          </h3>
          <p>
            Accede al panel de administración para gestionar edificios, planos HD por piso, nodos y alertas de monitoreo.
          </p>
        </div>
        <PillLink to="/login" variant="lime">
          Acceder al panel <MdArrowForward aria-hidden="true" />
        </PillLink>
      </div>

      <footer className={styles.footer}>
        <span>© 2026 Sentinel Building · SUCCESS</span>
        <nav className={styles.footerNav} aria-label="Pie de página">
          <a href="#inicio">Inicio</a>
          <a href="#nosotros">Plataforma</a>
          <a href="#servicios">Servicios</a>
          <a href="#ecosistema">Ecosistema</a>
        </nav>
        <span className={styles.tagline}>Monitoreo · Resiliencia · Respuesta</span>
      </footer>
    </section>
  );
}

export default ProcessCtaSection;
