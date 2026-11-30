import { useRef, useState } from "react";
import { MdMap } from "react-icons/md";
import { floorsService } from "../../services/floorsService";
import { validateJpgFile } from "../../../../shared/lib/jpgUpload";
import { useAuthImage } from "../../../../shared/hooks/useAuthImage";
import ZoneBox from "../../molecules/ZoneBox/ZoneBox";
import styles from "./FloorSection.module.css";

/**
 * Un piso: su nombre en h2, botón para subir/cambiar el plano del piso (.jpg HD <= 5 MB)
 * y, debajo, una grilla con una caja por zona. Cada zona muestra los nodos que tiene.
 */
function FloorSection({ floor = null, title, levelText, zones, nodesByZone, onFloorUpdated }) {
  const fileInputRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const [planError, setPlanError] = useState("");
  const [planVersion, setPlanVersion] = useState(0);

  const floorplanSrc = useAuthImage(floor?.floorplan_url ?? null, planVersion);

  async function handlePlanSelected(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !floor?.floor_id) return;

    const validationError = validateJpgFile(file);
    if (validationError) {
      setPlanError(validationError);
      return;
    }

    setPlanError("");
    setUploading(true);
    try {
      const updated = await floorsService.uploadFloorplan(floor.floor_id, file);
      setPlanVersion((v) => v + 1);
      onFloorUpdated?.(updated);
    } catch (err) {
      setPlanError(err?.message ?? "No pudimos subir el plano del piso.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <section className={styles.floor} aria-label={title}>
      <header className={styles.header}>
        <div className={styles.heading}>
          <h2 className={styles.title}>{title}</h2>
          {levelText && levelText !== title && <span className={styles.level}>{levelText}</span>}
        </div>

        {floor?.floor_id != null && (
          <>
            <input
              ref={fileInputRef}
              type="file"
              accept=".jpg,image/jpeg"
              className={styles.hiddenInput}
              onChange={handlePlanSelected}
            />
            <button
              type="button"
              className={styles.planBtn}
              disabled={uploading}
              onClick={() => fileInputRef.current?.click()}
            >
              <MdMap aria-hidden="true" />
              {uploading
                ? "Subiendo…"
                : floor.floorplan_url
                  ? "Cambiar plano"
                  : "Agregar plano"}
            </button>
          </>
        )}
      </header>

      {planError && (
        <p role="alert" className={styles.planError}>
          {planError}
        </p>
      )}

      {floorplanSrc && (
        <details className={styles.planPreviewWrap}>
          <summary className={styles.planSummary}>
            Ver plano del piso
            {floor?.floorplan_width && floor?.floorplan_height
              ? ` (${floor.floorplan_width}×${floor.floorplan_height} px)`
              : ""}
          </summary>
          <img
            src={floorplanSrc}
            alt={`Plano de ${title}`}
            className={styles.planImg}
          />
        </details>
      )}

      {zones.length === 0 ? (
        <p className={styles.empty}>Sin zonas</p>
      ) : (
        <div className={styles.zones}>
          {zones.map((zone) => (
            <ZoneBox key={zone.zone_id} zone={zone} nodes={nodesByZone[zone.zone_id] ?? []} />
          ))}
        </div>
      )}
    </section>
  );
}

export default FloorSection;
