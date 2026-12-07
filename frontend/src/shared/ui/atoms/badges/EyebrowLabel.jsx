import styles from "./EyebrowLabel.module.css";

/** Micro-etiqueta editorial con línea de acento (estilo estadisticas.png). */
function EyebrowLabel({ children, tone = "lime" }) {
  return (
    <p className={styles.eyebrow} data-tone={tone}>
      <span className={styles.bar} aria-hidden="true" />
      {children}
    </p>
  );
}

export default EyebrowLabel;
