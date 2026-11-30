import { Link, useNavigate, useParams } from "react-router";
import { useZoneGridEditor } from "../../features/zones/hooks/useZoneGridEditor";
import ZoneGridEditor from "../../features/zones/organisms/ZoneGridEditor/ZoneGridEditor";
import styles from "./ZoneGridPage.module.css";

/**
 * Página para marcar o editar las cuadrículas de una zona sobre el plano de su piso.
 * Solo compone el hook y el organismo de `features/zones`.
 */
function ZoneGridPage() {
  const { zoneId } = useParams();
  const navigate = useNavigate();
  const editor = useZoneGridEditor(zoneId);

  function goBack() {
    if (editor.zone?.building_id != null) {
      navigate(`/panel/builders/${editor.zone.building_id}`);
    } else {
      navigate(-1);
    }
  }

  async function handleSave() {
    const ok = await editor.save();
    if (ok) goBack();
  }

  if (editor.status === "loading") {
    return <p role="status">Cargando plano de la zona…</p>;
  }

  if (editor.status === "notfound") {
    return (
      <div className={styles.page}>
        <p role="alert" className={styles.error}>No encontramos esta zona.</p>
        <Link to="/panel" className={styles.back}>← Volver al panel</Link>
      </div>
    );
  }

  if (editor.status === "no_floor") {
    return (
      <div className={styles.page}>
        <p role="alert" className={styles.error}>
          Esta zona no tiene un piso asignado; asígnala a un piso antes de marcarla en el plano.
        </p>
        <Link to={editor.zone?.building_id ? `/panel/builders/${editor.zone.building_id}` : "/panel"} className={styles.back}>
          ← Volver al edificio
        </Link>
      </div>
    );
  }

  if (editor.status === "error") {
    return (
      <div className={styles.page}>
        <p role="alert" className={styles.error}>No pudimos cargar el plano de esta zona. Intenta de nuevo.</p>
        <Link to="/panel" className={styles.back}>← Volver al panel</Link>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      <ZoneGridEditor
        zone={editor.zone}
        floor={editor.floor}
        selected={editor.selected}
        occupiedByOthers={editor.occupiedByOthers}
        saving={editor.saving}
        error={editor.error}
        onSetCell={editor.setCellSelected}
        onClear={editor.clearSelection}
        onSave={handleSave}
        onCancel={goBack}
      />
    </div>
  );
}

export default ZoneGridPage;
