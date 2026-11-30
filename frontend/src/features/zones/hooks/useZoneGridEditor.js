import { useCallback, useEffect, useMemo, useState } from "react";
import { zonesService } from "../../../shared/services/zonesService";
import { floorsService } from "../../floors/services/floorsService";
import { ApiError } from "../../../shared/services/httpClient";

export const cellKey = (row, col) => `${row}:${col}`;

/**
 * Hook de estado para marcar/editar las cuadrículas de una zona sobre el plano de su piso.
 * Carga la zona y el mapa del piso (`GET /floors/{id}/map`), bloquea celdas ocupadas por otras
 * zonas del mismo piso y persiste la selección en `PUT /zones/{id}/grid-cells`.
 */
export function useZoneGridEditor(zoneId) {
  const [status, setStatus] = useState("loading");
  const [zone, setZone] = useState(null);
  const [floor, setFloor] = useState(null);
  const [otherZones, setOtherZones] = useState([]);
  const [selected, setSelected] = useState(() => new Set());
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const zoneData = await zonesService.getById(zoneId);
        if (!active) return;
        setZone(zoneData);

        if (zoneData.floor_id == null) {
          setFloor(null);
          setOtherZones([]);
          setSelected(new Set());
          setStatus("no_floor");
          return;
        }

        const mapData = await floorsService.getMap(zoneData.floor_id);
        if (!active) return;

        setFloor(mapData.floor);
        const others = (mapData.zones ?? []).filter((z) => z.zone_id !== zoneData.zone_id);
        setOtherZones(others);
        setSelected(new Set((zoneData.grid_cells ?? []).map((c) => cellKey(c.row, c.col))));
        setStatus("ready");
      } catch (err) {
        if (!active) return;
        setStatus(err instanceof ApiError && err.status === 404 ? "notfound" : "error");
      }
    }

    load();
    return () => {
      active = false;
    };
  }, [zoneId]);

  /** Mapa "row:col" -> nombre de la otra zona del mismo piso que ocupa esa celda. */
  const occupiedByOthers = useMemo(() => {
    const map = new Map();
    for (const other of otherZones) {
      for (const cell of other.grid_cells ?? []) {
        map.set(cellKey(cell.row, cell.col), other.name);
      }
    }
    return map;
  }, [otherZones]);

  const setCellSelected = useCallback(
    (row, col, shouldSelect) => {
      const key = cellKey(row, col);
      if (occupiedByOthers.has(key)) return;
      setSelected((prev) => {
        const has = prev.has(key);
        if (shouldSelect === has) return prev;
        const next = new Set(prev);
        if (shouldSelect) next.add(key);
        else next.delete(key);
        return next;
      });
    },
    [occupiedByOthers],
  );

  const clearSelection = useCallback(() => {
    setSelected(new Set());
  }, []);

  const save = useCallback(async () => {
    if (!zone) return false;
    setError("");
    setSaving(true);
    try {
      const cells = [...selected]
        .map((key) => {
          const [row, col] = key.split(":").map(Number);
          return { row, col };
        })
        .sort((a, b) => a.row - b.row || a.col - b.col);

      await zonesService.setGridCells(zone.zone_id, cells);
      return true;
    } catch (err) {
      setError(err?.message ?? "No pudimos guardar las cuadrículas de la zona.");
      return false;
    } finally {
      setSaving(false);
    }
  }, [zone, selected]);

  return {
    status,
    zone,
    floor,
    selected,
    occupiedByOthers,
    saving,
    error,
    setCellSelected,
    clearSelection,
    save,
  };
}
