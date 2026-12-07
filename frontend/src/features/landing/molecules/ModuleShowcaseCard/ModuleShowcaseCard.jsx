import { Link } from "react-router";
import { MdNorthEast } from "react-icons/md";
import styles from "./ModuleShowcaseCard.module.css";

/** Molécula de tarjeta de módulo del ecosistema (inspirada en Selected Projects de estadisticas.png). */
function ModuleShowcaseCard({ module }) {
  return (
    <Link to={module.to} className={styles.card} data-accent={module.accent}>
      <div className={styles.canvas} aria-hidden="true">
        <div className={styles.gridOverlay} />
        <ul className={styles.chips}>
          {module.metrics.map((m) => (
            <li key={m}>{m}</li>
          ))}
        </ul>
      </div>

      <div className={styles.footer}>
        <div>
          <p className={styles.category}>{module.category}</p>
          <h3 className={styles.title}>{module.title}</h3>
          <p className={styles.summary}>{module.summary}</p>
        </div>
        <span className={styles.circleBtn} aria-hidden="true">
          <MdNorthEast />
        </span>
      </div>
    </Link>
  );
}

export default ModuleShowcaseCard;
