import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { MdAdd, MdGridOn, MdImage, MdInfoOutline } from "react-icons/md";
import { floorsService } from "../../features/floors/services/floorsService";
import { buildingsService } from "../../shared/services/buildingsService";
import { zonesService } from "../../shared/services/zonesService";
import { nodesService } from "../../shared/services/nodesService";
import { ApiError } from "../../shared/services/httpClient";
import { useAlertedNodes } from "../../features/nodes/hooks/useAlertedNodes";
import { getZoneColor } from "../../features/floors/zonePalette";
import EyebrowLabel from "../../shared/ui/atoms/badges/EyebrowLabel";
import KpiMetric from "../../shared/ui/atoms/metrics/KpiMetric";
import TextInput from "../../shared/ui/atoms/inputs/TextInput";
import Button from "../../shared/ui/atoms/buttons/Button";
import UploadImage from "../../shared/ui/molecules/UploadImage/UploadImage";
import FloorZonesOverlay from "../../features/floors/molecules/FloorZonesOverlay/FloorZonesOverlay";
import FloorInfoForm from "../../features/floors/molecules/FloorInfoForm/FloorInfoForm";
import ZoneBox from "../../features/floors/molecules/ZoneBox/ZoneBox";
import styles from "./FloorEditPage.module.css";

const SECTIONS = [
  { id: "info", label: "Información", icon: MdInfoOutline },
  { id: "plan", label: "Plano HD", icon: MdImage },
  { id: "zones", label: "Zonas y grilla", icon: MdGridOn },
];

function getZoneSeverity(zoneNodes = []) {
  if (zoneNodes.some((n) => n.alertStatus === "alert")) return "alert";
  if (zoneNodes.some((n) => n.alertStatus === "warning")) return "warning";
  return "none";
}

/**
 * Página dedicada de edición de un piso (/panel/floors/:floorId/edit):
 * Organiza la configuración en 3 vistas claras siguiendo el estilo editorial de estadisticas.png:
 * 1. Información del piso (nombre, nivel y resumen estructural)
 * 2. Plano HD (subir, reemplazar con modal SCRUM-122 o eliminar con modal SCRUM-150)
 * 3. Zonas y grilla (crear nuevas zonas y abrir el editor de cuadrícula por zona)
 */
