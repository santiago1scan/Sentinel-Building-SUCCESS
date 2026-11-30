export const MAX_JPG_BYTES = 5 * 1024 * 1024;

/**
 * Validación en cliente para imágenes .jpg (límite 5 MB).
 * El backend también valida magic bytes, límite de 5 MB y resolución mínima HD (1280x720) en planos.
 */
export function validateJpgFile(file) {
  if (!file) return "Selecciona una imagen .jpg.";
  const name = (file.name ?? "").trim().toLowerCase();
  if (!name.endsWith(".jpg")) {
    return "Solo se permiten archivos con extensión .jpg.";
  }
  if (file.size === 0) {
    return "El archivo está vacío.";
  }
  if (file.size > MAX_JPG_BYTES) {
    return "La imagen supera el límite máximo de 5 MB.";
  }
  return null;
}
