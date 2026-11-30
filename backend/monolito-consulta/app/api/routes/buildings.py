"""Building routes."""
from collections.abc import Sequence

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse

from app.api.deps import get_building_service, get_floor_service
from app.schemas.building import BuildingCreate, BuildingRead, BuildingUpdate
from app.schemas.floor import FloorRead
from app.schemas.zone import ZoneRead
from app.services.building_service import BuildingService
from app.services.floor_service import FloorService

router = APIRouter(prefix="/buildings", tags=["buildings"])


@router.post("", response_model=BuildingRead, status_code=201)
async def create_building(
    building_in: BuildingCreate,
    service: BuildingService = Depends(get_building_service),
):
    return await service.create(building_in)


@router.get("", response_model=Sequence[BuildingRead])
async def list_buildings(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    service: BuildingService = Depends(get_building_service),
):
    return await service.get_all(limit=limit, offset=offset)


@router.get("/{building_id}", response_model=BuildingRead)
async def get_building(
    building_id: int,
    service: BuildingService = Depends(get_building_service),
):
    return await service.get(building_id)


@router.patch("/{building_id}", response_model=BuildingRead)
async def update_building(
    building_id: int,
    building_in: BuildingUpdate,
    service: BuildingService = Depends(get_building_service),
):
    return await service.update(building_id, building_in)


@router.delete("/{building_id}", status_code=204)
async def delete_building(
    building_id: int,
    service: BuildingService = Depends(get_building_service),
):
    await service.delete(building_id)


@router.get("/{building_id}/zones", response_model=Sequence[ZoneRead])
async def get_building_zones(
    building_id: int,
    service: BuildingService = Depends(get_building_service),
):
    return await service.get_zones(building_id)


@router.get("/{building_id}/floors", response_model=Sequence[FloorRead])
async def get_building_floors(
    building_id: int,
    service: FloorService = Depends(get_floor_service),
):
    return await service.get_by_building(building_id)


@router.put("/{building_id}/photo", response_model=BuildingRead)
async def upload_building_photo(
    building_id: int,
    file: UploadFile = File(...),
    service: BuildingService = Depends(get_building_service),
):
    """Upload or replace the building photo (.jpg only, max 5 MB)."""
    return await service.set_photo(building_id, file)


@router.get("/{building_id}/photo")
async def get_building_photo(
    building_id: int,
    service: BuildingService = Depends(get_building_service),
):
    path = await service.get_photo_path(building_id)
    return FileResponse(path, media_type="image/jpeg")


@router.delete("/{building_id}/photo", status_code=204)
async def delete_building_photo(
    building_id: int,
    service: BuildingService = Depends(get_building_service),
):
    await service.delete_photo(building_id)
