"""Zone model."""

from sqlalchemy import (
    BigInteger,
    ForeignKeyConstraint,
    Identity,
    Index,
    PrimaryKeyConstraint,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Zone(Base):
    __tablename__ = "zone"
    __table_args__ = (
        ForeignKeyConstraint(["building_id"], ["building.building_id"], ondelete="RESTRICT", onupdate="CASCADE", name="fk_zone_building"),
        # Composite on purpose: the floor must belong to the same building as the zone. With floor_id NULL it is not checked.
        ForeignKeyConstraint(["floor_id", "building_id"], ["floor.floor_id", "floor.building_id"], ondelete="RESTRICT", onupdate="CASCADE", name="fk_zone_floor_building"),
        PrimaryKeyConstraint("zone_id", name="zone_pkey"),
        Index("idx_zone_building", "building_id"),
    )

    zone_id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(start=1, increment=1, minvalue=1, maxvalue=9223372036854775807, cycle=False, cache=1),
        primary_key=True,
        autoincrement=True,
    )
    building_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    floor_id: Mapped[int | None] = mapped_column(BigInteger)
    grid_cells: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))

    building: Mapped["Building"] = relationship("Building", back_populates="zones")
    # Joined by floor_id only: building_id is already written through `building`. The composite foreign key
    # (floor_id, building_id) still makes the database reject a floor of another building.
    floor: Mapped["Floor | None"] = relationship(
        "Floor", back_populates="zones", primaryjoin="Zone.floor_id == Floor.floor_id", foreign_keys="[Zone.floor_id]"
    )
    nodes: Mapped[list["Node"]] = relationship("Node", back_populates="zone")
