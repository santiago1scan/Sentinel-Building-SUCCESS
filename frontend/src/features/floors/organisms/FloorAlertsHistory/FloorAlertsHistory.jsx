import { useMemo, useState } from "react";
import { Link } from "react-router";
import {
  MdArrowDownward,
  MdArrowUpward,
  MdClose,
  MdDateRange,
  MdSearch,
  MdUnfoldMore,
} from "react-icons/md";
import EyebrowLabel from "../../../../shared/ui/atoms/badges/EyebrowLabel";
import Pagination from "../../../../shared/ui/molecules/Pagination/Pagination";
import styles from "./FloorAlertsHistory.module.css";

const DEFAULT_PAGE_SIZE = 10;

const SEVERITY_RANK = { emergencia: 0, leve: 1, technical: 2 };
const STATUS_RANK = { open: 0, handled: 1, closed: 2 };

const COLUMNS = [
  { key: "date", label: "Fecha" },
  { key: "node", label: "Nodo" },
  { key: "zone", label: "Zona" },
  { key: "code", label: "Código" },
  { key: "severity", label: "Severidad" },
  { key: "status", label: "Estado" },
];

const formatDate = (iso) => (iso ? new Date(iso).toLocaleString("es") : "—");

function resolveSeverityKey(alert) {
  if (alert.severity === "emergencia") return "emergencia";
  if (alert.severity === "leve") return "leve";
  if (alert.alert_type === "technical") return "technical";
  return "leve";
}

function resolveStatusInfo(alert) {
  if (alert.ended_at) return { key: "closed", label: "Cerrada" };
  if (alert.handled_by_user_id) return { key: "handled", label: "Atendida" };
  return { key: "open", label: "Activa" };
}

/**
 * Organismo de trazabilidad e historial de alertas de un piso:
 * - Barra de búsqueda y filtro por rango de fechas en cápsula glass estilo PanelNavbar.
 * - Ordenamiento ascendente / descendente por cada columna.
 * - Paginación con flechas y números de página (molécula Pagination).
 */
