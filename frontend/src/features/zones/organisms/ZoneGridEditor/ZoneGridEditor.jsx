import { useEffect, useRef } from "react";
import { useAuthImage } from "../../../../shared/hooks/useAuthImage";
import { cellKey } from "../../hooks/useZoneGridEditor";
import styles from "./ZoneGridEditor.module.css";

/**
 * Editor visual de cuadrícula sobre el plano del piso en grande.
 * Permite hacer clic o arrastrar para marcar/desmarcar celdas, bloquea celdas ocupadas
 * por otras zonas del mismo piso y ofrece botones de Guardar y Cancelar.
 */
function ZoneGridEditor({
  zone,
  floor,
  selected,
  occupiedByOthers,
  saving,
  error,
  onSetCell,
  onClear,
  onSave,
  onCancel,
}) {
  const dragModeRef = useRef(null); // true = seleccionar, false = deseleccionar, null = inactivo
  const floorplanSrc = useAuthImage(floor?.floorplan_url ?? null);

  useEffect(() => {
    function stopDrag() {
      dragModeRef.current = null;
    }
    window.addEventListener("pointerup", stopDrag);
    return () => window.removeEventListener("pointerup", stopDrag);
  }, []);

  const rows = floor?.grid_rows ?? 12;
  const cols = floor?.grid_cols ?? 20;

  function handleCellPointerDown(row, col) {
    const key = cellKey(row, col);
    if (occupiedByOthers.has(key)) return;
    const nextState = !selected.has(key);
    dragModeRef.current = nextState;
    onSetCell(row, col, nextState);
  }

  function handleCellPointerEnter(row, col) {
    if (dragModeRef.current === null) return;
    onSetCell(row, col, dragModeRef.current);
  }

  return (
    <div className={styles.editor}>
      <div className={styles.topBar}>
        <div className={styles.info}>
          <h2 className={styles.zoneName}>{zone.name}</h2>
          <p className={styles.meta}>
            {floor.name} · Cuadrícula {rows}×{cols} · {selected.size}{" "}
            {selected.size === 1 ? "celda seleccionada" : "celdas seleccionadas"}
          </p>
        </div>

        <div className={styles.legend} aria-label="Leyenda de cuadrícula">
          <span className={styles.legendItem}>
            <span className={styles.swatch} data-kind="selected" aria-hidden="true" />
            Esta zona
          </span>
          <span className={styles.legendItem}>
            <span className={styles.swatch} data-kind="occupied" aria-hidden="true" />
            Otra zona
          </span>
          <span className={styles.legendItem}>
            <span className={styles.swatch} aria-hidden="true" />
            Disponible
          </span>
        </div>
      </div>

      {error && (
        <p role="alert" className={styles.error}>
          {error}
        </p>
      )}

      {!floor.floorplan_url ? (
        <p className={styles.empty}>
          Este piso aún no tiene un plano cargado. Sube primero un plano .jpg HD en la vista del edificio.
        </p>
      ) : !floorplanSrc ? (
        <p role="status">Cargando plano del piso…</p>
      ) : (
        <div className={styles.canvasCard}>
          <div className={styles.stage}>
            <img
              src={floorplanSrc}
              alt={`Plano de ${floor.name}`}
              className={styles.floorplan}
              draggable={false}
            />
            <div
              className={styles.gridOverlay}
              style={{
                gridTemplateColumns: `repeat(${cols}, 1fr)`,
                gridTemplateRows: `repeat(${rows}, 1fr)`,
              }}
              role="grid"
              aria-label={`Cuadrícula de ${floor.name}`}
            >
              {Array.from({ length: rows * cols }, (_, idx) => {
                const row = Math.floor(idx / cols);
                const col = idx % cols;
                const key = cellKey(row, col);
                const occupiedName = occupiedByOthers.get(key);
                const isSelected = selected.has(key);
                const cellState = occupiedName ? "occupied" : isSelected ? "selected" : "free";

                return (
                  <button
                    key={key}
                    type="button"
                    className={styles.cell}
                    data-state={cellState}
                    disabled={Boolean(occupiedName)}
                    title={
                      occupiedName
                        ? `Ocupada por ${occupiedName}`
                        : `Fila ${row + 1}, Columna ${col + 1}`
                    }
                    aria-label={
                      occupiedName
                        ? `Fila ${row + 1}, Columna ${col + 1}, ocupada por ${occupiedName}`
                        : `Fila ${row + 1}, Columna ${col + 1}`
                    }
                    aria-pressed={isSelected}
                    onPointerDown={(e) => {
                      e.preventDefault();
                      handleCellPointerDown(row, col);
                    }}
                    onPointerEnter={() => handleCellPointerEnter(row, col)}
                  />
                );
              })}
            </div>
          </div>
        </div>
      )}

      <div className={styles.actions}>
        <button
          type="button"
          className={styles.clearBtn}
          disabled={saving || selected.size === 0 || !floor.floorplan_url}
          onClick={onClear}
        >
          Limpiar selección
        </button>

        <div className={styles.actionGroup}>
          <button
            type="button"
            className={styles.cancelBtn}
            disabled={saving}
            onClick={onCancel}
          >
            Cancelar
          </button>
          <button
            type="button"
            className={styles.saveBtn}
            disabled={saving || !floor.floorplan_url}
            onClick={onSave}
          >
            {saving ? "Guardando…" : "Guardar"}
          </button>
        </div>
      </div>
    </div>
  );
}

export default ZoneGridEditor;
