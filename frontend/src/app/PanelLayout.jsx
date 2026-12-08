import { Outlet, useLocation } from "react-router";
import MainLayout from "../shared/ui/templates/MainLayout";
import { AlertStreamProvider } from "../features/nodes/AlertStreamContext";

const pageInfo = {
  "/panel": {
    title: "Panel principal",
    subtitle: "Monitoreo y coordinación de emergencias",
  },
  "/panel/builders/create": {
    title: "Nuevo edificio",
    subtitle: "Alta de un edificio para el monitoreo",
  },
  "/edificios": {
    title: "Edificios",
    subtitle: "Administración de edificios registrados",
  },
  "/nodos": {
    title: "Nodos sensores",
    subtitle: "Registro, asignación y estado de dispositivos",
  },
  "/eventos": {
    title: "Eventos",
    subtitle: "Consulta y seguimiento de alertas",
  },
  "/historial": {
    title: "Historial",
    subtitle: "Consulta de eventos registrados anteriormente",
  },
};

/** Ruta de un edificio concreto: /panel/builders/:id (el nombre va en la página, no en el encabezado). */
function buildingInfo(pathname) {
  if (/^\/panel\/builders\/\d+$/.test(pathname)) {
    return { title: "Edificio", subtitle: "Pisos y zonas del edificio" };
  }
  if (/^\/panel\/builders\/\d+\/edit$/.test(pathname)) {
    return { title: null, subtitle: null };
  }
  if (/^\/panel\/floors\/\d+(\/edit)?$/.test(pathname)) {
    return { title: null, subtitle: null };
  }
  if (/^\/panel\/nodes\/\d+\/alerts$/.test(pathname)) {
    return { title: "Historial de alertas", subtitle: "Alertas registradas para el nodo" };
  }
  if (/^\/panel\/nodes\/\d+\/metrics\/.+/.test(pathname)) {
    return { title: "Métrica ampliada", subtitle: "Evolución histórica y alertas de la métrica" };
  }
  if (/^\/panel\/zones\/\d+\/grid$/.test(pathname)) {
    return { title: "Marcar zona", subtitle: "Selecciona las cuadrículas que cubre esta zona en el plano" };
  }
  return undefined;
}

/** Estructura de las pantallas del panel: barra lateral y encabezado, con la página en Outlet. */
function PanelLayout() {
  const { pathname } = useLocation();
  const info = pageInfo[pathname] ?? buildingInfo(pathname) ?? pageInfo["/panel"];

  return (
    <AlertStreamProvider>
      <MainLayout title={info.title} subtitle={info.subtitle}>
        <Outlet />
      </MainLayout>
    </AlertStreamProvider>
  );
}

export default PanelLayout;
