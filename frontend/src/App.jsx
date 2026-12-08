import { BrowserRouter, Navigate, Route, Routes } from "react-router";

import ProtectedRoute from "./app/ProtectedRoute";
import PanelLayout from "./app/PanelLayout";
import LoginPage from "./pages/LoginPage/LoginPage";
import HomePage from "./pages/HomePage/HomePage";
import PanelPage from "./pages/PanelPage/PanelPage";
import CreateBuildingPage from "./pages/CreateBuildingPage/CreateBuildingPage";
import NodeDetailPage from "./pages/NodeDetailPage/NodeDetailPage";
import NodeAlertsHistoryPage from "./pages/NodeAlertsHistoryPage/NodeAlertsHistoryPage";
import MetricDetailPage from "./pages/MetricDetailPage/MetricDetailPage";
import BuildingDetailPage from "./pages/BuildingDetailPage/BuildingDetailPage";
import BuildingEditPage from "./pages/BuildingEditPage/BuildingEditPage";
import FloorDetailPage from "./pages/FloorDetailPage/FloorDetailPage";
import FloorEditPage from "./pages/FloorEditPage/FloorEditPage";
import ZoneGridPage from "./pages/ZoneGridPage/ZoneGridPage";
import EventsPage from "./pages/EventsPage/EventsPage";
import HistoryPage from "./pages/HistoryPage/HistoryPage";
import AllNodesPage from "./pages/AllNodesPage/AllNodesPage";
import BuildingsSection from "./features/buildings/organisms/BuildingsSection/BuildingsSection";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/login" element={<LoginPage />} />

        <Route
          element={
            <ProtectedRoute>
              <PanelLayout />
            </ProtectedRoute>
          }
        >
          <Route path="panel" element={<PanelPage />} />
          <Route path="panel/builders/create" element={<CreateBuildingPage />} />
          <Route path="panel/builders/:buildingId" element={<BuildingDetailPage />} />
          <Route path="panel/builders/:buildingId/edit" element={<BuildingEditPage />} />
          <Route path="panel/floors/:floorId" element={<FloorDetailPage />} />
          <Route path="panel/floors/:floorId/edit" element={<FloorEditPage />} />
          <Route path="panel/zones/:zoneId/grid" element={<ZoneGridPage />} />
          <Route path="panel/nodes/:nodeId" element={<NodeDetailPage />} />
          <Route path="panel/nodes/:nodeId/alerts" element={<NodeAlertsHistoryPage />} />
          <Route path="panel/nodes/:nodeId/metrics/:sensorId/:metricId" element={<MetricDetailPage />} />
          <Route path="edificios" element={<BuildingsSection />} />
          <Route path="nodos" element={<AllNodesPage />} />
          <Route path="eventos" element={<EventsPage />} />
          <Route path="historial" element={<HistoryPage />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
