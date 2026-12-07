import AdminStatsOverview from "../../features/dashboard/organisms/AdminStatsOverview/AdminStatsOverview";
import BuildingsSection from "../../features/buildings/organisms/BuildingsSection/BuildingsSection";
import NodesPage from "../NodesPage/NodesPage";
import styles from "./PanelPage.module.css";

/** Panel principal: estadísticas editoriales arriba, nodos con alertas y directorio de edificios. */
function PanelPage() {
  return (
    <div className={styles.page}>
      <AdminStatsOverview />
      <NodesPage />
      <BuildingsSection />
    </div>
  );
}

export default PanelPage;
