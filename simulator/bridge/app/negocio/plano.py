"""Servicio de negocio para el plano del piso y su zona en grilla (almacenado en SQLite local)."""

from __future__ import annotations

import io
import struct
from typing import Any

from app.core.tiempo import now_utc
from app.datos.canales.consulta_client import ConsultaClient, ConsultaError
from app.datos.repositorios.plano_repo import PlanoRepo
from app.datos.repositorios.registro_repo import RegistroRepo

MAX_JPG_BYTES = 5 * 1024 * 1024
SCHEMATIC_W = 32
SCHEMATIC_H = 24
SCHEMATIC_BYTES = (SCHEMATIC_W * SCHEMATIC_H) // 8  # 96 bytes


def _fallback_perimeter_bitmap(map_w: int = SCHEMATIC_W, map_h: int = SCHEMATIC_H) -> bytes:
    """Contorno rectangular mínimo si no se puede decodificar la imagen (ej. JPEG sintético en tests)."""
    bits = bytearray((map_w * map_h + 7) // 8)
    for y in range(map_h):
        for x in range(map_w):
            if x == 0 or y == 0 or x == map_w - 1 or y == map_h - 1:
                idx = y * map_w + x
                bits[idx // 8] |= 1 << (7 - (idx % 8))
    return bytes(bits)


def extract_schematic_walls(
    data: bytes,
    *,
    map_w: int = SCHEMATIC_W,
    map_h: int = SCHEMATIC_H,
) -> bytes:
    """Convierte el plano JPG en una matriz esquemática de 1 bit por celda (1=pared, 0=vacío).

    Para 32x24 genera exactamente 96 bytes (6 chunks LoRa de 16 bytes).
    """
    try:
        from PIL import Image
    except ImportError:
        return _fallback_perimeter_bitmap(map_w, map_h)

    try:
        with Image.open(io.BytesIO(data)) as raw_img:
            gray = raw_img.convert("L")
            # Reducimos preservando líneas oscuras: tomamos el mínimo en bloques antes de llegar a 32x24.
            resized = gray.resize((map_w, map_h), Image.Resampling.BOX)
            pixels = list(resized.getdata())
    except Exception:
        return _fallback_perimeter_bitmap(map_w, map_h)

    if not pixels:
        return _fallback_perimeter_bitmap(map_w, map_h)

    # Umbral adaptativo: píxeles más oscuros que el promedio - margen (o < 165) se marcan como pared.
    mean_lum = sum(pixels) / len(pixels)
    threshold = min(175.0, mean_lum * 0.78)
    bits = bytearray((map_w * map_h + 7) // 8)
    wall_count = 0
    for idx, lum in enumerate(pixels):
        if lum < threshold:
            bits[idx // 8] |= 1 << (7 - (idx % 8))
            wall_count += 1

    # Si la imagen es uniforme (sin contraste), devolvemos al menos el perímetro del plano.
    if wall_count == 0 or wall_count == len(pixels):
        return _fallback_perimeter_bitmap(map_w, map_h)
    return bytes(bits)
_SOF_MARKERS = {
    0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
    0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
}


def jpeg_dimensions(data: bytes) -> tuple[int | None, int | None]:
    """Extrae (width, height) de un JPEG sin dependencias externas."""
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return None, None
    i = 2
    n = len(data)
    while i < n:
        while i < n and data[i] != 0xFF:
            i += 1
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1
        if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
            continue
        if i + 2 > n:
            break
        seg_len = struct.unpack("!H", data[i : i + 2])[0]
        if seg_len < 2 or i + seg_len > n:
            break
        if marker in _SOF_MARKERS and seg_len >= 7:
            height, width = struct.unpack("!HH", data[i + 3 : i + 7])
            return int(width), int(height)
        i += seg_len
    return None, None


class ServicioPlano:
    def __init__(
        self,
        repo: PlanoRepo,
        nodo: str,
        *,
        consulta: ConsultaClient | None = None,
        registro_repo: RegistroRepo | None = None,
    ) -> None:
        self._repo = repo
        self.nodo = nodo
        self._consulta = consulta
        self._registro_repo = registro_repo

    def metadata(self) -> dict[str, Any]:
        meta = self._repo.get_metadata(self.nodo)
        if meta is None:
            return {
                "has_plan": False,
                "node_code": self.nodo,
                "filename": None,
                "width": None,
                "height": None,
                "grid_cols": 6,
                "grid_rows": 4,
                "zone_x": 0,
                "zone_y": 0,
                "zone_w": 2,
                "zone_h": 2,
                "image_url": None,
                "updated_at": None,
                "floor_id": None,
                "synced": False,
                "synced_at": None,
                "sync_error": None,
            }
        return {
            "has_plan": True,
            **meta,
            "image_url": f"/api/plano/imagen?v={meta['updated_at']}",
        }

    def guardar_imagen(self, data: bytes, filename: str = "plano.jpg") -> dict[str, Any]:
        if not data:
            raise ValueError("El archivo está vacío.")
        if len(data) > MAX_JPG_BYTES:
            raise ValueError("La imagen supera el límite máximo de 5 MB.")
        if data[:3] != b"\xff\xd8\xff":
            raise ValueError("Solo se permiten imágenes JPEG válidas (.jpg).")
        clean_name = (filename or "plano.jpg").strip().split("/")[-1].split("\\")[-1]
        if not clean_name.lower().endswith((".jpg", ".jpeg")):
            clean_name = "plano.jpg"

        width, height = jpeg_dimensions(data)
        schematic_blob = extract_schematic_walls(data, map_w=SCHEMATIC_W, map_h=SCHEMATIC_H)
        self._repo.save_image(
            node_code=self.nodo,
            filename=clean_name,
            content_type="image/jpeg",
            image_blob=data,
            width=width,
            height=height,
            updated_at=now_utc(),
            schematic_w=SCHEMATIC_W,
            schematic_h=SCHEMATIC_H,
            schematic_blob=schematic_blob,
        )
        return self.metadata()

    def esquema_lora(self) -> dict[str, Any] | None:
        """Devuelve la matriz esquemática 32x24 (96 B) + zona lista para enviar por LoRa."""
        return self._repo.get_schematic(self.nodo)

    def guardar_zona(
        self,
        *,
        grid_cols: int,
        grid_rows: int,
        zone_x: int,
        zone_y: int,
        zone_w: int,
        zone_h: int,
    ) -> dict[str, Any]:
        if not (1 <= grid_cols <= 20 and 1 <= grid_rows <= 20):
            raise ValueError("La grilla debe tener entre 1 y 20 columnas/filas.")
        if zone_x < 0 or zone_y < 0 or zone_w < 1 or zone_h < 1:
            raise ValueError("Las coordenadas de la zona son inválidas.")
        if zone_x + zone_w > grid_cols or zone_y + zone_h > grid_rows:
            raise ValueError("La zona se sale de los límites de la grilla.")
        ok = self._repo.save_zone(
            node_code=self.nodo,
            grid_cols=grid_cols,
            grid_rows=grid_rows,
            zone_x=zone_x,
            zone_y=zone_y,
            zone_w=zone_w,
            zone_h=zone_h,
            updated_at=now_utc(),
        )
        if not ok:
            raise ValueError("Primero debes subir una imagen de plano antes de guardar la zona.")
        return self.metadata()

    def _resolver_floor_id(self, bearer_token: str, zone_id: int | None = None) -> int | None:
        if self._consulta is None or not self._consulta.configurado:
            return None
        resolved_zone = zone_id
        if resolved_zone is None and self._registro_repo is not None:
            reg = self._registro_repo.obtener(self.nodo)
            if reg is not None:
                resolved_zone = int(reg["zone_id"])
        if resolved_zone is None:
            return None
        zona = self._consulta.obtener_zona(resolved_zone, bearer_token)
        fid = zona.get("floor_id")
        return int(fid) if fid is not None else None

    def sincronizar_subida(self, bearer_token: str, *, zone_id: int | None = None) -> dict[str, Any]:
        """Sube el plano local del bridge a monolito-consulta (PUT /floors/{floor_id}/floorplan)."""
        imagen = self._repo.get_image(self.nodo)
        meta = self._repo.get_metadata(self.nodo)
        if imagen is None or meta is None:
            return self.metadata()
        if self._consulta is None or not self._consulta.configurado:
            self._repo.mark_sync(
                node_code=self.nodo, floor_id=None, synced=False,
                synced_at=None, sync_error="Sin URL de monolito-consulta configurada.",
            )
            return self.metadata()
        try:
            floor_id = self._resolver_floor_id(bearer_token, zone_id=zone_id)
            if floor_id is None:
                self._repo.mark_sync(
                    node_code=self.nodo, floor_id=None, synced=False,
                    synced_at=None, sync_error="Registra primero el nodo en /perfil para conocer su piso.",
                )
                return self.metadata()
            self._consulta.subir_plano_piso(floor_id, imagen[0], meta["filename"], bearer_token)
            self._repo.mark_sync(
                node_code=self.nodo, floor_id=floor_id, synced=True,
                synced_at=now_utc(), sync_error=None,
            )
        except ConsultaError as exc:
            self._repo.mark_sync(
                node_code=self.nodo, floor_id=meta.get("floor_id"), synced=False,
                synced_at=None, sync_error=exc.mensaje,
            )
        return self.metadata()

    def sincronizar_descarga(self, bearer_token: str, *, zone_id: int | None = None) -> dict[str, Any]:
        """Descarga el plano actual desde monolito-consulta y lo guarda en bridge_local.db."""
        if self._consulta is None or not self._consulta.configurado:
            raise ValueError("Sin URL de monolito-consulta configurada.")
        try:
            floor_id = self._resolver_floor_id(bearer_token, zone_id=zone_id)
            if floor_id is None:
                raise ValueError("Registra primero el nodo en /perfil para conocer su piso.")
            datos = self._consulta.descargar_plano_piso(floor_id, bearer_token)
        except ConsultaError as exc:
            raise ValueError(f"No se pudo descargar el plano: {exc.mensaje}") from exc
        if datos is None:
            raise ValueError("El piso todavía no tiene un plano cargado en el frontend grande.")
        self.guardar_imagen(datos, f"floor_{floor_id}.jpg")
        self._repo.mark_sync(
            node_code=self.nodo, floor_id=floor_id, synced=True,
            synced_at=now_utc(), sync_error=None,
        )
        return self.metadata()

    def sincronizar(self, bearer_token: str, *, zone_id: int | None = None) -> dict[str, Any]:
        """Si hay plano local lo sube al backend; si no hay plano local, lo descarga del backend."""
        if self._repo.get_image(self.nodo) is not None:
            return self.sincronizar_subida(bearer_token, zone_id=zone_id)
        return self.sincronizar_descarga(bearer_token, zone_id=zone_id)

    def imagen(self) -> tuple[bytes, str] | None:
        return self._repo.get_image(self.nodo)

    def eliminar(self) -> bool:
        return self._repo.delete(self.nodo)
