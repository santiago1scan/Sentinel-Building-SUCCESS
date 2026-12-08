import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { MdCheck, MdEdit, MdGridOn, MdImage } from "react-icons/md";
import { floorsService } from "../../features/floors/services/floorsService";
import { zonesService } from "../../shared/services/zonesService";
import { nodesService } from "../../shared/services/nodesService";
import { alertsService } from "../../shared/services/alertsService";
import { ApiError } from "../../shared/services/httpClient";
import { useAlertedNodes } from "../../features/nodes/hooks/useAlertedNodes";
import { getZoneColor } from "../../features/floors/zonePalette";
import EyebrowLabel from "../../shared/ui/atoms/badges/EyebrowLabel";
import KpiMetric from "../../shared/ui/atoms/metrics/KpiMetric";
import Button from "../../shared/ui/atoms/buttons/Button";
import UploadImage from "../../shared/ui/molecules/UploadImage/UploadImage";
import FloorZonesOverlay from "../../features/floors/molecules/FloorZonesOverlay/FloorZonesOverlay";
import ZoneBox from "../../features/floors/molecules/ZoneBox/ZoneBox";
import FloorInfoForm from "../../features/floors/molecules/FloorInfoForm/FloorInfoForm";
import FloorAlertsHistory from "../../features/floors/organisms/FloorAlertsHistory/FloorAlertsHistory";
import styles from "./FloorDetailPage.module.css";

function getZoneSeverity(zoneNodes = []) {
  if (zoneNodes.some((n) => n.alertStatus === "alert")) return "alert";
  if (zoneNodes.some((n) => n.alertStatus === "warning")) return "warning";
  return "none";
}

/**
 * Página dedicada de detalle de un piso (US35 / SCRUM-143..148):
 * - Layout editorial inspirado en estadisticas.png (hero + KPIs + plano interactivo + grid destacado de zonas).
 * - Modo edición bajo demanda ("Editar piso") que desbloquea: edición de info del piso,
 *   edición/eliminación del plano HD y enlaces a la grilla de cada zona.
 */
