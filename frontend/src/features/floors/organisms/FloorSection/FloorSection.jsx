import { floorsService } from "../../services/floorsService";
import UploadImage from "../../../../shared/ui/molecules/UploadImage/UploadImage";
import FloorZonesOverlay from "../../molecules/FloorZonesOverlay/FloorZonesOverlay";
import ZoneBox from "../../molecules/ZoneBox/ZoneBox";
import styles from "./FloorSection.module.css";

/**
 * Un piso en dos columnas: 30% para el plano (.jpg HD <= 5 MB) mediante UploadImage
 * y 70% para el encabezado del piso, sus zonas y los nodos de cada zona.
 */
function FloorSection({ floor = null, title, levelText, zones, nodesByZone, onFloorUpdated }) {
  const hasMedia = floor?.floor_id != null;

  async function handlePlanUpload(file) {
    const updated = await floorsService.uploadFloorplan(floor.floor_id, file);
    onFloorUpdated?.(updated);
  }

  return (
    <section
      className={styles.floor}
      data-has-media={hasMedia ? "true" : "false"}
      aria-label={title}
    >
      {hasMedia && (
        <div className={styles.mediaCol}>
          <UploadImage
            imageUrl={floor.floorplan_url}
            alt={`Plano de ${title}`}
            label="Subir plano"
            replaceLabel="Cambiar plano"
            hint=".jpg HD · Máx. 5 MB"
            fit="contain"
            overlay={
              <FloorZonesOverlay
                floor={floor}
                zones={zones}
                nodesByZone={nodesByZone}
              />
            }
            onUpload={handlePlanUpload}
          />
          {floor.floorplan_width && floor.floorplan_height && (
            <p className={styles.dimensions}>
              {floor.floorplan_width}×{floor.floorplan_height} px
            </p>
          )}
        </div>
      )}

      <div className={styles.contentCol}>
        <header className={styles.header}>
          <h2 className={styles.title}>{title}</h2>
          {levelText && levelText !== title && <span className={styles.level}>{levelText}</span>}
        </header>

        {zones.length === 0 ? (
          <p className={styles.empty}>Sin zonas</p>
        ) : (
          <div className={styles.zones}>
            {zones.map((zone) => (
              <ZoneBox key={zone.zone_id} zone={zone} nodes={nodesByZone[zone.zone_id] ?? []} />
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

export default FloorSection;
