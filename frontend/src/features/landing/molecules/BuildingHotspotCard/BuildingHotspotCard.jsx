import styles from "./BuildingHotspotCard.module.css";

/**
 * Molécula interactiva sobre el hero arquitectónico (inspirada en home.jpg):
 * pines seleccionables sobre el edificio + ficha técnica en tarjeta glass translúcida.
 */
function BuildingHotspotCard({ hotspots, activeId, onSelect }) {
  const active = hotspots.find((h) => h.id === activeId) ?? hotspots[0];

  return (
    <div className={styles.layer}>
      {hotspots.map((pin) => {
        const selected = pin.id === active.id;
        return (
          <button
            key={pin.id}
            type="button"
            className={`${styles.pin} ${selected ? styles.pinActive : ""}`}
            style={{ left: pin.x, top: pin.y }}
            aria-label={pin.label}
            aria-pressed={selected}
            onClick={() => onSelect(pin.id)}
          >
            <span className={styles.pinPulse} aria-hidden="true" />
            <span className={styles.pinCore} aria-hidden="true" />
          </button>
        );
      })}

      <aside className={styles.glassCard} aria-live="polite">
        <p className={styles.glassEyebrow}>{active.label}</p>
        <h3 className={styles.glassTitle}>{active.title}</h3>
        <dl className={styles.specs}>
          {active.rows.map((row) => (
            <div key={row.key} className={styles.specRow}>
              <dt>{row.key}:</dt>
              <dd>{row.value}</dd>
            </div>
          ))}
        </dl>
      </aside>
    </div>
  );
}

export default BuildingHotspotCard;
