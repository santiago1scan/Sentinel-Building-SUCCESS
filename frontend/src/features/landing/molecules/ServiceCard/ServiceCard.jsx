import { Link } from "react-router";
import { MdArrowForward, MdHub, MdRadar, MdSensors } from "react-icons/md";
import styles from "./ServiceCard.module.css";

const ICONS = {
  sensors: MdSensors,
  mesh: MdHub,
  radar: MdRadar,
};

/** Molécula de tarjeta de servicio (inspirada en las 3 cards de estadisticas.png). */
function ServiceCard({ service, elevated = false }) {
  const Icon = ICONS[service.icon] ?? MdSensors;

  return (
    <Link to={service.to} className={`${styles.card} ${elevated ? styles.elevated : ""}`}>
      <div className={styles.top}>
        <span className={styles.iconBox} aria-hidden="true">
          <Icon />
        </span>
        <span className={styles.tag}>{service.tag}</span>
      </div>

      <h3 className={styles.title}>{service.title}</h3>
      <p className={styles.description}>{service.description}</p>

      <div className={styles.visual} aria-hidden="true">
        <div className={styles.glow} />
        <span className={styles.arrowBtn}>
          <MdArrowForward />
        </span>
      </div>
    </Link>
  );
}

export default ServiceCard;
