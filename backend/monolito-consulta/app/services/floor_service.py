"""Floor service: floors of a building (building -> floor -> zone -> node)."""
from collections.abc import Sequence
from pathlib import Path

from fastapi import UploadFile

from sqlalchemy import select

from app.core.exceptions import ConflictError, NotFoundError, ServiceUnavailableError
from app.core.media_storage import delete_media, resolve_media_path, save_jpg
from app.models.zone import Zone
from app.repositories.building_repository import BuildingRepository
from app.repositories.floor_repository import FloorRepository
from app.schemas.floor import FloorCreate, FloorMapRead, FloorRead, FloorUpdate
from app.schemas.zone import ZoneRead


def default_floor_name(level: int) -> str:
    """Nombre por omisión: "Sótano N" para los niveles negativos y "Piso N" para el resto (0 incluido)."""
    if level < 0:
        return f"Sótano {-level}"
    return f"Piso {level}"


class FloorService:
    def __init__(self, repository: FloorRepository, buildings: BuildingRepository):
        self.repository = repository
        self.buildings = buildings

    async def _require_building(self, building_id: int) -> None:
        if await self.buildings.get(building_id) is None:
            raise NotFoundError(f"Building with id {building_id} not found")

    async def _require_level_free(self, building_id: int, level: int, *, ignore_floor_id: int | None = None) -> None:
        other = await self.repository.get_by_building_and_level(building_id, level)
        if other is not None and other.floor_id != ignore_floor_id:
            raise ConflictError(f"Building {building_id} already has a floor with level {level}")

    async def create(self, floor_in: FloorCreate) -> FloorRead:
        await self._require_building(floor_in.building_id)
        await self._require_level_free(floor_in.building_id, floor_in.level)
        data = {
            "building_id": floor_in.building_id,
            "level": floor_in.level,
            "name": floor_in.name or default_floor_name(floor_in.level),
        }
        try:
            floor = await self.repository.create(data)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to create floor: {e}") from e
        return FloorRead.model_validate(floor)

    async def get(self, floor_id: int) -> FloorRead:
        floor = await self.repository.get(floor_id)
        if not floor:
            raise NotFoundError(f"Floor with id {floor_id} not found")
        return FloorRead.model_validate(floor)

    async def get_all(self, limit: int = 100, offset: int = 0) -> Sequence[FloorRead]:
        try:
            floors = await self.repository.get_all(limit=limit, offset=offset)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to retrieve floors: {e}") from e
        return [FloorRead.model_validate(f) for f in floors]

    async def get_by_building(self, building_id: int) -> Sequence[FloorRead]:
        await self._require_building(building_id)
        try:
            floors = await self.repository.get_by_building(building_id)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to retrieve floors: {e}") from e
        return [FloorRead.model_validate(f) for f in floors]

    async def _get_floor_zones(self, floor_id: int) -> Sequence[Zone]:
        stmt = select(Zone).where(Zone.floor_id == floor_id).order_by(Zone.zone_id.asc())
        return (await self.repository.session.execute(stmt)).scalars().all()

    async def update(self, floor_id: int, floor_in: FloorUpdate) -> FloorRead:
        floor = await self.repository.get(floor_id)
        if not floor:
            raise NotFoundError(f"Floor with id {floor_id} not found")
        if floor_in.level is not None and floor_in.level != floor.level:
            await self._require_level_free(floor.building_id, floor_in.level, ignore_floor_id=floor_id)

        new_rows = floor_in.grid_rows if floor_in.grid_rows is not None else floor.grid_rows
        new_cols = floor_in.grid_cols if floor_in.grid_cols is not None else floor.grid_cols
        if new_rows < floor.grid_rows or new_cols < floor.grid_cols:
            for zone in await self._get_floor_zones(floor_id):
                for cell in zone.grid_cells or []:
                    if cell.get("row", 0) >= new_rows or cell.get("col", 0) >= new_cols:
                        raise ConflictError(
                            f"La zona '{zone.name}' tiene celdas fuera del nuevo tamaño de cuadrícula ({new_rows}x{new_cols})"
                        )
        try:
            updated = await self.repository.update(floor, floor_in)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to update floor: {e}") from e
        return FloorRead.model_validate(updated)

    async def delete(self, floor_id: int) -> None:
        floor = await self.repository.get(floor_id)
        if not floor:
            raise NotFoundError(f"Floor with id {floor_id} not found")
        if await self.repository.count_zones(floor_id):
            raise ConflictError("The floor still has zones: move or delete them first")
        old_path = floor.floorplan_path
        try:
            await self.repository.delete(floor_id)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to delete floor: {e}") from e
        delete_media(old_path)

    async def set_floorplan(self, floor_id: int, file: UploadFile) -> FloorRead:
        floor = await self.repository.get(floor_id)
        if not floor:
            raise NotFoundError(f"Floor with id {floor_id} not found")
        old_path = floor.floorplan_path
        new_path, width, height = await save_jpg(file, "floors", floor_id, min_hd=True)
        floor.floorplan_path = new_path
        floor.floorplan_width = width
        floor.floorplan_height = height
        # Ajusta filas proporcionalmente para celdas cuadradas solo si aún no hay celdas pintadas.
        zones = await self._get_floor_zones(floor_id)
        if not any(z.grid_cells for z in zones):
            floor.grid_rows = max(1, min(100, round(floor.grid_cols * height / width)))
        await self.repository.session.flush()
        await self.repository.session.refresh(floor)
        if old_path and old_path != new_path:
            delete_media(old_path)
        return FloorRead.model_validate(floor)

    async def get_floorplan_path(self, floor_id: int) -> Path:
        floor = await self.repository.get(floor_id)
        if not floor:
            raise NotFoundError(f"Floor with id {floor_id} not found")
        path = resolve_media_path(floor.floorplan_path)
        if path is None:
            raise NotFoundError(f"Floor {floor_id} has no floorplan")
        return path

    async def delete_floorplan(self, floor_id: int) -> None:
        floor = await self.repository.get(floor_id)
        if not floor:
            raise NotFoundError(f"Floor with id {floor_id} not found")
        old_path = floor.floorplan_path
        floor.floorplan_path = None
        floor.floorplan_width = None
        floor.floorplan_height = None
        await self.repository.session.flush()
        delete_media(old_path)

    async def get_map(self, floor_id: int) -> FloorMapRead:
        floor = await self.repository.get(floor_id)
        if not floor:
            raise NotFoundError(f"Floor with id {floor_id} not found")
        zones = await self._get_floor_zones(floor_id)
        return FloorMapRead(
            floor=FloorRead.model_validate(floor),
            zones=[ZoneRead.model_validate(z) for z in zones],
        )
