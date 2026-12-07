import styles from "./ProcessStep.module.css";

/** Molécula de paso numerado (01, 02, 03 — inspirado en Our Process de estadisticas.png). */
function ProcessStep({ step }) {
  return (
    <li className={styles.step}>
      <span className={styles.badge}>{step.number}</span>
      <div>
        <h3 className={styles.title}>{step.title}</h3>
        <p className={styles.description}>{step.description}</p>
      </div>
    </li>
  );
}

export default ProcessStep;