function FloorEditPage() {
  const { floorId } = useParams();
  const navigate = useNavigate();
  const { statusByNode } = useAlertedNodes();
  const [state, setState] = useState({ status: "loading" });
  const [activeTab, setActiveTab] = useState("info");
  const [activeZoneId, setActiveZoneId] = useState(null);

  // Estado del formulario rápido para agregar una nueva zona en la vista "Zonas y grilla"
  const [newZoneName, setNewZoneName] = useState("");
  const [creatingZone, setCreatingZone] = useState(false);
  const [zoneError, setZoneError] = useState("");
  const [zoneSuccess, setZoneSuccess] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([floorsService.getMap(floorId), nodesService.list()])
      .then(async ([mapData, allNodes]) => {
        if (!active) return;
        const floor = mapData.floor ?? mapData;
        const building = floor.building_id
          ? await buildingsService.getById(floor.building_id).catch(() => null)
          : null;
        if (!active) return;
        const zones = mapData.zones ?? [];
        const zoneIds = new Set(zones.map((z) => z.zone_id));
        const nodes = (allNodes ?? []).filter((n) => zoneIds.has(n.zone_id));
        setState({ status: "ready", floor, building, zones, nodes });
      })
      .catch((error) => {
        if (!active) return;
        const notFound = error instanceof ApiError && error.status === 404;
        setState({ status: notFound ? "notfound" : "error" });
      });
    return () => {
      active = false;
    };
  }, [floorId]);

  const nodesByZone = useMemo(() => {
    if (state.status !== "ready") return {};
    const grouped = {};
    for (const node of state.nodes) {
      (grouped[node.zone_id] ??= []).push({
        ...node,
        alertStatus: statusByNode[node.node_id] ?? null,
      });
    }
    return grouped;
  }, [state, statusByNode]);

  if (state.status === "loading") {
    return <p role="status">Cargando configuración del piso…</p>;
  }
  if (state.status === "notfound") {
    return (
      <p role="alert" className={styles.error}>
        No encontramos este piso.
      </p>
    );
  }
  if (state.status === "error") {
    return (
      <p role="alert" className={styles.error}>
        No pudimos cargar el piso para editarlo. Intenta de nuevo.
      </p>
    );
  }

  const { floor, building, zones, nodes } = state;
  const resolvedFloorId = floor.floor_id ?? Number(floorId);
  const title = floor.name || `Piso ${floor.level ?? floorId}`;
  const markedZones = zones.filter((z) => Array.isArray(z.grid_cells) && z.grid_cells.length > 0);
  const hasMarkedZones = markedZones.length > 0;

  const zoneVisuals = zones.map((zone, index) => {
    const zoneNodes = nodesByZone[zone.zone_id] ?? [];
    const severity = getZoneSeverity(zoneNodes);
    const tone = severity === "none" ? null : severity;
    const color = getZoneColor(index, tone);
    return { zone, nodes: zoneNodes, severity, color };
  });

  async function clearMarkedZones() {
    if (!hasMarkedZones) return [];
    await Promise.all(markedZones.map((z) => zonesService.clearGridCells(z.zone_id)));
    return markedZones.map((z) => z.zone_id);
  }

  async function handlePlanUpload(file) {
    const hadPlan = Boolean(floor.floorplan_url);
    const updated = await floorsService.uploadFloorplan(resolvedFloorId, file);
    const clearedIds = hadPlan && hasMarkedZones ? await clearMarkedZones() : [];
    setState((prev) =>
      prev.status === "ready"
        ? {
            ...prev,
            floor: updated,
            zones:
              clearedIds.length > 0
                ? prev.zones.map((z) => (clearedIds.includes(z.zone_id) ? { ...z, grid_cells: [] } : z))
                : prev.zones,
          }
        : prev,
    );
    if (hadPlan && clearedIds.length > 0) {
      navigate(`/panel/zones/${clearedIds[0]}/grid`);
    }
  }

  async function handlePlanDelete() {
    const clearedIds = hasMarkedZones ? await clearMarkedZones() : [];
    await floorsService.deleteFloorplan(resolvedFloorId);
    setState((prev) =>
      prev.status === "ready"
        ? {
            ...prev,
            floor: { ...prev.floor, floorplan_url: null, floorplan_width: null, floorplan_height: null },
            zones:
              clearedIds.length > 0
                ? prev.zones.map((z) => (clearedIds.includes(z.zone_id) ? { ...z, grid_cells: [] } : z))
                : prev.zones,
          }
        : prev,
    );
  }

  function handleFloorInfoSaved(updatedFloor) {
    setState((prev) =>
      prev.status === "ready"
        ? { ...prev, floor: { ...prev.floor, ...updatedFloor } }
        : prev,
    );
  }

  async function handleCreateZone(event) {
    event.preventDefault();
    const trimmed = newZoneName.trim();
    if (!trimmed) {
      setZoneError("Escribe un nombre para la nueva zona.");
      setZoneSuccess("");
      return;
    }

    setCreatingZone(true);
    setZoneError("");
    setZoneSuccess("");
    try {
      const created = await zonesService.create({
        building_id: floor.building_id,
        floor_id: resolvedFloorId,
        name: trimmed,
      });
      setState((prev) =>
        prev.status === "ready"
          ? { ...prev, zones: [...prev.zones, { ...created, grid_cells: created.grid_cells ?? [] }] }
          : prev,
      );
      setNewZoneName("");
      setZoneSuccess(`Zona «${created.name}» agregada al piso.`);
    } catch (err) {
      setZoneError(err?.message ?? "No pudimos crear la zona.");
    } finally {
      setCreatingZone(false);
    }
  }

  return (
    <div className={styles.page}>
      <div className={styles.topRow}>
        <div className={styles.breadcrumbs}>
          <Link to={`/panel/floors/${resolvedFloorId}`} className={styles.back}>
            ← Volver al detalle de {title}
          </Link>
          {floor.building_id && (
            <Link to={`/panel/builders/${floor.building_id}`} className={styles.crumbLink}>
              {building?.name ?? `Edificio #${floor.building_id}`}
            </Link>
          )}
        </div>
      </div>

      {/* Cabecera editorial estilo estadisticas.png + cápsula de vistas */}
      <header className={styles.hero}>
        <div className={styles.heroLeft}>
          <EyebrowLabel tone="lime">
            Edición de piso · Nivel {floor.level ?? "—"}
          </EyebrowLabel>
          <h2 className={styles.title}>
            Configurar <span className={styles.highlight}>{title}</span>
          </h2>
          <p className={styles.subtitle}>
            Administra por separado la información del piso, su plano arquitectónico HD y el mapeo de zonas en la grilla.
          </p>
        </div>

        <div className={styles.heroKpis}>
          <KpiMetric value={zones.length} label="Zonas" />
          <KpiMetric value={`${markedZones.length}/${zones.length}`} label="En plano" tone="lime" />
          <KpiMetric value={nodes.length} label="Nodos" tone="cobalt" />
        </div>

        <nav className={styles.tabCapsule} role="tablist" aria-label="Secciones de edición del piso">
          {SECTIONS.map(({ id, label, icon: Icon }) => {
            const selected = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={selected}
                className={`${styles.tabPill} ${selected ? styles.tabPillActive : ""}`}
                onClick={() => setActiveTab(id)}
              >
                <Icon aria-hidden="true" />
                <span>{label}</span>
              </button>
            );
          })}
        </nav>
      </header>

      {/* VISTA 1: Información del piso */}
      {activeTab === "info" && (
        <section className={styles.sectionGrid} role="tabpanel" aria-label="Información del piso">
          <div className={styles.panelCard}>
            <FloorInfoForm
              floor={{ ...floor, floor_id: resolvedFloorId }}
              onSaved={handleFloorInfoSaved}
              onCancel={() => navigate(`/panel/floors/${resolvedFloorId}`)}
            />
          </div>

          <aside className={styles.summaryCard}>
            <EyebrowLabel tone="cobalt">Ficha estructural</EyebrowLabel>
            <h3 className={styles.cardTitle}>Resumen del piso</h3>
            <dl className={styles.metaList}>
              <div className={styles.metaRow}>
                <dt>Edificio</dt>
                <dd>{building?.name ?? `Edificio #${floor.building_id ?? "—"}`}</dd>
              </div>
              <div className={styles.metaRow}>
                <dt>Nivel actual</dt>
                <dd>{floor.level ?? "—"}</dd>
              </div>
              <div className={styles.metaRow}>
                <dt>Plano HD</dt>
                <dd>
                  {floor.floorplan_width && floor.floorplan_height
                    ? `${floor.floorplan_width}×${floor.floorplan_height} px`
                    : "Sin plano cargado"}
                </dd>
              </div>
              <div className={styles.metaRow}>
                <dt>Grilla del plano</dt>
                <dd>
                  {floor.grid_cols ?? 20} × {floor.grid_rows ?? 12} celdas
                </dd>
              </div>
            </dl>

            <div className={styles.quickSwitches}>
              <Button variant="ghost" onClick={() => setActiveTab("plan")}>
                <MdImage aria-hidden="true" /> Ir a Plano HD
              </Button>
              <Button variant="ghost" onClick={() => setActiveTab("zones")}>
                <MdGridOn aria-hidden="true" /> Ir a Zonas y grilla
              </Button>
            </div>
          </aside>
        </section>
      )}

      {/* VISTA 2: Plano HD */}
      {activeTab === "plan" && (
        <section className={styles.planSection} role="tabpanel" aria-label="Plano HD del piso">
          <div className={styles.planHeader}>
            <div>
              <EyebrowLabel tone="lime">Cartografía del piso</EyebrowLabel>
              <h3 className={styles.cardTitle}>Plano arquitectónico HD</h3>
              <p className={styles.hint}>
                Sube una imagen .jpg (mínimo 1280×720 px, máx. 5 MB). Si reemplazas un plano con zonas marcadas,
                primero validamos la imagen y luego te llevamos al editor de grilla.
              </p>
            </div>
            {floor.floorplan_width && floor.floorplan_height && (
              <span className={styles.specBadge}>
                {floor.floorplan_width}×{floor.floorplan_height} px · Grilla {floor.grid_cols ?? 20}×
                {floor.grid_rows ?? 12}
              </span>
            )}
          </div>

          <div className={styles.planEditorStage}>
            <UploadImage
              imageUrl={floor.floorplan_url}
              alt={`Plano de ${title}`}
              label="Subir plano"
              replaceLabel="Cambiar plano"
              deleteLabel="Eliminar plano"
              hint=".jpg HD (mín. 1280×720) · Máx. 5 MB"
              fit="contain"
              overlay={
                <FloorZonesOverlay
                  floor={floor}
                  zones={zones}
                  nodesByZone={nodesByZone}
                  activeZoneId={activeZoneId}
                  showLabels
                />
              }
              onUpload={handlePlanUpload}
              onDelete={handlePlanDelete}
              confirmReplaceWarning={
                hasMarkedZones
                  ? `Este piso tiene ${markedZones.length} zona(s) marcada(s). Al reemplazar el plano se borrarán las marcas actuales y te llevaremos al editor de grilla.`
                  : null
              }
              confirmDeleteWarning={
                hasMarkedZones
                  ? `Este piso tiene ${markedZones.length} zona(s) marcada(s). Al eliminar el plano se borrarán todas las marcas actuales.`
                  : null
              }
            />
          </div>

          {markedZones.length > 0 && (
            <div className={styles.legend}>
              {zoneVisuals
                .filter(({ zone }) => zone.grid_cells?.length > 0)
                .map(({ zone, color }) => (
                  <button
                    key={zone.zone_id}
                    type="button"
                    className={styles.legendChip}
                    data-active={activeZoneId === zone.zone_id ? "true" : "false"}
                    onMouseEnter={() => setActiveZoneId(zone.zone_id)}
                    onMouseLeave={() => setActiveZoneId(null)}
                    onClick={() =>
                      setActiveZoneId((prev) => (prev === zone.zone_id ? null : zone.zone_id))
                    }
                  >
                    <span
                      className={styles.legendDot}
                      style={{ backgroundColor: color.accent }}
                      aria-hidden="true"
                    />
                    {zone.name}
                  </button>
                ))}
            </div>
          )}
        </section>
      )}

      {/* VISTA 3: Zonas y grilla */}
      {activeTab === "zones" && (
        <section className={styles.zonesView} role="tabpanel" aria-label="Zonas y grilla del piso">
          <form className={styles.newZoneCard} onSubmit={handleCreateZone} noValidate>
            <div className={styles.newZoneHead}>
              <EyebrowLabel tone="lime">Nueva zona en {title}</EyebrowLabel>
              <p className={styles.hint}>
                Crea una zona para este piso y luego márcala sobre el plano desde el botón «Editar grilla».
              </p>
            </div>
            <div className={styles.newZoneRow}>
              <TextInput
                id="new-zone-name"
                label="Nombre de la nueva zona"
                value={newZoneName}
                onChange={setNewZoneName}
                placeholder="Ej. Habitación 1, Cocina, Pasillo…"
                maxLength={100}
              />
              <Button variant="active" type="submit" disabled={creatingZone}>
                <MdAdd aria-hidden="true" />
                {creatingZone ? "Creando…" : "Agregar zona"}
              </Button>
            </div>
            {zoneError && (
              <p role="alert" className={styles.error}>
                {zoneError}
              </p>
            )}
            {zoneSuccess && (
              <p role="status" className={styles.success}>
                {zoneSuccess}
              </p>
            )}
          </form>

          {zones.length === 0 ? (
            <div className={styles.panelCard}>
              <p className={styles.hint}>No hay zonas registradas en este piso todavía.</p>
            </div>
          ) : (
            <div className={styles.zonesGrid}>
              {zoneVisuals.map(({ zone, nodes: zoneNodes, severity, color }) => (
                <ZoneBox
                  key={zone.zone_id}
                  zone={{ ...zone, floor_id: zone.floor_id ?? resolvedFloorId }}
                  nodes={zoneNodes}
                  severity={severity}
                  variant="featured"
                  accentColor={color.accent}
                  showGridAction
                  gridActionLabel="Editar grilla →"
                  active={activeZoneId === zone.zone_id}
                  onMouseEnter={() => setActiveZoneId(zone.zone_id)}
                  onMouseLeave={() => setActiveZoneId(null)}
                />
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}

export default FloorEditPage;
