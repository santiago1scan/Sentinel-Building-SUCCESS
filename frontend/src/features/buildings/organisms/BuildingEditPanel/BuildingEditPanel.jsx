import { useMemo, useState } from "react";
import { MdAdd } from "react-icons/md";
import { buildingsService } from "../../../../shared/services/buildingsService";
import { floorsService } from "../../../floors/services/floorsService";
import EyebrowLabel from "../../../../shared/ui/atoms/badges/EyebrowLabel";
import TextInput from "../../../../shared/ui/atoms/inputs/TextInput";
import Button from "../../../../shared/ui/atoms/buttons/Button";
import styles from "./BuildingEditPanel.module.css";

function suggestNextLevel(floors = []) {
  if (floors.length === 0) return 1;
  const maxLevel = Math.max(...floors.map((f) => Number(f.level ?? 0)));
  return Number.isFinite(maxLevel) ? maxLevel + 1 : 1;
}

/**
 * Organismo desplegable para editar la información de un edificio (nombre, dirección)
 * y agregar nuevos pisos sin salir de BuildingDetailPage.
 * Reutiliza los átomos EyebrowLabel, TextInput y Button.
 */
function BuildingEditPanel({ building, floors = [], onBuildingSaved, onFloorCreated, onClose }) {
  const buildingId = Number(building.building_id);
  const existingLevels = useMemo(() => new Set(floors.map((f) => Number(f.level))), [floors]);

  // Formulario 1: info del edificio
  const [name, setName] = useState(building?.name ?? "");
  const [address, setAddress] = useState(building?.address ?? "");
  const [savingInfo, setSavingInfo] = useState(false);
  const [infoError, setInfoError] = useState("");
  const [infoSuccess, setInfoSuccess] = useState("");

  // Formulario 2: agregar nuevo piso
  const [floorLevel, setFloorLevel] = useState(() => String(suggestNextLevel(floors)));
  const [floorName, setFloorName] = useState("");
  const [creatingFloor, setCreatingFloor] = useState(false);
  const [floorError, setFloorError] = useState("");
  const [floorSuccess, setFloorSuccess] = useState("");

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
      const updated = await buildingsService.update(buildingId, {
        name: trimmedName,
        address: trimmedAddress || null,
      });
      setInfoSuccess("Información del edificio actualizada.");
      onBuildingSaved?.(updated);
    } catch (err) {
      setInfoError(err?.message ?? "No pudimos actualizar la información del edificio.");
    } finally {
      setSavingInfo(false);
    }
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
        building_id: buildingId,
        level: parsedLevel,
        ...(floorName.trim() ? { name: floorName.trim() } : {}),
      };
      const created = await floorsService.create(payload);
      setFloorSuccess(`Piso «${created.name}» agregado correctamente.`);
      setFloorName("");
      setFloorLevel(String(suggestNextLevel([...floors, created])));
      onFloorCreated?.(created);
    } catch (err) {
      setFloorError(err?.message ?? "No pudimos agregar el nuevo piso.");
    } finally {
      setCreatingFloor(false);
    }
  }

  return (
    <section className={styles.panel} aria-label="Opciones de edición del edificio">
      <form className={styles.col} onSubmit={handleSaveInfo} noValidate>
        <div className={styles.colHead}>
          <EyebrowLabel tone="cobalt">Información del edificio</EyebrowLabel>
          <p className={styles.hint}>
            Actualiza nombre, dirección o usa el recuadro de la foto arriba para cambiar la imagen.
          </p>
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
          {onClose && (
            <Button variant="ghost" onClick={onClose} disabled={savingInfo}>
              Cerrar
            </Button>
          )}
          <Button variant="active" type="submit" disabled={savingInfo}>
            {savingInfo ? "Guardando…" : "Guardar edificio"}
          </Button>
        </div>
      </form>

      <form className={`${styles.col} ${styles.colRight}`} onSubmit={handleCreateFloor} noValidate>
        <div className={styles.colHead}>
          <EyebrowLabel tone="lime">Agregar nuevo piso</EyebrowLabel>
          <p className={styles.hint}>
            Define el número de nivel (-1 sótano, 0 planta baja, 1, 2…) y un nombre opcional.
          </p>
        </div>

        <div className={styles.floorFields}>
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

        <div className={styles.actions}>
          <Button variant="active" type="submit" disabled={creatingFloor}>
            <MdAdd aria-hidden="true" />
            {creatingFloor ? "Agregando…" : "Agregar piso"}
          </Button>
        </div>
      </form>
    </section>
  );
}

export default BuildingEditPanel;
