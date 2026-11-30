import { useEffect, useState } from "react";
import { fetchBlob } from "../services/httpClient";

/**
 * Carga una imagen protegida con token de Firebase y la expone como Object URL.
 * `version` permite forzar recarga cuando se reemplaza la imagen en la misma URL.
 */
export function useAuthImage(path, version = 0) {
  const [src, setSrc] = useState(null);

  useEffect(() => {
    if (!path) {
      return undefined;
    }
    const controller = new AbortController();
    let objectUrl = null;

    fetchBlob(path, { signal: controller.signal })
      .then((blob) => {
        objectUrl = URL.createObjectURL(blob);
        setSrc(objectUrl);
      })
      .catch(() => {
        if (!controller.signal.aborted) setSrc(null);
      });

    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path, version]);

  return path ? src : null;
}
