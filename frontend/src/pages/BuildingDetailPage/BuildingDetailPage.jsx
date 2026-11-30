import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router";
import { MdAddAPhoto } from "react-icons/md";
import { buildingsService } from "../../shared/services/buildingsService";
import { zonesService } from "../../shared/services/zonesService";
import { floorsService } from "../../features/floors/services/floorsService";
import { nodesService } from "../../shared/services/nodesService";
import { ApiError } from "../../shared/services/httpClient";
import { validateJpgFile } from "../../shared/lib/jpgUpload";
import { useAuthImage } from "../../shared/hooks/useAuthImage";
import { useAlertedNodes } from "../../features/nodes/hooks/useAlertedNodes";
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
  const [photoVersion, setPhotoVersion] = useState(0);
  const [uploadingPhoto, setUploadingPhoto] = useState(false);
  const [photoError, setPhotoError] = useState("");
  const fileInputRef = useRef(null);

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

  const photoUrl = state.status === "ready" ? state.building.photo_url : null;
  const photoSrc = useAuthImage(photoUrl, photoVersion);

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

  async function handlePhotoSelected(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    const validationError = validateJpgFile(file);
    if (validationError) {
      setPhotoError(validationError);
      return;
    }

    setPhotoError("");
    setUploadingPhoto(true);
    try {
      const updated = await buildingsService.uploadPhoto(building.building_id ?? buildingId, file);
      setState((prev) => (prev.status === "ready" ? { ...prev, building: updated } : prev));
      setPhotoVersion((v) => v + 1);
    } catch (err) {
      setPhotoError(err?.message ?? "No pudimos subir la foto del edificio.");
    } finally {
      setUploadingPhoto(false);
    }
  }

  function handleFloorUpdated(updatedFloor) {
    setState((prev) =>
      prev.status === "ready"
        ? {
            ...prev,
            floors: prev.floors.map((f) =>
              f.floor_id === updatedFloor.floor_id ? updatedFloor : f,
            ),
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
        <div className={styles.headerInfo}>
          <h2 className={styles.name}>{building.name}</h2>
          <p className={styles.id}>ID: {building.building_id ?? buildingId}</p>
          <p className={styles.address}>{building.address || "Sin dirección"}</p>
        </div>

        <div className={styles.photoBox}>
          {photoSrc && (
            <img
              src={photoSrc}
              alt={`Foto de ${building.name}`}
              className={styles.photoPreview}
            />
          )}
          <input
            ref={fileInputRef}
            type="file"
            accept=".jpg,image/jpeg"
            className={styles.hiddenInput}
            onChange={handlePhotoSelected}
          />
          <button
            type="button"
            className={styles.photoBtn}
            disabled={uploadingPhoto}
            onClick={() => fileInputRef.current?.click()}
          >
            <MdAddAPhoto aria-hidden="true" />
            {uploadingPhoto
              ? "Subiendo…"
              : building.photo_url
                ? "Cambiar foto"
                : "Agregar foto"}
          </button>
        </div>
      </header>

      {photoError && (
        <p role="alert" className={styles.error}>
          {photoError}
        </p>
      )}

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
