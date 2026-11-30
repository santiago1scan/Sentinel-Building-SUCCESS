import { useRef, useState } from "react";
import { MdAddPhotoAlternate } from "react-icons/md";
import { validateJpgFile } from "../../../lib/jpgUpload";
import { useAuthImage } from "../../../hooks/useAuthImage";
import styles from "./UploadImage.module.css";

/**
 * Recuadro estético con borde de recorte punteado para subir y previsualizar imágenes .jpg (<= 5 MB).
 * Hace la validación básica en cliente y delega la subida a `onUpload(file)`.
 */
function UploadImage({
  imageUrl = null,
  alt = "Imagen",
  label = "Subir foto",
  replaceLabel = "Cambiar",
  hint = ".jpg · Máx. 5 MB",
  fit = "cover",
  overlay = null,
  onUpload,
  className = "",
}) {
  const inputRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  const src = useAuthImage(imageUrl, version);

  async function handleFileChange(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !onUpload) return;

    const validationError = validateJpgFile(file);
    if (validationError) {
      setError(validationError);
      return;
    }

    setError("");
    setUploading(true);
    try {
      await onUpload(file);
      setVersion((v) => v + 1);
    } catch (err) {
      setError(err?.message ?? "No pudimos subir la imagen.");
    } finally {
      setUploading(false);
    }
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

      <button
        type="button"
        className={styles.dropzone}
        data-has-image={src ? "true" : "false"}
        disabled={uploading}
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

      {error && (
        <p role="alert" className={styles.error}>
          {error}
        </p>
      )}
    </div>
  );
}

export default UploadImage;
