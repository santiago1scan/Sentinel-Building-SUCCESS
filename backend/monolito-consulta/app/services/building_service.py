"""Building service."""
from collections.abc import Sequence
from pathlib import Path

from fastapi import UploadFile

from app.core.exceptions import NotFoundError, ServiceUnavailableError
from app.core.media_storage import delete_media, resolve_media_path, save_jpg
from app.repositories.building_repository import BuildingRepository
from app.schemas.building import BuildingCreate, BuildingRead, BuildingUpdate
from app.schemas.zone import ZoneRead


class BuildingService:
    def __init__(self, repository: BuildingRepository):
        self.repository = repository

    async def create(self, building_in: BuildingCreate) -> BuildingRead:
        try:
            building = await self.repository.create(building_in)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to create building: {e}") from e
        return BuildingRead.model_validate(building)

    async def get(self, building_id: int) -> BuildingRead:
        building = await self.repository.get(building_id)
        if not building:
            raise NotFoundError(f"Building with id {building_id} not found")
        return BuildingRead.model_validate(building)

    async def get_all(self, limit: int = 100, offset: int = 0) -> Sequence[BuildingRead]:
        try:
            buildings = await self.repository.get_all(limit=limit, offset=offset)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to retrieve buildings: {e}") from e
        return [BuildingRead.model_validate(b) for b in buildings]

    async def update(self, building_id: int, building_in: BuildingUpdate) -> BuildingRead:
        building = await self.repository.get(building_id)
        if not building:
            raise NotFoundError(f"Building with id {building_id} not found")
        try:
            updated = await self.repository.update(building, building_in)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to update building: {e}") from e
        return BuildingRead.model_validate(updated)

    async def delete(self, building_id: int) -> None:
        building = await self.repository.get(building_id)
        if not building:
            raise NotFoundError(f"Building with id {building_id} not found")
        old_path = building.photo_path
        try:
            await self.repository.delete(building_id)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to delete building: {e}") from e
        delete_media(old_path)

    async def get_zones(self, building_id: int) -> Sequence[ZoneRead]:
        building = await self.repository.get(building_id)
        if not building:
            raise NotFoundError(f"Building with id {building_id} not found")
        try:
            zones = await self.repository.get_zones(building_id)
        except Exception as e:
            raise ServiceUnavailableError(f"Failed to retrieve zones: {e}") from e
        return [ZoneRead.model_validate(z) for z in zones]

    async def set_photo(self, building_id: int, file: UploadFile) -> BuildingRead:
        building = await self.repository.get(building_id)
        if not building:
            raise NotFoundError(f"Building with id {building_id} not found")
        old_path = building.photo_path
        new_path, _, _ = await save_jpg(file, "buildings", building_id)
        building.photo_path = new_path
        await self.repository.session.flush()
        await self.repository.session.refresh(building)
        if old_path and old_path != new_path:
            delete_media(old_path)
        return BuildingRead.model_validate(building)

    async def get_photo_path(self, building_id: int) -> Path:
        building = await self.repository.get(building_id)
        if not building:
            raise NotFoundError(f"Building with id {building_id} not found")
        path = resolve_media_path(building.photo_path)
        if path is None:
            raise NotFoundError(f"Building {building_id} has no photo")
        return path

    async def delete_photo(self, building_id: int) -> None:
        building = await self.repository.get(building_id)
        if not building:
            raise NotFoundError(f"Building with id {building_id} not found")
        old_path = building.photo_path
        building.photo_path = None
        await self.repository.session.flush()
        delete_media(old_path)
