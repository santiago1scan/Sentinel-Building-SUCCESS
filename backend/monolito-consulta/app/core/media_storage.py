"""Local storage for building photos and floor plans (strictly .jpg, max 5 MB, optional HD check)."""
import struct
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.core.config import settings
from app.core.exceptions import (
    BadRequestError,
    PayloadTooLargeError,
    UnprocessableEntityError,
    UnsupportedMediaTypeError,
)

CHUNK_SIZE = 64 * 1024
JPEG_MAGIC = b"\xff\xd8\xff"
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/jpg"}
MIN_HD_LONG = 1280
MIN_HD_SHORT = 720
_SOF_MARKERS = {
    0xC0, 0xC1, 0xC2, 0xC3,
    0xC5, 0xC6, 0xC7,
    0xC9, 0xCA, 0xCB,
    0xCD, 0xCE, 0xCF,
}


def parse_jpeg_dimensions(data: bytes) -> tuple[int, int]:
    """Read (width, height) from a JPEG byte stream by scanning SOF markers."""
    if not data.startswith(JPEG_MAGIC):
        raise UnsupportedMediaTypeError("El contenido del archivo no corresponde a una imagen .jpg válida")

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

        # Standalone markers without length
        if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
            if marker == 0xD9:
                break
            continue

        if i + 2 > n:
            break
        seg_len = struct.unpack(">H", data[i : i + 2])[0]
        if seg_len < 2 or i + seg_len > n:
            break

        if marker in _SOF_MARKERS:
            if i + 7 > n:
                break
            height, width = struct.unpack(">HH", data[i + 3 : i + 7])
            if width <= 0 or height <= 0:
                break
            return width, height

        if marker == 0xDA:  # Start of Scan (image data follows)
            break
        i += seg_len

    raise UnsupportedMediaTypeError("No se pudieron leer las dimensiones de la imagen .jpg")


async def save_jpg(
    file: UploadFile,
    subdir: str,
    entity_id: int,
    *,
    min_hd: bool = False,
) -> tuple[str, int, int]:
    """Validate and save an uploaded .jpg file; returns (relative_path, width, height)."""
    filename = (file.filename or "").strip()
    if Path(filename).suffix.lower() != ".jpg":
        raise UnsupportedMediaTypeError("Solo se permiten archivos con extensión .jpg")

    if file.content_type and file.content_type.lower() not in ALLOWED_CONTENT_TYPES:
        raise UnsupportedMediaTypeError("El archivo debe ser una imagen JPEG (.jpg)")

    max_bytes = settings.max_upload_bytes
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise PayloadTooLargeError("El archivo supera el límite máximo de 5 MB")
        chunks.append(chunk)

    if total == 0:
        raise BadRequestError("El archivo está vacío")

    data = b"".join(chunks)
    width, height = parse_jpeg_dimensions(data)

    if min_hd and (max(width, height) < MIN_HD_LONG or min(width, height) < MIN_HD_SHORT):
        raise UnprocessableEntityError(
            f"El plano debe tener resolución mínima HD ({MIN_HD_LONG}x{MIN_HD_SHORT} px); "
            f"se recibió {width}x{height} px"
        )

    base_dir = Path(settings.upload_dir).resolve()
    target_dir = (base_dir / subdir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    rel_path = f"{subdir}/{entity_id}_{uuid.uuid4().hex}.jpg"
    dest = (base_dir / rel_path).resolve()
    if base_dir not in dest.parents:
        raise BadRequestError("Ruta de archivo inválida")

    dest.write_bytes(data)
    return rel_path, width, height


def resolve_media_path(rel_path: str | None) -> Path | None:
    """Return the absolute path if it exists inside upload_dir, else None."""
    if not rel_path:
        return None
    base_dir = Path(settings.upload_dir).resolve()
    full_path = (base_dir / rel_path).resolve()
    if base_dir not in full_path.parents or not full_path.is_file():
        return None
    return full_path


def delete_media(rel_path: str | None) -> None:
    """Best-effort delete of a stored image file."""
    path = resolve_media_path(rel_path)
    if path is not None:
        path.unlink(missing_ok=True)
