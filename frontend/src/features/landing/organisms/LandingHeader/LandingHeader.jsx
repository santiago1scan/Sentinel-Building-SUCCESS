import { useEffect, useState } from "react";
import { Link } from "react-router";
import { MdArrowForward } from "react-icons/md";
import PillLink from "../../../../shared/ui/atoms/navigation/PillLink";
import { authService } from "../../../login/services/authService";
import { HERO_NAV } from "../../landingData";
import styles from "./LandingHeader.module.css";

/**
 * Cabecera fija de la landing pública: acompaña el scroll en todas las secciones (#inicio..#proceso),
 * resalta la sección activa y dirige al panel directo si la sesión ya está autenticada.
 */
function LandingHeader() {
  const [scrolled, setScrolled] = useState(false);
  const [activeHref, setActiveHref] = useState(() => window.location.hash || HERO_NAV[0].href);
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => {
    if (typeof authService.onSessionChange !== "function") return undefined;
    return authService.onSessionChange((user) => {
      setSignedIn(Boolean(user));
    });
  }, []);

  useEffect(() => {
    function handleScroll() {
      setScrolled(window.scrollY > 24);

      const offset = 140;
      let current = HERO_NAV[0].href;
      for (const item of HERO_NAV) {
        const id = item.href.replace(/^#/, "");
        const el = document.getElementById(id);
        if (!el) continue;
        const rect = el.getBoundingClientRect();
        if (rect.top <= offset) {
          current = item.href;
        }
      }
      setActiveHref(current);
    }

    function handleHashChange() {
      if (window.location.hash) {
        setActiveHref(window.location.hash);
      }
    }

    handleScroll();
    window.addEventListener("scroll", handleScroll, { passive: true });
    window.addEventListener("hashchange", handleHashChange);
    return () => {
      window.removeEventListener("scroll", handleScroll);
      window.removeEventListener("hashchange", handleHashChange);
    };
  }, []);

  return (
    <header className={`${styles.header} ${scrolled ? styles.scrolled : ""}`}>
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

        <nav className={styles.pills} aria-label="Navegación principal">
          {HERO_NAV.map((item) => (
            <PillLink
              key={item.href}
              href={item.href}
              active={activeHref === item.href}
              onClick={() => setActiveHref(item.href)}
            >
              {item.label}
            </PillLink>
          ))}
        </nav>

        <div className={styles.actions}>
          <PillLink to={signedIn ? "/panel" : "/login"} variant="lime">
            {signedIn ? "Ir al panel" : "Iniciar sesión"}{" "}
            <MdArrowForward aria-hidden="true" />
          </PillLink>
        </div>
      </div>
    </header>
  );
}

export default LandingHeader;
