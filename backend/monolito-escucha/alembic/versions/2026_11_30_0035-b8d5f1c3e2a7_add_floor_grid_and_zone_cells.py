"""Add floorplan dimensions, floor grid size and zone.grid_cells (JSONB).

Revision ID: b8d5f1c3e2a7
Revises: a7c4e9b2d1f6
Create Date: 2026-11-30 00:35:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b8d5f1c3e2a7"
down_revision: Union[str, Sequence[str], None] = "a7c4e9b2d1f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("floor", sa.Column("floorplan_width", sa.Integer(), nullable=True))
    op.add_column("floor", sa.Column("floorplan_height", sa.Integer(), nullable=True))
    op.add_column("floor", sa.Column("grid_rows", sa.Integer(), nullable=False, server_default="12"))
    op.add_column("floor", sa.Column("grid_cols", sa.Integer(), nullable=False, server_default="20"))
    op.create_check_constraint("chk_floor_grid_rows", "floor", "grid_rows BETWEEN 1 AND 100")
    op.create_check_constraint("chk_floor_grid_cols", "floor", "grid_cols BETWEEN 1 AND 100")

    op.add_column(
        "zone",
        sa.Column(
            "grid_cells",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("zone", "grid_cells")
    op.drop_constraint("chk_floor_grid_cols", "floor", type_="check")
    op.drop_constraint("chk_floor_grid_rows", "floor", type_="check")
    op.drop_column("floor", "grid_cols")
    op.drop_column("floor", "grid_rows")
    op.drop_column("floor", "floorplan_height")
    op.drop_column("floor", "floorplan_width")
