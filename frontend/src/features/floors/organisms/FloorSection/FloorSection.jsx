import { Link, useNavigate } from "react-router";
import { floorsService } from "../../services/floorsService";
import { zonesService } from "../../../../shared/services/zonesService";
import UploadImage from "../../../../shared/ui/molecules/UploadImage/UploadImage";
import FloorZonesOverlay from "../../molecules/FloorZonesOverlay/FloorZonesOverlay";
import ZoneBox from "../../molecules/ZoneBox/ZoneBox";
import styles from "./FloorSection.module.css";

/**
 * Un piso en dos columnas: 30% para el plano (.jpg HD <= 5 MB) mediante UploadImage
 * y 70% para el encabezado del piso, sus zonas y los nodos de cada zona.
 */
function FloorSection({ floor = null, title, levelText, zones, nodesByZone, onFloorUpdated }) {
  const navigate = useNavigate();
  const hasMedia = floor?.floor_id != null;
  const markedZones = zones.filter((z) => Array.isArray(z.grid_cells) && z.grid_cells.length > 0);
  const hasMarkedZones = markedZones.length > 0;

  async function clearMarkedZones() {
    if (!hasMarkedZones) return [];
    await Promise.all(markedZones.map((z) => zonesService.clearGridCells(z.zone_id)));
    return markedZones.map((z) => z.zone_id);
  }

  async function handlePlanUpload(file) {
    const hadPlan = Boolean(floor.floorplan_url);
    const clearedIds = hadPlan && hasMarkedZones ? await clearMarkedZones() : [];
    const updated = await floorsService.uploadFloorplan(floor.floor_id, file);
    onFloorUpdated?.(updated, clearedIds);
    // SCRUM-122: al reemplazar un plano con zonas marcadas, limpia marcas y redirige al editor de grilla.
    if (hadPlan && clearedIds.length > 0) {
      navigate(`/panel/zones/${clearedIds[0]}/grid`);
    }
  }

  async function handlePlanDelete() {
    const clearedIds = hasMarkedZones ? await clearMarkedZones() : [];
    await floorsService.deleteFloorplan(floor.floor_id);
    onFloorUpdated?.(
      { ...floor, floorplan_url: null, floorplan_width: null, floorplan_height: null },
      clearedIds,
    );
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
            deleteLabel="Eliminar plano"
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
            onDelete={handlePlanDelete}
            confirmReplaceWarning={
              hasMarkedZones
                ? `Este piso tiene ${markedZones.length} zona(s) marcada(s). Al reemplazar el plano se borrarán las marcas actuales y te llevaremos al editor de grilla para volver a marcarlas.`
                : null
            }
            confirmDeleteWarning={
              hasMarkedZones
                ? `Este piso tiene ${markedZones.length} zona(s) marcada(s). Al eliminar el plano se borrarán todas las marcas actuales.`
                : null
            }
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
          <h2 className={styles.title}>
            {hasMedia ? (
              <Link to={`/panel/floors/${floor.floor_id}`} style={{ color: "inherit", textDecoration: "none" }}>
                {title}
              </Link>
            ) : (
              title
            )}
          </h2>
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
            {levelText && levelText !== title && <span className={styles.level}>{levelText}</span>}
            {hasMedia && (
              <Link to={`/panel/floors/${floor.floor_id}`} className={styles.level}>
                Ver detalle →
              </Link>
            )}
          </div>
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
