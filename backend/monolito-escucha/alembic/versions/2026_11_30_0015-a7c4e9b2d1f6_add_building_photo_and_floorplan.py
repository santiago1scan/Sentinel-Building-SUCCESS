"""Add building.photo_path and floor.floorplan_path for JPG media uploads.

Revision ID: a7c4e9b2d1f6
Revises: f5c1a7e3b9d2
Create Date: 2026-11-30 00:15:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a7c4e9b2d1f6"
down_revision: Union[str, Sequence[str], None] = "f5c1a7e3b9d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("building", sa.Column("photo_path", sa.String(500), nullable=True))
    op.add_column("floor", sa.Column("floorplan_path", sa.String(500), nullable=True))


def downgrade() -> None:
    op.drop_column("floor", "floorplan_path")
    op.drop_column("building", "photo_path")
