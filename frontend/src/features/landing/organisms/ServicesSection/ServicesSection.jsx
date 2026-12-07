import { MdArrowForward } from "react-icons/md";
import EyebrowLabel from "../../../../shared/ui/atoms/badges/EyebrowLabel";
import PillLink from "../../../../shared/ui/atoms/navigation/PillLink";
import ServiceCard from "../../molecules/ServiceCard/ServiceCard";
import { SERVICES } from "../../landingData";
import styles from "./ServicesSection.module.css";

/**
 * Sección de servicios ofrecidos por Sentinel Building (bloque 3 de estadisticas.png).
 */
function ServicesSection() {
  return (
    <section id="servicios" className={styles.section} aria-labelledby="services-title">
      <div className={styles.intro}>
        <EyebrowLabel tone="cobalt">Nuestros servicios</EyebrowLabel>
        <h2 id="services-title" className={styles.title}>
          De la detección a la respuesta —{" "}
          <span className={styles.highlight}>todo integrado.</span>
        </h2>
        <p className={styles.lead}>
          Cobertura completa de principio a fin: sensores físicos, retención local autónoma y
          coordinación inmediata para administradores y brigadistas.
        </p>
        <PillLink to="/login" variant="cobalt">
          Explorar el panel <MdArrowForward aria-hidden="true" />
        </PillLink>
      </div>

      <div className={styles.cards}>
        {SERVICES.map((service, index) => (
          <ServiceCard key={service.id} service={service} elevated={index === 1} />
        ))}
      </div>
    </section>
  );
}

export default ServicesSection;