function FloorDetailPage() {
  const { floorId } = useParams();
  const navigate = useNavigate();
  const { statusByNode } = useAlertedNodes();
  const [state, setState] = useState({ status: "loading" });
  const [isEditing, setIsEditing] = useState(false);
  const [activeZoneId, setActiveZoneId] = useState(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      floorsService.getMap(floorId),
      nodesService.list(),
      alertsService.list({ limit: 200 }),
    ])
      .then(([mapData, allNodes, allAlerts]) => {
        if (!active) return;
        const floor = mapData.floor ?? mapData;
        const zones = mapData.zones ?? [];
        const zoneIds = new Set(zones.map((z) => z.zone_id));
        const nodes = (allNodes ?? []).filter((n) => zoneIds.has(n.zone_id));
        const nodeIds = new Set(nodes.map((n) => n.node_id));
        const alerts = (allAlerts ?? []).filter(
          (a) => nodeIds.has(a.node_id) || zoneIds.has(a.zone_id),
        );
        setState({ status: "ready", floor, zones, nodes, alerts });
      })
      .catch((error) => {
        if (!active) return;
        const notFound = error instanceof ApiError && error.status === 404;
        setState({ status: notFound ? "notfound" : "error" });
      });
    return () => {
      active = false;
    };
  }, [floorId]);

  const nodesByZone = useMemo(() => {
    if (state.status !== "ready") return {};
    const grouped = {};
    for (const node of state.nodes) {
      (grouped[node.zone_id] ??= []).push({
        ...node,
        alertStatus: statusByNode[node.node_id] ?? null,
      });
    }
    return grouped;
  }, [state, statusByNode]);

  if (state.status === "loading") {
    return <p role="status">Cargando piso…</p>;
  }
  if (state.status === "notfound") {
    return (
      <p role="alert" className={styles.error}>
        No encontramos este piso.
      </p>
    );
  }
  if (state.status === "error") {
    return (
      <p role="alert" className={styles.error}>
        No pudimos cargar el piso. Intenta de nuevo.
      </p>
    );
  }

  const { floor, zones, nodes, alerts } = state;
  const markedZones = zones.filter((z) => Array.isArray(z.grid_cells) && z.grid_cells.length > 0);
  const hasMarkedZones = markedZones.length > 0;
  const title = floor.name || `Piso ${floor.level ?? floorId}`;

  const alertNodesCount = nodes.filter((n) => statusByNode[n.node_id] === "alert").length;
  const warningNodesCount = nodes.filter((n) => statusByNode[n.node_id] === "warning").length;
  const floorStatus = alertNodesCount > 0 ? "alert" : warningNodesCount > 0 ? "warning" : "normal";

  const zoneVisuals = zones.map((zone, index) => {
    const zoneNodes = nodesByZone[zone.zone_id] ?? [];
    const severity = getZoneSeverity(zoneNodes);
    const tone = severity === "none" ? null : severity;
    const color = getZoneColor(index, tone);
    return { zone, nodes: zoneNodes, severity, color };
  });

  async function clearMarkedZones() {
    if (!hasMarkedZones) return [];
    await Promise.all(markedZones.map((z) => zonesService.clearGridCells(z.zone_id)));
    return markedZones.map((z) => z.zone_id);
  }

  async function handlePlanUpload(file) {
    const hadPlan = Boolean(floor.floorplan_url);
    const updated = await floorsService.uploadFloorplan(floor.floor_id ?? floorId, file);
    const clearedIds = hadPlan && hasMarkedZones ? await clearMarkedZones() : [];
    setState((prev) =>
      prev.status === "ready"
        ? {
            ...prev,
            floor: updated,
            zones:
              clearedIds.length > 0
                ? prev.zones.map((z) => (clearedIds.includes(z.zone_id) ? { ...z, grid_cells: [] } : z))
                : prev.zones,
          }
        : prev,
    );
    if (hadPlan && clearedIds.length > 0) {
      navigate(`/panel/zones/${clearedIds[0]}/grid`);
    }
  }

  async function handlePlanDelete() {
    const clearedIds = hasMarkedZones ? await clearMarkedZones() : [];
    await floorsService.deleteFloorplan(floor.floor_id ?? floorId);
    setState((prev) =>
      prev.status === "ready"
        ? {
            ...prev,
            floor: { ...prev.floor, floorplan_url: null, floorplan_width: null, floorplan_height: null },
            zones:
              clearedIds.length > 0
                ? prev.zones.map((z) => (clearedIds.includes(z.zone_id) ? { ...z, grid_cells: [] } : z))
                : prev.zones,
          }
        : prev,
    );
  }

  function handleFloorInfoSaved(updatedFloor) {
    setState((prev) =>
      prev.status === "ready"
        ? { ...prev, floor: { ...prev.floor, ...updatedFloor } }
        : prev,
    );
  }

  return (
    <div className={styles.page}>
      <div className={styles.topRow}>
        <Link
          to={floor.building_id ? `/panel/builders/${floor.building_id}` : -1}
          className={styles.back}
        >
          ← Volver al edificio
        </Link>

        <Button
          variant={isEditing ? "active" : "ghost"}
          onClick={() => setIsEditing((prev) => !prev)}
          aria-pressed={isEditing}
        >
          {isEditing ? (
            <>
              <MdCheck aria-hidden="true" /> Finalizar edición
            </>
          ) : (
            <>
              <MdEdit aria-hidden="true" /> Editar piso
            </>
          )}
        </Button>
      </div>

      {/* Hero editorial (estilo estadisticas.png): ficha + KPIs a la izquierda, plano protagonista a la derecha */}
      <section className={styles.heroGrid} data-editing={isEditing ? "true" : "false"}>
        <div className={styles.heroInfo}>
          <div className={styles.heroBadges}>
            <EyebrowLabel tone="lime">
              Nivel {floor.level ?? "—"} · Detalle de piso
            </EyebrowLabel>
            <span className={styles.statusPill} data-status={floorStatus}>
              {floorStatus === "alert"
                ? `${alertNodesCount} nodo(s) en alerta`
                : floorStatus === "warning"
                  ? `${warningNodesCount} nodo(s) en revisión`
                  : "Operación normal"}
            </span>
          </div>

          <h2 className={styles.title}>{title}</h2>
          <p className={styles.lead}>
            Inspecciona el plano interactivo, las zonas monitoreadas y la actividad de los nodos en tiempo real.
            {isEditing
              ? " Modo edición activo: puedes actualizar la información del piso, cambiar el plano o editar la grilla de cada zona."
              : " Pulsa «Editar piso» para modificar datos, plano o marcas de zona."}
          </p>

          <div className={styles.kpiStrip} aria-label={`Resumen de ${title}`}>
            <KpiMetric value={nodes.length} label="Nodos" tone="lime" />
            <KpiMetric value={zones.length} label="Zonas" />
            <KpiMetric value={`${markedZones.length}/${zones.length}`} label="En plano" />
            <KpiMetric
              value={alertNodesCount + warningNodesCount}
              label="Incidentes"
              tone={alertNodesCount > 0 ? "alert" : "default"}
            />
          </div>
        </div>

        <div className={styles.planStage} aria-labelledby="floor-plan-title">
          <div className={styles.planHead}>
            <div>
              <h3 id="floor-plan-title" className={styles.planTitle}>
                Plano del piso y zonas marcadas
              </h3>
              {floor.floorplan_width && floor.floorplan_height && (
                <p className={styles.dimensions}>
                  Plano HD · {floor.floorplan_width}×{floor.floorplan_height} px
                </p>
              )}
            </div>
            {isEditing && (
              <span className={styles.editTag}>
                <MdImage aria-hidden="true" /> Plano editable
              </span>
            )}
          </div>

          {!floor.floorplan_url && (
            <p className={styles.emptyNotice}>
              Este piso todavía no tiene un plano cargado.
              {isEditing
                ? " Sube una imagen .jpg HD para visualizar y marcar sus zonas."
                : " Pulsa «Editar piso» para subir un plano .jpg HD."}
            </p>
          )}

          <UploadImage
            imageUrl={floor.floorplan_url}
            alt={`Plano de ${title}`}
            label="Subir plano"
            replaceLabel="Cambiar plano"
            deleteLabel="Eliminar plano"
            hint=".jpg HD · Máx. 5 MB"
            fit="contain"
            readOnly={!isEditing}
            emptyMessage="Sin plano cargado · Activa «Editar piso» para subir uno"
            overlay={
              <FloorZonesOverlay
                floor={floor}
                zones={zones}
                nodesByZone={nodesByZone}
                activeZoneId={activeZoneId}
                showLabels
              />
            }
            onUpload={handlePlanUpload}
            onDelete={handlePlanDelete}
            confirmReplaceWarning={
              hasMarkedZones
                ? `Este piso tiene ${markedZones.length} zona(s) marcada(s). Al reemplazar el plano se borrarán las marcas actuales y te llevaremos al editor de grilla.`
                : null
            }
            confirmDeleteWarning={
              hasMarkedZones
                ? `Este piso tiene ${markedZones.length} zona(s) marcada(s). Al eliminar el plano se borrarán todas las marcas actuales.`
                : null
            }
          />

          {markedZones.length > 0 && (
            <div className={styles.legend} aria-label="Leyenda de zonas en el plano">
              {zoneVisuals
                .filter(({ zone }) => zone.grid_cells?.length > 0)
                .map(({ zone, color, severity }) => (
                  <button
                    key={zone.zone_id}
                    type="button"
                    className={styles.legendChip}
                    data-active={activeZoneId === zone.zone_id ? "true" : "false"}
                    data-severity={severity}
                    onMouseEnter={() => setActiveZoneId(zone.zone_id)}
                    onMouseLeave={() => setActiveZoneId(null)}
                    onClick={() =>
                      setActiveZoneId((prev) => (prev === zone.zone_id ? null : zone.zone_id))
                    }
                  >
                    <span
                      className={styles.legendDot}
                      style={{ backgroundColor: color.accent }}
                      aria-hidden="true"
                    />
                    {zone.name}
                  </button>
                ))}
            </div>
          )}
        </div>
      </section>

      {/* Panel de edición desplegable: solo visible cuando el usuario pulsa "Editar piso" */}
      {isEditing && (
        <section className={styles.editPanel} aria-label="Opciones de edición del piso">
          <div className={styles.editFormCol}>
            <FloorInfoForm
              floor={{ ...floor, floor_id: floor.floor_id ?? Number(floorId) }}
              onSaved={handleFloorInfoSaved}
              onCancel={() => setIsEditing(false)}
            />
          </div>

          <div className={styles.editToolsCol}>
            <EyebrowLabel tone="lime">Plano y zonas de grilla</EyebrowLabel>
            <p className={styles.editToolsHint}>
              Usa el recuadro del plano arriba para subir, reemplazar o eliminar la imagen HD, o entra directamente al editor de grilla de cualquier zona:
            </p>
            {zones.length === 0 ? (
              <p className={styles.empty}>Crea primero una zona en este piso para marcarla sobre la grilla.</p>
            ) : (
              <div className={styles.quickGridLinks}>
                {zoneVisuals.map(({ zone, color }) => (
                  <Link
                    key={zone.zone_id}
                    to={`/panel/zones/${zone.zone_id}/grid`}
                    className={styles.quickGridLink}
                    onMouseEnter={() => setActiveZoneId(zone.zone_id)}
                    onMouseLeave={() => setActiveZoneId(null)}
                  >
                    <span
                      className={styles.legendDot}
                      style={{ backgroundColor: color.accent }}
                      aria-hidden="true"
                    />
                    <MdGridOn aria-hidden="true" />
                    <span>Editar grilla: {zone.name}</span>
                  </Link>
                ))}
              </div>
            )}
          </div>
        </section>
      )}

      {/* Grid protagonista de cards de zonas (estilo estadisticas.png) */}
      <section className={styles.sectionBlock} aria-labelledby="floor-zones-title">
        <div className={styles.sectionHead}>
          <div>
            <EyebrowLabel tone="cobalt">Cobertura espacial</EyebrowLabel>
            <h3 id="floor-zones-title" className={styles.sectionTitle}>
              Zonas y nodos del piso
            </h3>
          </div>
          {nodes.length === 0 && (
            <span className={styles.emptyBadge}>No hay nodos asignados a las zonas de este piso.</span>
          )}
        </div>

        {zones.length === 0 ? (
          <div className={styles.emptyCard}>
            <p className={styles.empty}>No hay zonas registradas en este piso.</p>
          </div>
        ) : (
          <div className={styles.zonesGrid}>
            {zoneVisuals.map(({ zone, nodes: zoneNodes, severity, color }) => (
              <ZoneBox
                key={zone.zone_id}
                zone={{ ...zone, floor_id: zone.floor_id ?? floor.floor_id ?? Number(floorId) }}
                nodes={zoneNodes}
                severity={severity}
                variant="featured"
                accentColor={color.accent}
                showGridAction={isEditing}
                gridActionLabel="Editar grilla →"
                active={activeZoneId === zone.zone_id}
                onMouseEnter={() => setActiveZoneId(zone.zone_id)}
                onMouseLeave={() => setActiveZoneId(null)}
              />
            ))}
          </div>
        )}
      </section>

      {/* Historial de alertas del piso (Trazabilidad con filtros y paginación) */}
      <FloorAlertsHistory alerts={alerts} zones={zones} nodes={nodes} />
    </div>
  );
}

export default FloorDetailPage;
