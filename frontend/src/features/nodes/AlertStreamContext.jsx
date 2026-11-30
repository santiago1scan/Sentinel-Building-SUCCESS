import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { alertsService } from "../../shared/services/alertsService";
import { applyAlert, isVisible } from "./alertState";

const RETRY_MS = 5000;

const AlertStreamContext = createContext(null);

/**
 * Hook interno que mantiene una conexión SSE a /alerts/stream con reconexión automática.
 * Usado por AlertStreamProvider (una sola conexión para todo el panel) y como respaldo
 * cuando un componente se prueba aislado fuera del provider.
 */
export function useAlertStreamConnection(enabled = true) {
  const [alerts, setAlerts] = useState({});
  const [ready, setReady] = useState(false);
  const [streamDown, setStreamDown] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!enabled) return undefined;

    let active = true;
    let stopStream = () => {};
    let retryTimer = null;

    function connect() {
      let isReady = false;
      const batch = {};

      stopStream();
      stopStream = alertsService.subscribeToAlerts({
        onAlert: (alert) => {
          if (!active) return;
          if (!isReady) {
            if (isVisible(alert)) batch[alert.alert_id] = alert;
            else delete batch[alert.alert_id];
            return;
          }
          setStreamDown(false);
          setAlerts((prev) => applyAlert(prev, alert));
          setVersion((v) => v + 1);
        },
        onReady: () => {
          if (!active) return;
          isReady = true;
          setAlerts({ ...batch });
          setReady(true);
          setStreamDown(false);
          setVersion((v) => v + 1);
        },
        onError: () => {
          if (!active) return;
          setStreamDown(true);
          stopStream();
          clearTimeout(retryTimer);
          retryTimer = setTimeout(() => {
            if (active) connect();
          }, RETRY_MS);
        },
      });
    }

    connect();

    return () => {
      active = false;
      stopStream();
      clearTimeout(retryTimer);
    };
  }, [enabled]);

  const applyUpdate = useCallback((alert) => {
    setAlerts((prev) => applyAlert(prev, alert));
    setVersion((v) => v + 1);
  }, []);

  return useMemo(
    () => ({ alerts, ready, streamDown, version, applyUpdate }),
    [alerts, ready, streamDown, version, applyUpdate],
  );
}

/** Provider único del stream de alertas para todo el panel autenticado. */
export function AlertStreamProvider({ children }) {
  const value = useAlertStreamConnection(true);
  return <AlertStreamContext.Provider value={value}>{children}</AlertStreamContext.Provider>;
}

export function useAlertStreamContext() {
  return useContext(AlertStreamContext);
}
