import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { MdAdd, MdArrowOutward, MdEdit, MdInfoOutline, MdLayers } from "react-icons/md";
import { buildingsService } from "../../shared/services/buildingsService";
import { floorsService } from "../../features/floors/services/floorsService";
import { zonesService } from "../../shared/services/zonesService";
import { ApiError } from "../../shared/services/httpClient";
import EyebrowLabel from "../../shared/ui/atoms/badges/EyebrowLabel";
import KpiMetric from "../../shared/ui/atoms/metrics/KpiMetric";
import TextInput from "../../shared/ui/atoms/inputs/TextInput";
import Button from "../../shared/ui/atoms/buttons/Button";
import UploadImage from "../../shared/ui/molecules/UploadImage/UploadImage";
import styles from "./BuildingEditPage.module.css";

const SECTIONS = [
  { id: "info", label: "Información", icon: MdInfoOutline },
  { id: "floors", label: "Pisos", icon: MdLayers },
];

function suggestNextLevel(floors = []) {
  if (floors.length === 0) return 1;
  const maxLevel = Math.max(...floors.map((f) => Number(f.level ?? 0)));
  return Number.isFinite(maxLevel) ? maxLevel + 1 : 1;
}

/**
 * Página dedicada de edición de un edificio (/panel/builders/:buildingId/edit):
 * Organizada en 3 vistas editoriales (estilo estadisticas.png):
 * 1. Información (nombre, dirección y resumen estructural)
 * 2. Foto del edificio (subir, reemplazar o eliminar imagen .jpg)
 * 3. Pisos (agregar nuevos pisos y navegar directo a cada piso o a su edición)
 */
