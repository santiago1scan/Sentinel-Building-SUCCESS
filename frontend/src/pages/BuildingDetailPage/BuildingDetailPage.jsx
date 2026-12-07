import { useEffect, useState } from "react";
import { useParams } from "react-router";
import { buildingsService } from "../../shared/services/buildingsService";
import { zonesService } from "../../shared/services/zonesService";
import { floorsService } from "../../features/floors/services/floorsService";
import { nodesService } from "../../shared/services/nodesService";
import { ApiError } from "../../shared/services/httpClient";
import { useAlertedNodes } from "../../features/nodes/hooks/useAlertedNodes";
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
  const nodesByZone = {};
  for (const node of nodes) {
    (nodesByZone[node.zone_id] ??= []).push({ ...node, alertStatus: statusByNode[node.node_id] ?? null });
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
          <h2 className={styles.name}>{building.name}</h2>
          <p className={styles.id}>ID: {building.building_id ?? buildingId}</p>
          <p className={styles.address}>{building.address || "Sin dirección"}</p>
        </div>
      </header>

      <PendingRegistrations zones={zones} onApproved={() => setReloadKey((k) => k + 1)} />

      <FloorsGrid
        floors={floors}
        zones={zones}
        nodesByZone={nodesByZone}
        onFloorUpdated={handleFloorUpdated}
      />
    </div>
  );
}

export default BuildingDetailPage;
