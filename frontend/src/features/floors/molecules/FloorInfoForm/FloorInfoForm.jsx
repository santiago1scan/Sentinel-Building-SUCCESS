import { useState } from "react";
import { floorsService } from "../../services/floorsService";
import EyebrowLabel from "../../../../shared/ui/atoms/badges/EyebrowLabel";
import TextInput from "../../../../shared/ui/atoms/inputs/TextInput";
import Button from "../../../../shared/ui/atoms/buttons/Button";
import styles from "./FloorInfoForm.module.css";

/**
 * Molécula reutilizable para editar la información básica de un piso (nombre y nivel).
 * Reutiliza los átomos EyebrowLabel, TextInput y Button.
 */
function FloorInfoForm({ floor, onSaved, onCancel }) {
  const [name, setName] = useState(floor?.name ?? "");
  const [level, setLevel] = useState(floor?.level != null ? String(floor.level) : "1");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    const trimmedName = name.trim();
    const parsedLevel = Number.parseInt(level, 10);

    if (!trimmedName) {
      setError("El nombre del piso es obligatorio.");
      setSuccess("");
      return;
    }
    if (Number.isNaN(parsedLevel)) {
      setError("El nivel debe ser un número entero (ej. -1, 0, 1, 2).");
      setSuccess("");
      return;
    }

    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const updated = await floorsService.update(floor.floor_id, {
        name: trimmedName,
        level: parsedLevel,
      });
      setSuccess("Información del piso actualizada.");
      onSaved?.(updated);
    } catch (err) {
      setError(err?.message ?? "No pudimos actualizar la información del piso.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className={styles.form} onSubmit={handleSubmit} noValidate>
      <div className={styles.head}>
        <EyebrowLabel tone="cobalt">Información del piso</EyebrowLabel>
        <p className={styles.hint}>Actualiza el nombre visible y el número de nivel del piso.</p>
      </div>

      <div className={styles.fields}>
        <TextInput
          id={`floor-name-${floor.floor_id}`}
          label="Nombre del piso"
          value={name}
          onChange={setName}
          placeholder="Ej. Piso 2 · Laboratorios"
          maxLength={100}
          required
        />
        <TextInput
          id={`floor-level-${floor.floor_id}`}
          label="Nivel"
          type="number"
          value={level}
          onChange={setLevel}
          placeholder="1"
          required
        />
      </div>

      {error && (
        <p role="alert" className={styles.error}>
          {error}
        </p>
      )}
      {success && (
        <p role="status" className={styles.success}>
          {success}
        </p>
      )}

      <div className={styles.actions}>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel} disabled={saving}>
            Cancelar
          </Button>
        )}
        <Button variant="active" type="submit" disabled={saving}>
          {saving ? "Guardando…" : "Guardar cambios"}
        </Button>
      </div>
    </form>
  );
}

export default FloorInfoForm;