function BuildingEditPage() {
  const { buildingId } = useParams();
  const navigate = useNavigate();
  const [state, setState] = useState({ status: "loading" });
  const [activeTab, setActiveTab] = useState("info");

  // Vista 1: información del edificio
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [savingInfo, setSavingInfo] = useState(false);
  const [infoError, setInfoError] = useState("");
  const [infoSuccess, setInfoSuccess] = useState("");

  // Vista 3: agregar nuevo piso
  const [floorLevel, setFloorLevel] = useState("1");
  const [floorName, setFloorName] = useState("");
  const [creatingFloor, setCreatingFloor] = useState(false);
  const [floorError, setFloorError] = useState("");
  const [floorSuccess, setFloorSuccess] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([
      buildingsService.getById(buildingId),
      floorsService.listByBuilding(buildingId),
      zonesService.listByBuilding(buildingId),
    ])
      .then(([building, floors, zones]) => {
        if (!active) return;
        const sortedFloors = [...(floors ?? [])].sort((a, b) => Number(a.level) - Number(b.level));
        setState({ status: "ready", building, floors: sortedFloors, zones: zones ?? [] });
        setName(building.name ?? "");
        setAddress(building.address ?? "");
        setFloorLevel(String(suggestNextLevel(sortedFloors)));
      })
      .catch((error) => {
        if (!active) return;
        const notFound = error instanceof ApiError && error.status === 404;
        setState({ status: notFound ? "notfound" : "error" });
      });
    return () => {
      active = false;
    };
  }, [buildingId]);

  const existingLevels = useMemo(() => {
    if (state.status !== "ready") return new Set();
    return new Set(state.floors.map((f) => Number(f.level)));
  }, [state]);

  if (state.status === "loading") {
    return <p role="status">Cargando configuración del edificio…</p>;
  }
  if (state.status === "notfound") {
    return (
      <p role="alert" className={styles.error}>
        No encontramos este edificio.
      </p>
    );
  }
  if (state.status === "error") {
    return (
      <p role="alert" className={styles.error}>
        No pudimos cargar el edificio para editarlo. Intenta de nuevo.
      </p>
    );
  }

  const { building, floors, zones } = state;
  const resolvedBuildingId = building.building_id ?? Number(buildingId);

  async function handleSaveInfo(event) {
    event.preventDefault();
    const trimmedName = name.trim();
    const trimmedAddress = address.trim();
    if (!trimmedName) {
      setInfoError("El nombre del edificio es obligatorio.");
      setInfoSuccess("");
      return;
    }

    setSavingInfo(true);
    setInfoError("");
    setInfoSuccess("");
    try {
      const updated = await buildingsService.update(resolvedBuildingId, {
        name: trimmedName,
        address: trimmedAddress || null,
      });
      setState((prev) =>
        prev.status === "ready"
          ? { ...prev, building: { ...prev.building, ...updated } }
          : prev,
      );
      setInfoSuccess("Información del edificio actualizada.");
    } catch (err) {
      setInfoError(err?.message ?? "No pudimos actualizar la información del edificio.");
    } finally {
      setSavingInfo(false);
    }
  }

  async function handlePhotoUpload(file) {
    const updated = await buildingsService.uploadPhoto(resolvedBuildingId, file);
    setState((prev) => (prev.status === "ready" ? { ...prev, building: updated } : prev));
  }

  async function handlePhotoDelete() {
    await buildingsService.deletePhoto(resolvedBuildingId);
    setState((prev) =>
      prev.status === "ready"
        ? { ...prev, building: { ...prev.building, photo_url: null } }
        : prev,
    );
  }

  async function handleCreateFloor(event) {
    event.preventDefault();
    const parsedLevel = Number.parseInt(floorLevel, 10);
    if (Number.isNaN(parsedLevel)) {
      setFloorError("El nivel debe ser un número entero (ej. -1, 0, 1, 2).");
      setFloorSuccess("");
      return;
    }
    if (existingLevels.has(parsedLevel)) {
      setFloorError(`Ya existe un piso con el nivel ${parsedLevel} en este edificio.`);
      setFloorSuccess("");
      return;
    }

    setCreatingFloor(true);
    setFloorError("");
    setFloorSuccess("");
    try {
      const payload = {
        building_id: resolvedBuildingId,
        level: parsedLevel,
        ...(floorName.trim() ? { name: floorName.trim() } : {}),
      };
      const created = await floorsService.create(payload);
      const nextFloors = [...floors, created].sort((a, b) => Number(a.level) - Number(b.level));
      setState((prev) => (prev.status === "ready" ? { ...prev, floors: nextFloors } : prev));
      setFloorName("");
      setFloorLevel(String(suggestNextLevel(nextFloors)));
      setFloorSuccess(`Piso «${created.name}» agregado correctamente.`);
    } catch (err) {
      setFloorError(err?.message ?? "No pudimos agregar el nuevo piso.");
    } finally {
      setCreatingFloor(false);
    }
  }

  return (
    <div className={styles.page}>
      <div className={styles.topRow}>
        <div className={styles.breadcrumbs}>
          <Link to={`/panel/builders/${resolvedBuildingId}`} className={styles.back}>
            ← Volver a {building.name}
          </Link>
          <Link to="/edificios" className={styles.crumbLink}>
            Todos los edificios
          </Link>
        </div>
      </div>

      {/* Cabecera editorial (estilo estadisticas.png) + cápsula de vistas */}
      <header className={styles.hero}>
        <div className={styles.heroLeft}>
          <EyebrowLabel tone="lime">
            Edición de edificio · ID {resolvedBuildingId}
          </EyebrowLabel>
          <h2 className={styles.title}>
            Configurar <span className={styles.highlight}>{building.name}</span>
          </h2>
          <p className={styles.subtitle}>
            Actualiza los datos principales del edificio, su fotografía institucional o administra y agrega nuevos pisos.
          </p>
        </div>

        <div className={styles.heroKpis}>
          <KpiMetric value={floors.length} label="Pisos" tone="lime" />
          <KpiMetric value={zones.length} label="Zonas" tone="cobalt" />
        </div>

        <nav className={styles.tabCapsule} role="tablist" aria-label="Secciones de edición del edificio">
          {SECTIONS.map(({ id, label, icon: Icon }) => {
            const selected = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={selected}
                className={`${styles.tabPill} ${selected ? styles.tabPillActive : ""}`}
                onClick={() => setActiveTab(id)}
              >
                <Icon aria-hidden="true" />
                <span>{label}</span>
              </button>
            );
          })}
        </nav>
      </header>

      {/* VISTA 1: Información del edificio */}
      {activeTab === "info" && (
        <section className={styles.sectionGrid} role="tabpanel" aria-label="Información del edificio">
          <form className={styles.panelCard} onSubmit={handleSaveInfo} noValidate>
            <div>
              <EyebrowLabel tone="cobalt">Datos generales</EyebrowLabel>
              <h3 className={styles.cardTitle}>Información del edificio</h3>
              <p className={styles.hint}>Modifica el nombre visible y la dirección del edificio monitoreado.</p>
            </div>

            <div className={styles.fields}>
              <TextInput
                id="edit-building-name"
                label="Nombre del edificio"
                value={name}
                onChange={setName}
                placeholder="Ej. Torre Central"
                maxLength={120}
                required
              />
              <TextInput
                id="edit-building-address"
                label="Dirección"
                value={address}
                onChange={setAddress}
                placeholder="Ej. Calle 5 # 10-20"
                maxLength={200}
              />
            </div>

            {infoError && (
              <p role="alert" className={styles.error}>
                {infoError}
              </p>
            )}
            {infoSuccess && (
              <p role="status" className={styles.success}>
                {infoSuccess}
              </p>
            )}

            <div className={styles.actions}>
              <Button
                variant="ghost"
                onClick={() => navigate(`/panel/builders/${resolvedBuildingId}`)}
                disabled={savingInfo}
              >
                Cancelar
              </Button>
              <Button variant="active" type="submit" disabled={savingInfo}>
                {savingInfo ? "Guardando…" : "Guardar edificio"}
              </Button>
            </div>
          </form>

          <aside className={styles.summaryCard}>
            <div>
              <EyebrowLabel tone="lime">Identidad visual</EyebrowLabel>
              <h3 className={styles.cardTitle}>Fotografía del edificio</h3>
              <p className={styles.hint}>
                Sube, reemplaza o elimina la imagen principal en formato .jpg (máx. 5 MB).
              </p>
            </div>
            <UploadImage
              imageUrl={building.photo_url}
              alt={`Foto de ${building.name}`}
              label="Subir foto"
              replaceLabel="Cambiar foto"
              deleteLabel="Eliminar foto"
              hint=".jpg · Máx. 5 MB"
              fit="cover"
              onUpload={handlePhotoUpload}
              onDelete={handlePhotoDelete}
            />
          </aside>
        </section>
      )}

      {/* VISTA 2: Pisos */}
      {activeTab === "floors" && (
        <section className={styles.floorsView} role="tabpanel" aria-label="Pisos del edificio">
          <form className={styles.panelCard} onSubmit={handleCreateFloor} noValidate>
            <div>
              <EyebrowLabel tone="lime">Estructura vertical</EyebrowLabel>
              <h3 className={styles.cardTitle}>Agregar nuevo piso</h3>
              <p className={styles.hint}>
                Define el nivel (-1 sótano, 0 planta baja, 1, 2…) y opcionalmente un nombre descriptivo.
              </p>
            </div>

            <div className={styles.floorFormRow}>
              <TextInput
                id="new-floor-level"
                label="Nivel"
                type="number"
                value={floorLevel}
                onChange={setFloorLevel}
                placeholder="2"
                required
              />
              <TextInput
                id="new-floor-name"
                label="Nombre del piso (opcional)"
                value={floorName}
                onChange={setFloorName}
                placeholder="Ej. Piso 3 · Laboratorios"
                maxLength={100}
              />
              <Button variant="active" type="submit" disabled={creatingFloor}>
                <MdAdd aria-hidden="true" />
                {creatingFloor ? "Agregando…" : "Agregar piso"}
              </Button>
            </div>

            {floorError && (
              <p role="alert" className={styles.error}>
                {floorError}
              </p>
            )}
            {floorSuccess && (
              <p role="status" className={styles.success}>
                {floorSuccess}
              </p>
            )}
          </form>

          <div className={styles.floorsGrid}>
            {floors.map((floor) => {
              const floorZones = zones.filter((z) => z.floor_id === floor.floor_id);
              return (
                <article key={floor.floor_id} className={styles.floorItem}>
                  <div className={styles.floorItemHead}>
                    <span className={styles.levelBadge}>Nivel {floor.level}</span>
                    <span className={styles.zoneCount}>{floorZones.length} zona(s)</span>
                  </div>
                  <h4 className={styles.floorItemTitle}>{floor.name || `Piso ${floor.level}`}</h4>
                  <p className={styles.hint}>
                    {floor.floorplan_url ? "Plano HD cargado" : "Sin plano HD"}
                  </p>
                  <div className={styles.floorItemActions}>
                    <Link to={`/panel/floors/${floor.floor_id}`} className={styles.itemLink}>
                      Ver piso <MdArrowOutward aria-hidden="true" />
                    </Link>
                    <Link to={`/panel/floors/${floor.floor_id}/edit`} className={styles.itemEditLink}>
                      <MdEdit aria-hidden="true" /> Editar piso
                    </Link>
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}

export default BuildingEditPage;
