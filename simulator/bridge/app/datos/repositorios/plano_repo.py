"""Persistencia local del plano del piso y su grilla de zona en bridge_local.db."""

from __future__ import annotations

from typing import Any

from app.datos.db import Database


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
        with self._db.lock:
            self._db.con.execute(
                """
                INSERT INTO node_floorplan (
                    node_code, filename, content_type, image_blob, width, height, updated_at,
                    schematic_w, schematic_h, schematic_blob
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    synced = 0,
                    sync_error = NULL
                """,
                (
                    node_code, filename, content_type, image_blob, width, height, updated_at,
                    schematic_w, schematic_h, schematic_blob,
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
        with self._db.lock:
            cur = self._db.con.execute(
                """
                UPDATE node_floorplan
                SET grid_cols = ?, grid_rows = ?, zone_x = ?, zone_y = ?,
                    zone_w = ?, zone_h = ?, updated_at = ?
                WHERE node_code = ?
                """,
                (grid_cols, grid_rows, zone_x, zone_y, zone_w, zone_h, updated_at, node_code),
            )
            self._db.con.commit()
            return cur.rowcount > 0

    def get_metadata(self, node_code: str) -> dict[str, Any] | None:
        with self._db.lock:
            row = self._db.con.execute(
                """
                SELECT node_code, filename, content_type, width, height,
                       grid_cols, grid_rows, zone_x, zone_y, zone_w, zone_h, updated_at,
                       floor_id, synced, synced_at, sync_error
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
