"""Zone schemas."""

from pydantic import BaseModel, ConfigDict, Field


class GridCell(BaseModel):
    row: int = Field(..., ge=0, lt=100)
    col: int = Field(..., ge=0, lt=100)


class ZoneGridCellsUpdate(BaseModel):
    cells: list[GridCell] = Field(default_factory=list)


class ZoneBase(BaseModel):
    building_id: int
    name: str
    floor_id: int | None = None


class ZoneCreate(ZoneBase):
    pass


class ZoneUpdate(BaseModel):
    building_id: int | None = None
    name: str | None = None
    floor_id: int | None = None


class ZoneRead(ZoneBase):
    model_config = ConfigDict(from_attributes=True)

    zone_id: int
    grid_cells: list[GridCell] = Field(default_factory=list)
