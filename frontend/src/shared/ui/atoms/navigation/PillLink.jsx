import { Link } from "react-router";
import styles from "./PillLink.module.css";

/**
 * Átomo de navegación en formato píldora (estilo hero arquitectónico).
 * Soporta enlaces internos (`to`), anclas (`href`) o botón (`onClick`).
 */
function PillLink({ to = null, href = null, active = false, variant = "ghost", onClick, children, className = "" }) {
  const classes = [
    styles.pill,
    styles[variant] ?? styles.ghost,
    active ? styles.active : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  if (to) {
    return (
      <Link to={to} className={classes} onClick={onClick}>
        {children}
      </Link>
    );
  }
  if (href) {
    return (
      <a href={href} className={classes} onClick={onClick}>
        {children}
      </a>
    );
  }
  return (
    <button type="button" className={classes} onClick={onClick}>
      {children}
    </button>
  );
}

export default PillLink;
