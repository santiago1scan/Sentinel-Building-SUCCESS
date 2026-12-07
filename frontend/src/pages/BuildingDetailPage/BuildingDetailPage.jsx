import { useEffect, useState } from "react";
import { useParams } from "react-router";
import { buildingsService } from "../../shared/services/buildingsService";
import { zonesService } from "../../shared/services/zonesService";
import { floorsService } from "../../features/floors/services/floorsService";
import { nodesService } from "../../shared/services/nodesService";
import { ApiError } from "../../shared/services/httpClient";
import { useAlertedNodes } from "../../features/nodes/hooks/useAlertedNodes";
import EyebrowLabel from "../../shared/ui/atoms/badges/EyebrowLabel";
import KpiMetric from "../../shared/ui/atoms/metrics/KpiMetric";
import UploadImage from "../../shared/ui/molecules/UploadImage/UploadImage";
import PendingRegistrations from "../../features/buildings/organisms/PendingRegistrations/PendingRegistrations";
import FloorsGrid from "../../features/floors/organisms/FloorsGrid/FloorsGrid";
import styles from "./BuildingDetailPage.module.css";

/**
 * Visualiza un edificio: nombre, dirección, foto del edificio y sus pisos con sus zonas en una grilla.
 * Un nodo con alerta abierta se muestra en rojo (o en ámbar si solo tiene avisos técnicos), en vivo.
 */
function BuildingDetailPage() {
  const { buildingId } = useParams();
  const { statusByNode } = useAlertedNodes();
  const [state, setState] = useState({ status: "loading" });
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    Promise.all([
      buildingsService.getById(buildingId),
      floorsService.listByBuilding(buildingId),
      zonesService.listByBuilding(buildingId),
      nodesService.list(),
    ])
      .then(([building, floors, zones, nodes]) => {
        if (active) setState({ status: "ready", building, floors, zones, nodes });
      })
      .catch((error) => {
        if (active) {
          const notFound = error instanceof ApiError && error.status === 404;
          setState({ status: notFound ? "notfound" : "error" });
        }
      });
    return () => {
      active = false;
    };
  }, [buildingId, reloadKey]);

  if (state.status === "loading") {
    return <p role="status">Cargando edificio…</p>;
  }

  if (state.status === "notfound") {
    return <p role="alert" className={styles.error}>No encontramos este edificio.</p>;
  }

  if (state.status === "error") {
    return <p role="alert" className={styles.error}>No pudimos cargar el edificio. Intenta de nuevo.</p>;
  }

  const { building, floors, zones, nodes } = state;

  async function handlePhotoUpload(file) {
    const updated = await buildingsService.uploadPhoto(building.building_id ?? buildingId, file);
    setState((prev) => (prev.status === "ready" ? { ...prev, building: updated } : prev));
  }

  async function handlePhotoDelete() {
    await buildingsService.deletePhoto(building.building_id ?? buildingId);
    setState((prev) =>
      prev.status === "ready"
        ? { ...prev, building: { ...prev.building, photo_url: null } }
        : prev,
    );
  }

  function handleFloorUpdated(updatedFloor, clearedZoneIds = []) {
    setState((prev) =>
      prev.status === "ready"
        ? {
            ...prev,
            floors: prev.floors.map((f) =>
              f.floor_id === updatedFloor.floor_id ? updatedFloor : f,
            ),
            zones:
              clearedZoneIds.length > 0
                ? prev.zones.map((z) =>
                    clearedZoneIds.includes(z.zone_id) ? { ...z, grid_cells: [] } : z,
                  )
                : prev.zones,
          }
        : prev,
    );
  }

  // Nodos agrupados por zona: cada zona muestra los suyos.
  const zoneIds = new Set(zones.map((z) => z.zone_id));
  const nodesByZone = {};
  let buildingNodesCount = 0;
  let alertedNodesCount = 0;
  for (const node of nodes) {
    const alertStatus = statusByNode[node.node_id] ?? null;
    (nodesByZone[node.zone_id] ??= []).push({ ...node, alertStatus });
    if (zoneIds.has(node.zone_id)) {
      buildingNodesCount += 1;
      if (alertStatus === "alert" || alertStatus === "warning") alertedNodesCount += 1;
    }
  }

  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <UploadImage
          className={styles.photoBox}
          imageUrl={building.photo_url}
          alt={`Foto de ${building.name}`}
          label="Subir foto"
          replaceLabel="Cambiar foto"
          hint=".jpg · Máx. 5 MB"
          fit="cover"
          onUpload={handlePhotoUpload}
          onDelete={handlePhotoDelete}
        />

        <div className={styles.headerInfo}>
          <EyebrowLabel>Edificio monitoreado · ID {building.building_id ?? buildingId}</EyebrowLabel>
          <h2 className={styles.name}>{building.name}</h2>
          <p className={styles.address}>{building.address || "Sin dirección"}</p>

          <div className={styles.kpis}>
            <KpiMetric value={String(floors.length)} label="Pisos" tone="cobalt" />
            <KpiMetric value={String(zones.length)} label="Zonas" tone="default" />
            <KpiMetric value={String(buildingNodesCount)} label="Nodos" tone="lime" />
            <KpiMetric
              value={String(alertedNodesCount)}
              label="Con alerta"
              tone={alertedNodesCount > 0 ? "alert" : "default"}
            />
          </div>
        </div>
      </header>

      <PendingRegistrations zones={zones} onApproved={() => setReloadKey((k) => k + 1)} />

      <section className={styles.floorsWrap} aria-labelledby="building-floors-heading">
        <div className={styles.floorsHead}>
          <div>
            <EyebrowLabel tone="cobalt">Distribución estructural</EyebrowLabel>
            <h3 id="building-floors-heading" className={styles.floorsTitle}>
              Pisos, planos y zonas de monitoreo
            </h3>
          </div>
          <span className={styles.floorsMeta}>
            {floors.length} piso(s) · {zones.length} zona(s)
          </span>
        </div>

        <FloorsGrid
          floors={floors}
          zones={zones}
          nodesByZone={nodesByZone}
          onFloorUpdated={handleFloorUpdated}
        />
      </section>
    </div>
  );
}

export default BuildingDetailPage;
