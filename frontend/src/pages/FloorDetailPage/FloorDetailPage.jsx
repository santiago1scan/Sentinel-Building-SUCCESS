import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { floorsService } from "../../features/floors/services/floorsService";
import { zonesService } from "../../shared/services/zonesService";
import { nodesService } from "../../shared/services/nodesService";
import { alertsService } from "../../shared/services/alertsService";
import { ApiError } from "../../shared/services/httpClient";
import { useAlertedNodes } from "../../features/nodes/hooks/useAlertedNodes";
import UploadImage from "../../shared/ui/molecules/UploadImage/UploadImage";
import FloorZonesOverlay from "../../features/floors/molecules/FloorZonesOverlay/FloorZonesOverlay";
import styles from "./FloorDetailPage.module.css";

const formatDate = (iso) => (iso ? new Date(iso).toLocaleString("es") : "—");

/**
 * Página dedicada de detalle de un piso (US35 / SCRUM-143..148):
 * - Plano del piso con todas sus zonas marcadas sobre la grilla (`SCRUM-144`)
 * - Listado de zonas con enlace directo al editor de grilla (`SCRUM-145`)
 * - Nodos pertenecientes al piso con navegación al detalle de nodo (`SCRUM-146`)
 * - Historial de alertas de las zonas y nodos del piso (`SCRUM-147`)
 * - Estados vacíos claros cuando faltan plano, zonas, nodos o alertas (`SCRUM-148`)
 */
function FloorDetailPage() {
  const { floorId } = useParams();
  const navigate = useNavigate();
  const { statusByNode } = useAlertedNodes();
  const [state, setState] = useState({ status: "loading" });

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
  const zoneById = new Map(zones.map((z) => [z.zone_id, z]));
  const nodeById = new Map(nodes.map((n) => [n.node_id, n]));
  const markedZones = zones.filter((z) => Array.isArray(z.grid_cells) && z.grid_cells.length > 0);
  const hasMarkedZones = markedZones.length > 0;
  const title = floor.name || `Piso ${floor.level ?? floorId}`;

  async function clearMarkedZones() {
    if (!hasMarkedZones) return [];
    await Promise.all(markedZones.map((z) => zonesService.clearGridCells(z.zone_id)));
    return markedZones.map((z) => z.zone_id);
  }

  async function handlePlanUpload(file) {
    const hadPlan = Boolean(floor.floorplan_url);
    const clearedIds = hadPlan && hasMarkedZones ? await clearMarkedZones() : [];
    const updated = await floorsService.uploadFloorplan(floor.floor_id ?? floorId, file);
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

  return (
    <div className={styles.page}>
      <div className={styles.topRow}>
        <Link
          to={floor.building_id ? `/panel/builders/${floor.building_id}` : -1}
          className={styles.back}
        >
          ← Volver al edificio
        </Link>
      </div>

      <header className={styles.header}>
        <div>
          <h2 className={styles.title}>{title}</h2>
          <p className={styles.subtitle}>
            Nivel {floor.level ?? "—"} · {zones.length} zona(s) · {nodes.length} nodo(s)
          </p>
        </div>
      </header>

      <section className={styles.card} aria-labelledby="floor-plan-title">
        <h3 id="floor-plan-title" className={styles.sectionTitle}>
          Plano del piso y zonas marcadas
        </h3>
        {!floor.floorplan_url && (
          <p className={styles.emptyNotice}>
            Este piso todavía no tiene un plano cargado. Sube una imagen .jpg HD para visualizar y marcar sus zonas.
          </p>
        )}
        <div className={styles.planWrap}>
          <UploadImage
            imageUrl={floor.floorplan_url}
            alt={`Plano de ${title}`}
            label="Subir plano"
            replaceLabel="Cambiar plano"
            deleteLabel="Eliminar plano"
            hint=".jpg HD · Máx. 5 MB"
            fit="contain"
            overlay={
              <FloorZonesOverlay floor={floor} zones={zones} nodesByZone={nodesByZone} />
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
          {floor.floorplan_width && floor.floorplan_height && (
            <p className={styles.dimensions}>
              {floor.floorplan_width}×{floor.floorplan_height} px
            </p>
          )}
        </div>
      </section>

      <section className={styles.card} aria-labelledby="floor-zones-title">
        <h3 id="floor-zones-title" className={styles.sectionTitle}>
          Zonas del piso
        </h3>
        {zones.length === 0 ? (
          <p className={styles.empty}>No hay zonas registradas en este piso.</p>
        ) : (
          <ul className={styles.list}>
            {zones.map((zone) => {
              const cellCount = zone.grid_cells?.length ?? 0;
              return (
                <li key={zone.zone_id} className={styles.listRow}>
                  <div>
                    <strong>{zone.name}</strong>
                    <span className={styles.meta}>
                      {" "}
                      · {cellCount > 0 ? `${cellCount} celda(s) marcada(s)` : "Sin marcar en plano"}
                    </span>
                  </div>
                  <Link to={`/panel/zones/${zone.zone_id}/grid`} className={styles.actionLink}>
                    Editar grilla →
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section className={styles.card} aria-labelledby="floor-nodes-title">
        <h3 id="floor-nodes-title" className={styles.sectionTitle}>
          Nodos del piso
        </h3>
        {nodes.length === 0 ? (
          <p className={styles.empty}>No hay nodos asignados a las zonas de este piso.</p>
        ) : (
          <ul className={styles.list}>
            {nodes.map((node) => {
              const zone = zoneById.get(node.zone_id);
              const alertState = statusByNode[node.node_id];
              return (
                <li key={node.node_id} className={styles.listRow}>
                  <div>
                    <strong>{node.name || node.code}</strong>
                    <span className={styles.meta}>
                      {" "}
                      ({node.code}) · {zone?.name ?? `Zona #${node.zone_id}`}
                    </span>
                    {alertState && (
                      <span className={styles.alertPill} data-tone={alertState}>
                        {alertState === "alert" ? "Alerta activa" : "Aviso"}
                      </span>
                    )}
                  </div>
                  <Link to={`/panel/nodes/${node.node_id}`} className={styles.actionLink}>
                    Ver nodo →
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section className={styles.card} aria-labelledby="floor-alerts-title">
        <h3 id="floor-alerts-title" className={styles.sectionTitle}>
          Historial de alertas del piso
        </h3>
        {alerts.length === 0 ? (
          <p className={styles.empty}>Sin alertas registradas para este piso.</p>
        ) : (
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Fecha</th>
                  <th>Nodo</th>
                  <th>Zona</th>
                  <th>Código</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                {alerts.map((alert) => {
                  const node = nodeById.get(alert.node_id);
                  const zone = zoneById.get(alert.zone_id ?? node?.zone_id);
                  return (
                    <tr key={alert.alert_id ?? `${alert.node_id}-${alert.generated_at}`}>
                      <td>{formatDate(alert.started_at ?? alert.generated_at)}</td>
                      <td>
                        {node ? (
                          <Link to={`/panel/nodes/${node.node_id}`} className={styles.inlineLink}>
                            {node.code}
                          </Link>
                        ) : (
                          `Nodo #${alert.node_id}`
                        )}
                      </td>
                      <td>{zone?.name ?? "—"}</td>
                      <td>{alert.alert_code}</td>
                      <td>{alert.ended_at ? "Cerrada" : alert.handled_by_user_id ? "Atendida" : "Activa"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

export default FloorDetailPage;