function FloorAlertsHistory({ alerts = [], zones = [], nodes = [], pageSize = DEFAULT_PAGE_SIZE }) {
  const [query, setQuery] = useState("");
  const [fromLocal, setFromLocal] = useState("");
  const [toLocal, setToLocal] = useState("");
  const [sortBy, setSortBy] = useState("date");
  const [sortDir, setSortDir] = useState("desc");
  const [page, setPage] = useState(1);

  const zoneById = useMemo(() => new Map(zones.map((z) => [z.zone_id, z])), [zones]);
  const nodeById = useMemo(() => new Map(nodes.map((n) => [n.node_id, n])), [nodes]);

  const dateError = useMemo(() => {
    if (!fromLocal || !toLocal) return "";
    const fromMs = Date.parse(fromLocal);
    const toMs = Date.parse(toLocal);
    if (Number.isFinite(fromMs) && Number.isFinite(toMs) && fromMs > toMs) {
      return "La fecha inicial no puede ser posterior a la fecha final.";
    }
    return "";
  }, [fromLocal, toLocal]);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    const fromMs = !dateError && fromLocal ? Date.parse(fromLocal) : null;
    const toMs = !dateError && toLocal ? Date.parse(toLocal) : null;

    const prepared = alerts
      .map((alert) => {
        const node = nodeById.get(alert.node_id);
        const zone = zoneById.get(alert.zone_id ?? node?.zone_id);
        const rawTime = alert.started_at ?? alert.generated_at ?? "";
        const timeMs = rawTime ? Date.parse(rawTime) : 0;
        const sevKey = resolveSeverityKey(alert);
        const sevLabel =
          sevKey === "emergencia"
            ? "Emergencia"
            : sevKey === "technical"
              ? "Aviso técnico"
              : "Leve";
        const status = resolveStatusInfo(alert);
        const nodeLabel = node?.code ?? `Nodo #${alert.node_id ?? "—"}`;
        const zoneLabel = zone?.name ?? "—";

        return {
          alert,
          node,
          nodeLabel,
          zoneLabel,
          rawTime,
          timeMs: Number.isFinite(timeMs) ? timeMs : 0,
          code: alert.alert_code ?? "",
          sevKey,
          sevLabel,
          status,
        };
      })
      .filter((row) => {
        if (fromMs != null && row.timeMs < fromMs) return false;
        if (toMs != null && row.timeMs > toMs) return false;
        if (q) {
          const haystack = [
            row.code,
            row.nodeLabel,
            row.node?.name,
            row.zoneLabel,
            row.sevLabel,
            row.status.label,
          ]
            .filter(Boolean)
            .join(" ")
            .toLowerCase();
          if (!haystack.includes(q)) return false;
        }
        return true;
      });

    const dir = sortDir === "asc" ? 1 : -1;
    prepared.sort((a, b) => {
      switch (sortBy) {
        case "date":
          return (a.timeMs - b.timeMs) * dir;
        case "node":
          return a.nodeLabel.localeCompare(b.nodeLabel, "es") * dir;
        case "zone":
          return a.zoneLabel.localeCompare(b.zoneLabel, "es") * dir;
        case "code":
          return a.code.localeCompare(b.code, "es") * dir;
        case "severity":
          return (SEVERITY_RANK[a.sevKey] - SEVERITY_RANK[b.sevKey]) * dir;
        case "status":
          return (STATUS_RANK[a.status.key] - STATUS_RANK[b.status.key]) * dir;
        default:
          return 0;
      }
    });

    return prepared;
  }, [alerts, nodeById, zoneById, query, fromLocal, toLocal, dateError, sortBy, sortDir]);

  const totalPages = Math.max(1, Math.ceil(rows.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const startIndex = (safePage - 1) * pageSize;
  const pageItems = rows.slice(startIndex, startIndex + pageSize);
  const hasFilters = Boolean(query.trim() || fromLocal || toLocal);

  function handleSort(columnKey) {
    if (sortBy === columnKey) {
      setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(columnKey);
      setSortDir(columnKey === "date" ? "desc" : "asc");
    }
    setPage(1);
  }

  function clearFilters() {
    setQuery("");
    setFromLocal("");
    setToLocal("");
    setPage(1);
  }

  return (
    <section className={styles.card} aria-labelledby="floor-alerts-title">
      <div className={styles.head}>
        <div>
          <EyebrowLabel tone="cobalt">Trazabilidad</EyebrowLabel>
          <h3 id="floor-alerts-title" className={styles.sectionTitle}>
            Historial de alertas del piso
          </h3>
        </div>

        {alerts.length > 0 && (
          <div className={styles.toolbarCapsule} role="search" aria-label="Filtros de trazabilidad">
            <label className={styles.searchPill} htmlFor="floor-alerts-search">
              <MdSearch className={styles.pillIcon} aria-hidden="true" />
              <input
                id="floor-alerts-search"
                type="search"
                className={styles.searchInput}
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setPage(1);
                }}
                placeholder="Buscar alerta, nodo, zona…"
                aria-label="Buscar"
              />
            </label>

            <span className={styles.divider} aria-hidden="true" />

            <label className={styles.datePill} htmlFor="floor-alerts-from">
              <MdDateRange className={styles.pillIcon} aria-hidden="true" />
              <span className={styles.datePrefix}>Desde</span>
              <input
                id="floor-alerts-from"
                type="datetime-local"
                className={styles.dateInput}
                value={fromLocal}
                onChange={(e) => {
                  setFromLocal(e.target.value);
                  setPage(1);
                }}
                aria-label="Desde"
              />
            </label>

            <label className={styles.datePill} htmlFor="floor-alerts-to">
              <MdDateRange className={styles.pillIcon} aria-hidden="true" />
              <span className={styles.datePrefix}>Hasta</span>
              <input
                id="floor-alerts-to"
                type="datetime-local"
                className={styles.dateInput}
                value={toLocal}
                onChange={(e) => {
                  setToLocal(e.target.value);
                  setPage(1);
                }}
                aria-label="Hasta"
              />
            </label>

            {hasFilters && (
              <button
                type="button"
                className={styles.clearPill}
                onClick={clearFilters}
                aria-label="Limpiar filtros"
              >
                <MdClose aria-hidden="true" />
                Limpiar
              </button>
            )}
          </div>
        )}
      </div>

      {dateError && (
        <p role="alert" className={styles.dateError}>
          {dateError}
        </p>
      )}

      {alerts.length === 0 ? (
        <p className={styles.empty}>Sin alertas registradas para este piso.</p>
      ) : pageItems.length === 0 ? (
        <div className={styles.emptyFiltered}>
          <p className={styles.empty}>No hay alertas que coincidan con la búsqueda o rango de fechas.</p>
        </div>
      ) : (
        <>
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  {COLUMNS.map((col) => {
                    const isActive = sortBy === col.key;
                    const ariaSort = isActive
                      ? sortDir === "asc"
                        ? "ascending"
                        : "descending"
                      : "none";
                    return (
                      <th key={col.key} aria-sort={ariaSort}>
                        <button
                          type="button"
                          className={styles.sortBtn}
                          data-active={isActive ? "true" : "false"}
                          onClick={() => handleSort(col.key)}
                        >
                          <span>{col.label}</span>
                          {isActive ? (
                            sortDir === "asc" ? (
                              <MdArrowUpward className={styles.sortIcon} aria-hidden="true" />
                            ) : (
                              <MdArrowDownward className={styles.sortIcon} aria-hidden="true" />
                            )
                          ) : (
                            <MdUnfoldMore className={styles.sortIconMuted} aria-hidden="true" />
                          )}
                        </button>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {pageItems.map(({ alert, node, nodeLabel, zoneLabel, rawTime, code, sevKey, sevLabel, status }) => (
                  <tr key={alert.alert_id ?? `${alert.node_id}-${alert.generated_at}`}>
                    <td>{formatDate(rawTime)}</td>
                    <td>
                      {node ? (
                        <Link to={`/panel/nodes/${node.node_id}`} className={styles.inlineLink}>
                          {nodeLabel}
                        </Link>
                      ) : (
                        nodeLabel
                      )}
                    </td>
                    <td>{zoneLabel}</td>
                    <td className={styles.codeCell}>{code}</td>
                    <td>
                      <span className={styles.badge} data-tone={sevKey}>
                        {sevLabel}
                      </span>
                    </td>
                    <td>
                      <span className={styles.statusTag} data-status={status.key}>
                        {status.label}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <Pagination
            page={safePage}
            totalPages={totalPages}
            totalItems={rows.length}
            pageSize={pageSize}
            onPageChange={setPage}
          />
        </>
      )}
    </section>
  );
}

export default FloorAlertsHistory;
