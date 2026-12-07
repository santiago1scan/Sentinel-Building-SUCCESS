import { useEffect, useState } from "react";
import { Link, NavLink } from "react-router";
import { MdClose, MdLogout, MdMenu } from "react-icons/md";
import { authService } from "../../../features/login/services/authService";
import styles from "./PanelNavbar.module.css";

const NAV_ITEMS = [
  { to: "/panel", label: "Panel", end: true },
  { to: "/edificios", label: "Edificios" },
  { to: "/nodos", label: "Nodos sensores" },
  { to: "/eventos", label: "Eventos" },
  { to: "/historial", label: "Historial" },
];

/**
 * Barra de navegación superior fija del panel con la misma estética de píldoras del Home:
 * marca a la izquierda, navegación centrada en cápsula glass y usuario + logout a la derecha.
 */
function PanelNavbar({ onLogout, signingOut = false }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [userInfo, setUserInfo] = useState({ name: "Administrador", email: "" });

  useEffect(() => {
    if (typeof authService.onSessionChange !== "function") return undefined;
    return authService.onSessionChange((user) => {
      if (!user) return;
      setUserInfo({
        name: user.displayName || "Administrador",
        email: user.email || "",
      });
    });
  }, []);

  return (
    <header className={styles.navbar}>
      <div className={styles.inner}>
        <Link to="/panel" className={styles.brand}>
          <span className={styles.brandGrid} aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
          </span>
          <span>Sentinel Building</span>
        </Link>

        <nav className={styles.pills} aria-label="Principal">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={Boolean(item.end)}
              className={({ isActive }) =>
                `${styles.pill} ${isActive ? styles.pillActive : ""}`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className={styles.actions}>
          {userInfo.email && (
            <span className={styles.userChip} title={userInfo.email}>
              <span className={styles.userDot} aria-hidden="true" />
              {userInfo.email}
            </span>
          )}

          {typeof onLogout === "function" && (
            <button
              type="button"
              className={styles.logoutBtn}
              onClick={onLogout}
              disabled={signingOut}
            >
              <MdLogout aria-hidden="true" />
              <span>{signingOut ? "Saliendo…" : "Cerrar sesión"}</span>
            </button>
          )}

          <button
            type="button"
            className={styles.menuBtn}
            onClick={() => setMenuOpen((prev) => !prev)}
            aria-label={menuOpen ? "Cerrar menú" : "Abrir menú"}
            aria-expanded={menuOpen}
          >
            {menuOpen ? <MdClose aria-hidden="true" /> : <MdMenu aria-hidden="true" />}
          </button>
        </div>
      </div>

      {menuOpen && (
        <nav className={styles.mobileMenu} aria-label="Navegación móvil">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={Boolean(item.end)}
              onClick={() => setMenuOpen(false)}
              className={({ isActive }) =>
                `${styles.mobileLink} ${isActive ? styles.pillActive : ""}`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
      )}
    </header>
  );
}

export default PanelNavbar;
