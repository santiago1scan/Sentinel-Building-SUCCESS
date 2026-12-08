import { httpClient } from "../../../shared/services/httpClient";

/**
 * Servicio de pisos (/floors). Un piso pertenece a un edificio y tiene un número de nivel:
 * -1 sótano, 0 planta baja, 1 primero...
 */
export const floorsService = {
  listByBuilding(buildingId) {
    return httpClient.get(`/floors/building/${buildingId}`);
  },

  /** Payload: { building_id, level, name? }. Sin nombre, el backend lo genera. */
  create(payload) {
    return httpClient.post("/floors", payload);
  },

  /** Payload: { name?, level?, grid_rows?, grid_cols? }. */
  update(floorId, payload) {
    return httpClient.patch(`/floors/${floorId}`, payload);
  },

  uploadFloorplan(floorId, file) {
    const form = new FormData();
    form.append("file", file);
    return httpClient.put(`/floors/${floorId}/floorplan`, form);
  },

  deleteFloorplan(floorId) {
    return httpClient.delete(`/floors/${floorId}/floorplan`);
  },

  getMap(floorId) {
    return httpClient.get(`/floors/${floorId}/map`);
  },
};
