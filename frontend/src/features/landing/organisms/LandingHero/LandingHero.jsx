import { useState } from "react";
import { Link } from "react-router";
import { MdArrowForward } from "react-icons/md";
import heroBuilding from "../../../../assets/sentinel-hero.jpg";
import PillLink from "../../../../shared/ui/atoms/navigation/PillLink";
import BuildingHotspotCard from "../../molecules/BuildingHotspotCard/BuildingHotspotCard";
import { HERO_HOTSPOTS, HERO_NAV, HERO_PILLARS } from "../../landingData";
import styles from "./LandingHero.module.css";

/**
 * Organismo Hero arquitectónico (inspirado en home.jpg) con paleta Midnight, Cobalto y Acid Lime.
 * Incluye barra superior en píldoras, tipografía gigante detrás de la estructura y pines interactivos.
 */
function LandingHero() {
  const [activeHotspot, setActiveHotspot] = useState(HERO_HOTSPOTS[0].id);

  return (
    <section id="inicio" className={styles.hero} aria-label="Presentación Sentinel Building">
      <img
        src={heroBuilding}
        alt=""
        aria-hidden="true"
        className={styles.bgImage}
      />
      <div className={styles.scrim} aria-hidden="true" />

      <header className={styles.topbar}>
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
          {HERO_NAV.map((item, idx) => (
            <PillLink key={item.href} href={item.href} active={idx === 0}>
              {item.label}
            </PillLink>
          ))}
        </nav>

        <div className={styles.actions}>
          <PillLink to="/login" variant="lime">
            Iniciar sesión <MdArrowForward aria-hidden="true" />
          </PillLink>
        </div>
      </header>

      <div className={styles.stage}>
        <div className={styles.metaRow}>
          <span className={styles.metaTag}>Sentinel Building · SUCCESS</span>
          <span className={styles.metaCenter}>
            2026 · Arquitectura de seguridad inteligente
          </span>
          <ul className={styles.pillarList}>
            {HERO_PILLARS.map((item) => (
              <li key={item}>— {item}</li>
            ))}
          </ul>
        </div>

        <div className={styles.displayWrap}>
          <h1 className={styles.displayTitle}>
            <span className={styles.srOnly}>Sentinel Building — </span>
            <span className={styles.giantWord} aria-hidden="true">
              SENTINEL
            </span>
            <span className={styles.scriptWord} aria-hidden="true">
              Building
            </span>
          </h1>
        </div>

        <div className={styles.hotspotWrap}>
          <BuildingHotspotCard
            hotspots={HERO_HOTSPOTS}
            activeId={activeHotspot}
            onSelect={setActiveHotspot}
          />
        </div>
      </div>

      <div className={styles.bottomBar}>
        <div className={styles.hotspotTabs} role="group" aria-label="Explorar sensores del edificio">
          {HERO_HOTSPOTS.map((pin) => (
            <button
              key={pin.id}
              type="button"
              className={`${styles.tabBtn} ${activeHotspot === pin.id ? styles.tabBtnActive : ""}`}
              onClick={() => setActiveHotspot(pin.id)}
            >
              {pin.label}
            </button>
          ))}
        </div>

        <div className={styles.editorialCols}>
          <p>
            Sabe qué pasa en cada piso mediante monitoreo continuo. Sentinel Building conecta los sensores
            de cada edificio a un solo panel, detecta condiciones fuera de rango y registra cada atención.
          </p>
          <p>
            Diseñado para emergencias reales: si se corta la red o la energía, los nodos en borde
            conmutan a malla LoRa cifrada y envían alertas y mapa esquemático al brigadista en campo.
          </p>
        </div>
      </div>
    </section>
  );
}

export default LandingHero;
