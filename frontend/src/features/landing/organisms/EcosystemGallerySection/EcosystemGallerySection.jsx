import EyebrowLabel from "../../../../shared/ui/atoms/badges/EyebrowLabel";
import ModuleShowcaseCard from "../../molecules/ModuleShowcaseCard/ModuleShowcaseCard";
import { ECOSYSTEM_MODULES } from "../../landingData";
import styles from "./EcosystemGallerySection.module.css";

/**
 * Galería en 3 columnas de los módulos reales del ecosistema (bloque 4 de estadisticas.png).
 */
function EcosystemGallerySection() {
  return (
    <section id="ecosistema" className={styles.section} aria-labelledby="ecosystem-title">
      <div className={styles.header}>
        <div>
          <EyebrowLabel>Ecosistema Sentinel</EyebrowLabel>
          <h2 id="ecosystem-title" className={styles.title}>
            Tres capas que operan <span className={styles.highlight}>en sincronía.</span>
          </h2>
        </div>
        <p className={styles.subtitle}>
          Cada componente cumple un rol específico para garantizar visibilidad central y autonomía en campo.
        </p>
      </div>

      <div className={styles.grid}>
        {ECOSYSTEM_MODULES.map((mod) => (
          <ModuleShowcaseCard key={mod.id} module={mod} />
        ))}
      </div>
    </section>
  );
}

export default EcosystemGallerySection;
