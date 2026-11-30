import { useEffect, useState } from "react";
import { zonesService } from "../../../shared/services/zonesService";
import { floorsService } from "../../floors/services/floorsService";

/**
 * Obtiene la zona del nodo y el plano de su piso (`GET /floors/{id}/map`) para mostrar
 * el mapa con la zona marcada en el detalle del nodo.
 */
export function useNodeZoneMap(zoneId) {
  const [state, setState] = useState({ zone: null, floor: null });

  useEffect(() => {
    if (zoneId == null) return undefined;
    let active = true;

    zonesService
      .getById(zoneId)
      .then((zone) => {
        if (!active) return null;
        if (zone?.floor_id == null) {
          setState({ zone, floor: null });
          return null;
        }
        return floorsService.getMap(zone.floor_id).then((mapData) => {
          if (!active) return;
          const freshZone =
            (mapData.zones ?? []).find((z) => z.zone_id === zone.zone_id) ?? zone;
          setState({ zone: freshZone, floor: mapData.floor ?? null });
        });
      })
      .catch(() => {
        if (active) setState({ zone: null, floor: null });
      });

    return () => {
      active = false;
    };
  }, [zoneId]);

  return zoneId == null ? { zone: null, floor: null } : state;
}
