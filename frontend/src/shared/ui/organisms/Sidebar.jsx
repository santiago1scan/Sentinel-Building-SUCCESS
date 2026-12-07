import { useEffect, useState } from "react";
import { NavLink } from "react-router";
import { MdChevronLeft, MdLogout } from "react-icons/md";
import { authService } from "../../../features/login/services/authService";
import styles from "./Sidebar.module.css";

const menuItems = [
  { to: "/panel", name: "Panel principal", icon: "⌂" },
  { to: "/edificios", name: "Edificios", icon: "▦" },
  { to: "/nodos", name: "Nodos sensores", icon: "◉" },
  { to: "/eventos", name: "Eventos", icon: "⚠" },
  { to: "/historial", name: "Historial", icon: "◷" },
];

function Sidebar({ collapsed = false, onToggle, onLogout, signingOut = false }) {
  const [userInfo, setUserInfo] = useState({ name: "Administrador", email: "admin@sentinel.local" });

  useEffect(() => {
    if (typeof authService.onSessionChange !== "function") return undefined;
    return authService.onSessionChange((user) => {
      if (!user) return;
      setUserInfo({
        name: user.displayName || "Administrador",
        email: user.email || "admin@sentinel.local",
      });
    });
  }, []);

  return (
    <aside
      className={styles.sidebar}
      data-collapsed={collapsed ? "true" : "false"}
      aria-hidden={collapsed}
    >
      <div className={styles.brand}>
        <div className={styles.brandTop}>
          <div className={styles.brandRow}>
            <span className={styles.brandGrid} aria-hidden="true">
              <span />
              <span />
              <span />
              <span />
            </span>
            <h2>Sentinel Building</h2>
          </div>

          {typeof onToggle === "function" && (
            <button
              type="button"
              className={styles.collapseBtn}
              onClick={onToggle}
              aria-label="Ocultar barra lateral"
              title="Ocultar barra lateral"
              tabIndex={collapsed ? -1 : 0}
            >
              <MdChevronLeft aria-hidden="true" />
            </button>
          )}
        </div>
        <span>Monitoreo y coordinación de emergencias</span>
      </div>

      <nav className={styles.nav} aria-label="Principal">
        {menuItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === "/panel"}
            tabIndex={collapsed ? -1 : 0}
            className={({ isActive }) =>
              `${styles.link} ${isActive ? styles.active : ""}`
            }
          >
            <span className={styles.icon} aria-hidden="true">{item.icon}</span>
            {item.name}
          </NavLink>
        ))}
      </nav>

      <div className={styles.profile}>
        <div className={styles.profileMeta}>
          <strong>{userInfo.name}</strong>
          <span>{userInfo.email}</span>
        </div>

        {typeof onLogout === "function" && (
          <button
            type="button"
            className={styles.logoutBtn}
            onClick={onLogout}
            disabled={signingOut}
            tabIndex={collapsed ? -1 : 0}
          >
            <MdLogout aria-hidden="true" />
            <span>{signingOut ? "Saliendo…" : "Cerrar sesión"}</span>
          </button>
        )}
      </div>
    </aside>
  );
}

export default Sidebar;
