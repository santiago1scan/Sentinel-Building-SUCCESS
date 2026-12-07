import { useEffect, useMemo, useState } from "react";
import { buildingsService } from "../../../shared/services/buildingsService";
import { nodesService } from "../../../shared/services/nodesService";
import { useAlertStream } from "../../nodes/hooks/useAlertStream";

/**
 * Consolida los indicadores operativos en vivo para la vista principal de administradores (/panel),
 * reutilizando los servicios existentes sin requerir endpoints nuevos.
 */
export function useAdminOverview() {
  const { alerts, ready: streamReady, streamDown } = useAlertStream();
  const [counts, setCounts] = useState({
    loading: true,
    buildings: 0,
    nodes: 0,
  });

  useEffect(() => {
    let active = true;
    Promise.all([
      buildingsService.list().catch(() => []),
      nodesService.list().catch(() => []),
    ]).then(([buildings, nodes]) => {
      if (!active) return;
      setCounts({
        loading: false,
        buildings: Array.isArray(buildings) ? buildings.length : 0,
        nodes: Array.isArray(nodes) ? nodes.length : 0,
      });
    });
    return () => {
      active = false;
    };
  }, []);

  const alertStats = useMemo(() => {
    const alertList = Array.isArray(alerts) ? alerts : Object.values(alerts ?? {});
    const activeAlerts = alertList.filter((a) => a && !a.ended_at);
    const unhandled = activeAlerts.filter((a) => !a.handled_by_user_id);
    const affectedNodes = new Set(unhandled.map((a) => a.node_id).filter((id) => id != null));
    return {
      activeTotal: activeAlerts.length,
      unhandledTotal: unhandled.length,
      affectedNodesCount: affectedNodes.size,
    };
  }, [alerts]);

  return {
    loading: counts.loading,
    buildingsCount: counts.buildings,
    nodesCount: counts.nodes,
    activeAlertsCount: alertStats.activeTotal,
    unhandledAlertsCount: alertStats.unhandledTotal,
    affectedNodesCount: alertStats.affectedNodesCount,
    streamOnline: streamReady && !streamDown,
    streamDown,
  };
}
