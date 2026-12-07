import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { nodesService } from "../../shared/services/nodesService";
import { zonesService } from "../../shared/services/zonesService";
import { useAlertedNodes } from "../../features/nodes/hooks/useAlertedNodes";
import TextInput from "../../shared/ui/atoms/inputs/TextInput";
import NodePlanPreview from "../../shared/ui/molecules/nodes/NodePlanPreview";
import styles from "./AllNodesPage.module.css";

/**
 * Directorio completo de nodos sensores registrados (/nodos).
 * A diferencia de NodesPage (que en /panel muestra solo los nodos con alertas), aquí se listan
 * todos los nodos con su zona, estado en vivo y acceso directo a su detalle.
 */
function AllNodesPage() {
  const navigate = useNavigate();
  const { statusByNode } = useAlertedNodes();
  const [state, setState] = useState({ status: "loading", nodes: [], zones: [] });
  const [query, setQuery] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([nodesService.list(), zonesService.list().catch(() => [])])
      .then(([nodes, zones]) => {
        if (active) setState({ status: "ready", nodes: nodes ?? [], zones: zones ?? [] });
      })
      .catch(() => {
        if (active) setState({ status: "error", nodes: [], zones: [] });
      });
    return () => {
      active = false;
    };
  }, []);

  const zoneById = useMemo(
    () => new Map(state.zones.map((z) => [z.zone_id, z])),
    [state.zones],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return state.nodes;
    return state.nodes.filter((n) => {
      const zoneName = zoneById.get(n.zone_id)?.name ?? "";
      return `${n.code ?? ""} ${n.name ?? ""} ${zoneName}`.toLowerCase().includes(q);
    });
  }, [state.nodes, zoneById, query]);

  return (
    <section className={styles.section} aria-labelledby="all-nodes-title">
      <header className={styles.header}>
        <h2 id="all-nodes-title" className={styles.title}>
          Nodos sensores
        </h2>
        <div className={styles.search}>
          <TextInput
            label="Buscar nodo"
            placeholder="Código, nombre o zona…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </header>

      {state.status === "loading" && <p role="status">Cargando nodos…</p>}
      {state.status === "error" && (
        <p role="alert" className={styles.error}>
          No pudimos cargar los nodos sensores.
        </p>
      )}
      {state.status === "ready" && filtered.length === 0 && (
        <p className={styles.empty}>No hay nodos sensores que coincidan.</p>
      )}

      {state.status === "ready" && filtered.length > 0 && (
        <ul className={styles.grid}>
          {filtered.map((node) => {
            const zone = zoneById.get(node.zone_id);
            const alertState = statusByNode[node.node_id] ?? null;
            return (
              <li key={node.node_id}>
                <article
                  className={styles.card}
                  data-alert={alertState ?? undefined}
                  role="button"
                  tabIndex={0}
                  onClick={() => navigate(`/panel/nodes/${node.node_id}`)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      navigate(`/panel/nodes/${node.node_id}`);
                    }
                  }}
                >
                  <NodePlanPreview node={node} alertStatus={alertState} />
                  <div className={styles.cardTop}>
                    <h3 className={styles.name}>{node.name || node.code}</h3>
                    <span className={styles.badge} data-tone={alertState ?? "ok"}>
                      {alertState === "alert"
                        ? "Alerta activa"
                        : alertState === "warning"
                          ? "Revisar"
                          : "Normal"}
                    </span>
                  </div>
                  <p className={styles.meta}>Código: {node.code}</p>
                  <p className={styles.meta}>
                    Zona: {zone?.name ?? (node.zone_id != null ? `Zona #${node.zone_id}` : "Sin zona")}
                  </p>
                </article>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

export default AllNodesPage;
