import { useRef, useState } from "react";
import { MdAddPhotoAlternate, MdDeleteOutline } from "react-icons/md";
import { validateJpgFile } from "../../../lib/jpgUpload";
import { useAuthImage } from "../../../hooks/useAuthImage";
import styles from "./UploadImage.module.css";

/**
 * Recuadro estético con borde de recorte punteado para subir, reemplazar y eliminar imágenes .jpg (<= 5 MB).
 * - Valida en cliente y delega a `onUpload(file)` y `onDelete()`.
 * - Muestra confirmación tras subir/eliminar (`SCRUM-141`, `SCRUM-149`).
 * - Si `confirmReplaceWarning` / `confirmDeleteWarning` se proveen (ej. plano con zonas marcadas,
 *   `SCRUM-122` / `SCRUM-150`), muestra un modal en pantalla antes de confirmar la acción.
 */
function UploadImage({
  imageUrl = null,
  alt = "Imagen",
  label = "Subir foto",
  replaceLabel = "Cambiar",
  deleteLabel = "Eliminar",
  hint = ".jpg · Máx. 5 MB",
  fit = "cover",
  overlay = null,
  onUpload,
  onDelete = null,
  confirmReplaceWarning = null,
  confirmDeleteWarning = null,
  readOnly = false,
  emptyMessage = "Sin imagen cargada",
  imageVersion = 0,
  className = "",
}) {
  const inputRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [version, setVersion] = useState(0);
  // pendingAction: null | { type: "replace", file } | { type: "delete" }
  const [pendingAction, setPendingAction] = useState(null);

  const src = useAuthImage(imageUrl, version + imageVersion);
  const busy = uploading || deleting;

  async function executeUpload(file) {
    if (!onUpload) return;
    setError("");
    setSuccess("");
    setUploading(true);
    try {
      await onUpload(file);
      setVersion((v) => v + 1);
      setSuccess("Imagen cargada correctamente.");
    } catch (err) {
      setError(err?.message ?? "No pudimos subir la imagen.");
    } finally {
      setUploading(false);
    }
  }

  async function executeDelete() {
    if (!onDelete) return;
    setError("");
    setSuccess("");
    setDeleting(true);
    try {
      await onDelete();
      setVersion((v) => v + 1);
      setSuccess("Imagen eliminada correctamente.");
    } catch (err) {
      setError(err?.message ?? "No pudimos eliminar la imagen.");
    } finally {
      setDeleting(false);
    }
  }

  async function handleFileChange(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !onUpload) return;

    const validationError = validateJpgFile(file);
    if (validationError) {
      setSuccess("");
      setError(validationError);
      return;
    }

    if (imageUrl && confirmReplaceWarning) {
      setPendingAction({ type: "replace", file });
      return;
    }
    await executeUpload(file);
  }

  function handleDeleteClick(event) {
    event.stopPropagation();
    if (!onDelete || busy) return;
    if (confirmDeleteWarning) {
      setPendingAction({ type: "delete" });
      return;
    }
    executeDelete();
  }

  async function handleConfirmModal() {
    const action = pendingAction;
    setPendingAction(null);
    if (!action) return;
    if (action.type === "replace") {
      await executeUpload(action.file);
    } else if (action.type === "delete") {
      await executeDelete();
    }
  }

  const modalWarning =
    pendingAction?.type === "replace"
      ? confirmReplaceWarning
      : pendingAction?.type === "delete"
        ? confirmDeleteWarning
        : null;

  if (readOnly) {
    return (
      <div className={`${styles.wrapper} ${className}`.trim()}>
        <div className={styles.stage}>
          {src ? (
            <div className={styles.readonlyFrame}>
              <img src={src} alt={alt} className={styles.preview} data-fit={fit} />
              {overlay}
            </div>
          ) : (
            <div className={styles.readonlyEmpty}>
              <MdAddPhotoAlternate className={styles.icon} aria-hidden="true" />
              <span className={styles.hint}>{emptyMessage}</span>
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className={`${styles.wrapper} ${className}`.trim()}>
      <input
        ref={inputRef}
        type="file"
        accept=".jpg,image/jpeg"
        className={styles.hiddenInput}
        onChange={handleFileChange}
      />

      <div className={styles.stage}>
        <button
          type="button"
          className={styles.dropzone}
          data-has-image={src ? "true" : "false"}
          disabled={busy}
          aria-label={src ? `${replaceLabel} ${alt}` : `${label} ${alt}`}
          onClick={() => inputRef.current?.click()}
        >
          {src ? (
            <>
              <img src={src} alt={alt} className={styles.preview} data-fit={fit} />
              {overlay}
              <span className={styles.overlay}>
                <MdAddPhotoAlternate aria-hidden="true" />
                {uploading ? "Subiendo…" : replaceLabel}
              </span>
            </>
          ) : (
            <>
              <MdAddPhotoAlternate className={styles.icon} aria-hidden="true" />
              <span className={styles.label}>{uploading ? "Subiendo…" : label}</span>
              {hint && <span className={styles.hint}>{hint}</span>}
            </>
          )}
        </button>

        {src && onDelete && (
          <button
            type="button"
            className={styles.deleteBtn}
            disabled={busy}
            aria-label={`${deleteLabel} ${alt}`}
            onClick={handleDeleteClick}
          >
            <MdDeleteOutline aria-hidden="true" />
            {deleting ? "Eliminando…" : deleteLabel}
          </button>
        )}
      </div>

      {success && (
        <p role="status" className={styles.success}>
          {success}
        </p>
      )}

      {error && (
        <p role="alert" className={styles.error}>
          {error}
        </p>
      )}

      {modalWarning && (
        <div className={styles.modalBackdrop} role="dialog" aria-modal="true" aria-labelledby="upload-warn-title">
          <div className={styles.modal}>
            <h4 id="upload-warn-title" className={styles.modalTitle}>
              {pendingAction.type === "replace" ? "Reemplazar plano con zonas marcadas" : "Eliminar plano con zonas marcadas"}
            </h4>
            <p className={styles.modalBody}>{modalWarning}</p>
            <div className={styles.modalActions}>
              <button
                type="button"
                className={styles.modalCancel}
                onClick={() => setPendingAction(null)}
              >
                Cancelar
              </button>
              <button
                type="button"
                className={styles.modalConfirm}
                onClick={handleConfirmModal}
              >
                Confirmar y continuar
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default UploadImage;
