"""Persistencia local del plano del piso y su grilla de zona en bridge_local.db."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.datos.db import Database


def _parse_json_list(raw: str | None) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


def _bbox_from_cells(cells: list[dict[str, int]]) -> tuple[int, int, int, int]:
    if not cells:
        return 0, 0, 0, 0
    min_c = min(int(c["col"]) for c in cells)
    max_c = max(int(c["col"]) for c in cells)
    min_r = min(int(c["row"]) for c in cells)
    max_r = max(int(c["row"]) for c in cells)
    return min_c, min_r, max_c - min_c + 1, max_r - min_r + 1


def _cells_from_bbox(zone_x: int, zone_y: int, zone_w: int, zone_h: int) -> list[dict[str, int]]:
    if zone_w <= 0 or zone_h <= 0:
        return []
    return [
        {"row": r, "col": c}
        for r in range(zone_y, zone_y + zone_h)
        for c in range(zone_x, zone_x + zone_w)
    ]


class PlanoRepo:
    def __init__(self, db: Database) -> None:
        self._db = db

    def save_image(
        self,
        *,
        node_code: str,
        filename: str,
        content_type: str,
        image_blob: bytes,
        width: int | None,
        height: int | None,
        updated_at: str,
        schematic_w: int = 32,
        schematic_h: int = 24,
        schematic_blob: bytes | None = None,
    ) -> None:
        image_hash = hashlib.sha256(image_blob).hexdigest()[:16]
        with self._db.lock:
            self._db.con.execute(
                """
                INSERT INTO node_floorplan (
                    node_code, filename, content_type, image_blob, width, height, updated_at,
                    schematic_w, schematic_h, schematic_blob, image_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(node_code) DO UPDATE SET
                    filename = excluded.filename,
                    content_type = excluded.content_type,
                    image_blob = excluded.image_blob,
                    width = excluded.width,
                    height = excluded.height,
                    updated_at = excluded.updated_at,
                    schematic_w = excluded.schematic_w,
                    schematic_h = excluded.schematic_h,
                    schematic_blob = excluded.schematic_blob,
                    image_hash = excluded.image_hash,
                    synced = 0,
                    sync_error = NULL
                """,
                (
                    node_code, filename, content_type, image_blob, width, height, updated_at,
                    schematic_w, schematic_h, schematic_blob, image_hash,
                ),
            )
            self._db.con.commit()

    def mark_sync(
        self,
        *,
        node_code: str,
        floor_id: int | None,
        synced: bool,
        synced_at: str | None,
        sync_error: str | None,
    ) -> None:
        with self._db.lock:
            self._db.con.execute(
                """
                UPDATE node_floorplan
                SET floor_id = COALESCE(?, floor_id),
                    synced = ?,
                    synced_at = COALESCE(?, synced_at),
                    sync_error = ?
                WHERE node_code = ?
                """,
                (floor_id, int(synced), synced_at, sync_error, node_code),
            )
            self._db.con.commit()

    def save_zone(
        self,
        *,
        node_code: str,
        grid_cols: int,
        grid_rows: int,
        zone_x: int,
        zone_y: int,
        zone_w: int,
        zone_h: int,
        updated_at: str,
    ) -> bool:
        cells = _cells_from_bbox(zone_x, zone_y, zone_w, zone_h)
        with self._db.lock:
            cur = self._db.con.execute(
                """
                UPDATE node_floorplan
                SET grid_cols = ?, grid_rows = ?, zone_x = ?, zone_y = ?,
                    zone_w = ?, zone_h = ?, grid_cells_json = ?, updated_at = ?
                WHERE node_code = ?
                """,
                (
                    grid_cols, grid_rows, zone_x, zone_y, zone_w, zone_h,
                    json.dumps(cells, separators=(",", ":")), updated_at, node_code,
                ),
            )
            self._db.con.commit()
            return cur.rowcount > 0

    def save_grid_state(
        self,
        *,
        node_code: str,
        grid_cols: int,
        grid_rows: int,
        grid_cells: list[dict[str, int]],
        other_zones: list[dict[str, Any]] | None = None,
        zone_id: int | None = None,
        zone_name: str | None = None,
        floor_id: int | None = None,
        floor_name: str | None = None,
        updated_at: str,
        synced: bool | None = None,
        synced_at: str | None = None,
        sync_error: str | None = None,
    ) -> bool:
        zx, zy, zw, zh = _bbox_from_cells(grid_cells)
        cells_json = json.dumps(grid_cells, separators=(",", ":"))
        others_json = json.dumps(other_zones, separators=(",", ":")) if other_zones is not None else None
        with self._db.lock:
            cur = self._db.con.execute(
                """
                UPDATE node_floorplan
                SET grid_cols = ?,
                    grid_rows = ?,
                    zone_x = ?,
                    zone_y = ?,
                    zone_w = ?,
                    zone_h = ?,
                    grid_cells_json = ?,
                    other_zones_json = COALESCE(?, other_zones_json),
                    zone_id = COALESCE(?, zone_id),
                    zone_name = COALESCE(?, zone_name),
                    floor_id = COALESCE(?, floor_id),
                    floor_name = COALESCE(?, floor_name),
                    synced = COALESCE(?, synced),
                    synced_at = COALESCE(?, synced_at),
                    sync_error = ?,
                    updated_at = ?
                WHERE node_code = ?
                """,
                (
                    grid_cols, grid_rows, zx, zy, zw, zh,
                    cells_json, others_json,
                    zone_id, zone_name, floor_id, floor_name,
                    None if synced is None else int(synced),
                    synced_at, sync_error, updated_at, node_code,
                ),
            )
            self._db.con.commit()
            return cur.rowcount > 0

    def get_metadata(self, node_code: str) -> dict[str, Any] | None:
        with self._db.lock:
            row = self._db.con.execute(
                """
                SELECT node_code, filename, content_type, width, height,
                       grid_cols, grid_rows, zone_x, zone_y, zone_w, zone_h, updated_at,
                       floor_id, synced, synced_at, sync_error,
                       grid_cells_json, other_zones_json, zone_id, zone_name, floor_name, image_hash
                FROM node_floorplan
                WHERE node_code = ?
                """,
                (node_code,),
            ).fetchone()
        if row is None:
            return None
        return {
            "node_code": row[0],
            "filename": row[1],
            "content_type": row[2],
            "width": row[3],
            "height": row[4],
            "grid_cols": row[5],
            "grid_rows": row[6],
            "zone_x": row[7],
            "zone_y": row[8],
            "zone_w": row[9],
            "zone_h": row[10],
            "updated_at": row[11],
            "floor_id": row[12],
            "synced": bool(row[13]),
            "synced_at": row[14],
            "sync_error": row[15],
            "grid_cells": _parse_json_list(row[16]),
            "other_zones": _parse_json_list(row[17]),
            "zone_id": row[18],
            "zone_name": row[19],
            "floor_name": row[20],
            "image_hash": row[21],
        }

    def get_image(self, node_code: str) -> tuple[bytes, str] | None:
        with self._db.lock:
            row = self._db.con.execute(
                "SELECT image_blob, content_type FROM node_floorplan WHERE node_code = ?",
                (node_code,),
            ).fetchone()
        if row is None:
            return None
        return bytes(row[0]), str(row[1])

    def get_schematic(self, node_code: str) -> dict[str, Any] | None:
        with self._db.lock:
            row = self._db.con.execute(
                """
                SELECT node_code, floor_id, grid_cols, grid_rows,
                       zone_x, zone_y, zone_w, zone_h,
                       schematic_w, schematic_h, schematic_blob, updated_at
                FROM node_floorplan
                WHERE node_code = ? AND schematic_blob IS NOT NULL
                """,
                (node_code,),
            ).fetchone()
        if row is None:
            return None
        return {
            "node_code": row[0],
            "floor_id": int(row[1] or 0),
            "grid_cols": int(row[2]),
            "grid_rows": int(row[3]),
            "zone_x": int(row[4]),
            "zone_y": int(row[5]),
            "zone_w": int(row[6]),
            "zone_h": int(row[7]),
            "map_w": int(row[8]),
            "map_h": int(row[9]),
            "bitmap_bytes": bytes(row[10]),
            "updated_at": row[11],
        }

    def delete(self, node_code: str) -> bool:
        with self._db.lock:
            cur = self._db.con.execute(
                "DELETE FROM node_floorplan WHERE node_code = ?",
                (node_code,),
            )
            self._db.con.commit()
            return cur.rowcount > 0
