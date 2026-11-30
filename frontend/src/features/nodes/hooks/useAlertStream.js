import { useAlertStreamConnection, useAlertStreamContext } from "../AlertStreamContext";

/**
 * Alertas visibles de todos los nodos, en vivo desde el stream de escucha.
 * Si el componente vive dentro de AlertStreamProvider (PanelLayout), reutiliza la única conexión SSE
 * compartida; si se renderiza aislado (p. ej. en tests unitarios), abre su propia conexión.
 */
export function useAlertStream() {
  const shared = useAlertStreamContext();
  const standalone = useAlertStreamConnection(!shared);
  return shared ?? standalone;
}
