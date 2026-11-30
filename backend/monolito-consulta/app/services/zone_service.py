"""Zone service."""
from collections.abc import Sequence

from app.core.exceptions import ConflictError, NotFoundError, ServiceUnavailableError, UnprocessableEntityError
from app.repositories.floor_repository import FloorRepository
from app.repositories.zone_repository import ZoneRepository
from app.schemas.zone import GridCell, ZoneCreate, ZoneRead, ZoneUpdate


class ZoneService:
    def __init__(self, repository: ZoneRepository, floors: FloorRepository | None = None):
        self.repository = repository
        self.floors = floors

    async def _check_floor(self, building_id: int, floor_id: int | None) -> None:
        """A zone can only use a floor of its own building (the database enforces it too)."""
        if floor_id is None or self.floors is None:
            return
        floor = await self.floors.get(floor_id)
        if floor is None:
            raise NotFoundError(f"Floor with id {floor_id} not found")
        if floor.building_id != building_id:
            raise UnprocessableEntityError("The floor belongs to another building")

    async def create(self, zone_in: ZoneCreate) -> ZoneRead:
        await self._check_floor(zone_in.building_id, zone_in.floor_id)
        try:
            zone = await self.repository.create(zone_in)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to create zone: {e}") from e
        return ZoneRead.model_validate(zone)

    async def get(self, zone_id: int) -> ZoneRead:
        zone = await self.repository.get(zone_id)
        if not zone:
            raise NotFoundError(f"Zone with id {zone_id} not found")
        return ZoneRead.model_validate(zone)

    async def get_all(self, limit: int = 100, offset: int = 0) -> Sequence[ZoneRead]:
        try:
            zones = await self.repository.get_all(limit=limit, offset=offset)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to retrieve zones: {e}") from e
        return [ZoneRead.model_validate(z) for z in zones]

    async def update(self, zone_id: int, zone_in: ZoneUpdate) -> ZoneRead:
        zone = await self.repository.get(zone_id)
        if not zone:
            raise NotFoundError(f"Zone with id {zone_id} not found")
        # What the zone will look like after the change: check building and floor together.
        building_id = zone_in.building_id if zone_in.building_id is not None else zone.building_id
        floor_id = zone_in.floor_id if "floor_id" in zone_in.model_fields_set else zone.floor_id
        await self._check_floor(building_id, floor_id)
        try:
            updated = await self.repository.update(zone, zone_in)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to update zone: {e}") from e
        return ZoneRead.model_validate(updated)

    async def delete(self, zone_id: int) -> None:
        zone = await self.repository.get(zone_id)
        if not zone:
            raise NotFoundError(f"Zone with id {zone_id} not found")
        try:
            await self.repository.delete(zone_id)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to delete zone: {e}") from e

    async def get_by_building(self, building_id: int) -> Sequence[ZoneRead]:
        try:
            zones = await self.repository.get_by_building(building_id)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to retrieve zones: {e}") from e
        return [ZoneRead.model_validate(z) for z in zones]

    async def set_grid_cells(self, zone_id: int, cells: Sequence[GridCell]) -> ZoneRead:
        """Guarda las celdas de una zona validando límites de la grilla y que no se solapen con otra zona del mismo piso."""
        zone = await self.repository.get(zone_id)
        if not zone:
            raise NotFoundError(f"Zone with id {zone_id} not found")
        if zone.floor_id is None:
            raise UnprocessableEntityError("La zona debe estar asignada a un piso para marcar cuadrículas")

        floor = await self.repository.get_floor(zone)
        if not floor:
            raise NotFoundError(f"Floor with id {zone.floor_id} not found")

        # Deduplicar preservando orden y validar límites de la grilla del piso
        seen: set[tuple[int, int]] = set()
        unique_cells: list[tuple[int, int]] = []
        for cell in cells:
            if cell.row < 0 or cell.row >= floor.grid_rows or cell.col < 0 or cell.col >= floor.grid_cols:
                raise UnprocessableEntityError(
                    f"La celda ({cell.row}, {cell.col}) está fuera de la cuadrícula del piso "
                    f"({floor.grid_rows} filas x {floor.grid_cols} columnas)"
                )
            coord = (cell.row, cell.col)
            if coord not in seen:
                seen.add(coord)
                unique_cells.append(coord)

        # Validar que ninguna celda esté ocupada por otra zona del mismo edificio y mismo piso
        occupied: dict[tuple[int, int], str] = {}
        for other in await self.repository.get_by_floor(zone.floor_id):
            if other.zone_id == zone.zone_id or other.building_id != zone.building_id:
                continue
            for existing in other.grid_cells or []:
                occupied[(int(existing["row"]), int(existing["col"]))] = other.name

        conflicts: list[tuple[int, int, str]] = [
            (r, c, occupied[(r, c)]) for r, c in unique_cells if (r, c) in occupied
        ]
        if conflicts:
            other_names = sorted({name for _, _, name in conflicts})
            sample = ", ".join(f"({r},{c})" for r, c, _ in conflicts[:5])
            raise ConflictError(
                f"Las celdas {sample} ya pertenecen a otra zona de este piso: {', '.join(other_names)}"
            )

        zone.grid_cells = [{"row": r, "col": c} for r, c in unique_cells]
        await self.repository.session.flush()
        await self.repository.session.refresh(zone)
        return ZoneRead.model_validate(zone)

    async def clear_grid_cells(self, zone_id: int) -> None:
        zone = await self.repository.get(zone_id)
        if not zone:
            raise NotFoundError(f"Zone with id {zone_id} not found")
        zone.grid_cells = []
        await self.repository.session.flush()
