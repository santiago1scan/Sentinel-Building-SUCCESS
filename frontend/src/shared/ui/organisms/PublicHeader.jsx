import { Link } from "react-router";
import styles from "./PublicHeader.module.css";

/**
 * Encabezado de las pantallas públicas (login).
 * action: { to, label } opcional, se muestra como píldora a la derecha.
 */
function PublicHeader({ action }) {
  return (
    <header className={styles.header}>
      <div className={styles.inner}>
        <Link to="/" className={styles.brand}>
          <span className={styles.brandGrid} aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
          </span>
          <span>Sentinel Building</span>
        </Link>

        {action && (
          <Link to={action.to} className={styles.button}>
            {action.label}
          </Link>
        )}
      </div>
    </header>
  );
}

export default PublicHeader;
