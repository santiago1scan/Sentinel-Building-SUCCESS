import { Link, useNavigate } from "react-router";
import { MdArrowOutward } from "react-icons/md";
import { floorsService } from "../../services/floorsService";
import { zonesService } from "../../../../shared/services/zonesService";
import UploadImage from "../../../../shared/ui/molecules/UploadImage/UploadImage";
import FloorZonesOverlay from "../../molecules/FloorZonesOverlay/FloorZonesOverlay";
import ZoneBox from "../../molecules/ZoneBox/ZoneBox";
import styles from "./FloorSection.module.css";

function getZoneSeverity(zoneNodes) {
  if (zoneNodes.some((n) => n.alertStatus === "alert")) return "alert";
  if (zoneNodes.some((n) => n.alertStatus === "warning")) return "warning";
  return "none";
}

const SEVERITY_RANK = { alert: 0, warning: 1, none: 2 };

/**
 * Tarjeta editorial de un piso (inspirada en estadisticas.png):
 * La información del piso (plano, título, nivel, conteos y estado) es protagonista;
 * las zonas se presentan como apoyo discreto salvo cuando tienen alertas activas.
 */
function FloorSection({ floor = null, title, levelText, zones, nodesByZone, onFloorUpdated }) {
  const navigate = useNavigate();
  const hasMedia = floor?.floor_id != null;
  const markedZones = zones.filter((z) => Array.isArray(z.grid_cells) && z.grid_cells.length > 0);
  const hasMarkedZones = markedZones.length > 0;

  const zoneEntries = zones
    .map((zone) => {
      const zoneNodes = nodesByZone[zone.zone_id] ?? [];
      return { zone, nodes: zoneNodes, severity: getZoneSeverity(zoneNodes) };
    })
    .sort((a, b) => SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity]);

  const totalNodes = zoneEntries.reduce((sum, entry) => sum + entry.nodes.length, 0);
  const alertNodes = zoneEntries.reduce(
    (sum, entry) => sum + entry.nodes.filter((n) => n.alertStatus === "alert").length,
    0,
  );
  const warningNodes = zoneEntries.reduce(
    (sum, entry) => sum + entry.nodes.filter((n) => n.alertStatus === "warning").length,
    0,
  );
  const floorStatus = alertNodes > 0 ? "alert" : warningNodes > 0 ? "warning" : "normal";
  const hasAnyAlert = floorStatus !== "normal";

  async function clearMarkedZones() {
    if (!hasMarkedZones) return [];
    await Promise.all(markedZones.map((z) => zonesService.clearGridCells(z.zone_id)));
    return markedZones.map((z) => z.zone_id);
  }

  async function handlePlanUpload(file) {
    const hadPlan = Boolean(floor.floorplan_url);
    const updated = await floorsService.uploadFloorplan(floor.floor_id, file);
    const clearedIds = hadPlan && hasMarkedZones ? await clearMarkedZones() : [];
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

  function handleCardClick(event) {
    if (!hasMedia) return;
    if (event.target.closest('[data-zones-section="true"]')) return;
    if (event.target.closest('a, button, input, [role="dialog"]')) return;
    navigate(`/panel/floors/${floor.floor_id}`);
  }

  return (
    <section
      className={styles.floor}
      data-has-media={hasMedia ? "true" : "false"}
      data-floor-status={floorStatus}
      aria-label={title}
      onClick={handleCardClick}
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
            readOnly={Boolean(floor.floorplan_url)}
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
              Plano HD · {floor.floorplan_width}×{floor.floorplan_height} px
            </p>
          )}
        </div>
      )}

      <div className={styles.contentCol}>
        <header className={styles.header}>
          <div className={styles.titleBlock}>
            <div className={styles.metaLine}>
              {levelText && <span className={styles.levelBadge}>{levelText}</span>}
              <span className={styles.statusPill} data-status={floorStatus}>
                {floorStatus === "alert"
                  ? `${alertNodes} nodo(s) en alerta`
                  : floorStatus === "warning"
                    ? `${warningNodes} nodo(s) en revisión`
                    : "Operación normal"}
              </span>
            </div>

            <h2 className={styles.title}>
              {hasMedia ? (
                <Link to={`/panel/floors/${floor.floor_id}`} className={styles.titleLink}>
                  {title}
                </Link>
              ) : (
                title
              )}
            </h2>
          </div>

          {hasMedia && (
            <Link
              to={`/panel/floors/${floor.floor_id}`}
              className={styles.circleAction}
              aria-label={`Abrir detalle de ${title}`}
              title={`Abrir ${title}`}
            >
              <MdArrowOutward aria-hidden="true" />
            </Link>
          )}
        </header>

        <dl className={styles.floorMetrics} aria-label={`Resumen de ${title}`}>
          <div className={styles.metricItem}>
            <dt>Nodos</dt>
            <dd className={styles.metricLime}>{totalNodes}</dd>
          </div>
          <div className={styles.metricItem}>
            <dt>Zonas</dt>
            <dd>{zones.length}</dd>
          </div>
          <div className={styles.metricItem}>
            <dt>En plano</dt>
            <dd>
              {markedZones.length}/{zones.length}
            </dd>
          </div>
          <div className={styles.metricItem}>
            <dt>Incidentes</dt>
            <dd data-alert={hasAnyAlert ? floorStatus : "none"}>
              {alertNodes + warningNodes}
            </dd>
          </div>
        </dl>

        <div
          className={styles.zonesSection}
          data-zones-section="true"
          data-has-alert={hasAnyAlert ? "true" : "false"}
        >
          <p className={styles.zonesLabel}>
            {hasAnyAlert
              ? "Zonas con alerta prioritaria y cobertura del piso"
              : `Zonas de apoyo (${zones.length})`}
          </p>

          {zones.length === 0 ? (
            <p className={styles.empty}>Sin zonas configuradas en este piso.</p>
          ) : (
            <div className={styles.zones}>
              {zoneEntries.map(({ zone, nodes, severity }) => (
                <ZoneBox
                  key={zone.zone_id}
                  zone={zone}
                  nodes={nodes}
                  severity={severity}
                />
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

export default FloorSection;
