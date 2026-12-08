import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { MdApartment, MdEdit } from "react-icons/md";
import { floorsService } from "../../features/floors/services/floorsService";
import { buildingsService } from "../../shared/services/buildingsService";
import { nodesService } from "../../shared/services/nodesService";
import { alertsService } from "../../shared/services/alertsService";
import { ApiError } from "../../shared/services/httpClient";
import { useAuthImage } from "../../shared/hooks/useAuthImage";
import { useAlertedNodes } from "../../features/nodes/hooks/useAlertedNodes";
import { getZoneColor } from "../../features/floors/zonePalette";
import EyebrowLabel from "../../shared/ui/atoms/badges/EyebrowLabel";
import KpiMetric from "../../shared/ui/atoms/metrics/KpiMetric";
import UploadImage from "../../shared/ui/molecules/UploadImage/UploadImage";
import FloorZonesOverlay from "../../features/floors/molecules/FloorZonesOverlay/FloorZonesOverlay";
import ZoneBox from "../../features/floors/molecules/ZoneBox/ZoneBox";
import FloorAlertsHistory from "../../features/floors/organisms/FloorAlertsHistory/FloorAlertsHistory";
import styles from "./FloorDetailPage.module.css";

function getZoneSeverity(zoneNodes = []) {
  if (zoneNodes.some((n) => n.alertStatus === "alert")) return "alert";
  if (zoneNodes.some((n) => n.alertStatus === "warning")) return "warning";
  return "none";
}

/**
 * Página dedicada de monitoreo de un piso (/panel/floors/:floorId):
 * - Hero editorial (foto del edificio + KPIs + plano HD interactivo).
 * - Cards destacados de zonas sincronizados por color con el plano.
 * - Trazabilidad con búsqueda, rango de fechas, orden por columna y paginación.
 * - Acceso limpio a la página dedicada de edición (/panel/floors/:floorId/edit).
 */
function FloorDetailPage() {
  const { floorId } = useParams();
  const { statusByNode } = useAlertedNodes();
  const [state, setState] = useState({ status: "loading" });
  const [activeZoneId, setActiveZoneId] = useState(null);
  const [imageVersion, setImageVersion] = useState(0);

  useEffect(() => {
    let active = true;

    async function loadFloor({ silent = false } = {}) {
      try {
        const [mapData, allNodes, allAlerts] = await Promise.all([
          floorsService.getMap(floorId),
          nodesService.list(),
          alertsService.list({ limit: 200 }),
        ]);
        if (!active) return;
        const floor = mapData.floor ?? mapData;
        const building = floor.building_id
          ? await buildingsService.getById(floor.building_id).catch(() => null)
          : null;
        if (!active) return;
        const zones = mapData.zones ?? [];
        const zoneIds = new Set(zones.map((z) => z.zone_id));
        const nodes = (allNodes ?? []).filter((n) => zoneIds.has(n.zone_id));
        const nodeIds = new Set(nodes.map((n) => n.node_id));
        const alerts = (allAlerts ?? []).filter(
          (a) => nodeIds.has(a.node_id) || zoneIds.has(a.zone_id),
        );
        setState({ status: "ready", floor, building, zones, nodes, alerts });
        if (silent) setImageVersion((v) => v + 1);
      } catch (error) {
        if (!active || silent) return;
        const notFound = error instanceof ApiError && error.status === 404;
        setState({ status: notFound ? "notfound" : "error" });
      }
    }

    loadFloor();

    function handleFocus() {
      loadFloor({ silent: true });
    }
    function handleVisibility() {
      if (document.visibilityState === "visible") loadFloor({ silent: true });
    }
    window.addEventListener("focus", handleFocus);
    document.addEventListener("visibilitychange", handleVisibility);

    return () => {
      active = false;
      window.removeEventListener("focus", handleFocus);
      document.removeEventListener("visibilitychange", handleVisibility);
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

  const buildingPhotoUrl = state.status === "ready" ? state.building?.photo_url ?? null : null;
  const buildingPhotoSrc = useAuthImage(buildingPhotoUrl);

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

  const { floor, building, zones, nodes, alerts } = state;
  const resolvedFloorId = floor.floor_id ?? Number(floorId);
  const markedZones = zones.filter((z) => Array.isArray(z.grid_cells) && z.grid_cells.length > 0);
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

  return (
    <div className={styles.page}>
      <div className={styles.topRow}>
        <Link
          to={floor.building_id ? `/panel/builders/${floor.building_id}` : -1}
          className={styles.back}
        >
          ← Volver al edificio
        </Link>

        <Link to={`/panel/floors/${resolvedFloorId}/edit`} className={styles.editLink}>
          <MdEdit aria-hidden="true" />
          Editar piso
        </Link>
      </div>

      {/* Hero editorial: ficha + foto del edificio + KPIs a la izquierda, plano protagonista a la derecha */}
      <section className={styles.heroGrid}>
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

          <Link
            to={floor.building_id ? `/panel/builders/${floor.building_id}` : "/edificios"}
            className={styles.buildingCard}
            aria-label={building?.name ? `Ir al edificio ${building.name}` : "Edificio del piso"}
          >
            {buildingPhotoSrc ? (
              <img
                src={buildingPhotoSrc}
                alt={building?.name ? `Foto de ${building.name}` : "Foto del edificio"}
                className={styles.buildingPhoto}
              />
            ) : (
              <div className={styles.buildingFallback}>
                <MdApartment aria-hidden="true" />
              </div>
            )}
            <div className={styles.buildingOverlay}>
              <span className={styles.buildingEyebrow}>Edificio</span>
              <strong className={styles.buildingName}>
                {building?.name ?? `Edificio #${floor.building_id ?? "—"}`}
              </strong>
              {building?.address && (
                <span className={styles.buildingAddress}>{building.address}</span>
              )}
            </div>
          </Link>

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
          </div>

          {!floor.floorplan_url && (
            <p className={styles.emptyNotice}>
              Este piso todavía no tiene un plano cargado. Pulsa «Editar piso» para subir un plano .jpg HD.
            </p>
          )}

          <UploadImage
            imageUrl={floor.floorplan_url}
            imageVersion={imageVersion}
            alt={`Plano de ${title}`}
            fit="contain"
            readOnly
            emptyMessage="Sin plano cargado · Pulsa «Editar piso» para subir uno"
            overlay={
              <FloorZonesOverlay
                floor={floor}
                zones={zones}
                nodesByZone={nodesByZone}
                activeZoneId={activeZoneId}
                showLabels
              />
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

      {/* Grid protagonista de cards de zonas */}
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
                zone={{ ...zone, floor_id: zone.floor_id ?? resolvedFloorId }}
                nodes={zoneNodes}
                severity={severity}
                variant="featured"
                accentColor={color.accent}
                showGridAction={false}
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
