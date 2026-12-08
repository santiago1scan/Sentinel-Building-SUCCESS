"""Endpoints del plano local del piso y su zona en grilla (almacenados en bridge_local.db)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.negocio.conectividad import ServicioConectividad
from app.negocio.plano import ServicioPlano
from app.presentacion.dependencias import get_conectividad, get_plano

router = APIRouter(prefix="/api/plano", tags=["plano"])


def _exigir_conexion_backend(conectividad: ServicioConectividad) -> None:
    estado = conectividad.estado()
    rest_ok = bool((estado.get("canales") or {}).get("rest", {}).get("conectado") is True)
    if not rest_ok:
        raise HTTPException(
            status_code=409,
            detail="El nodo debe estar registrado y conectado al backend antes de subir o editar el plano.",
        )


class CeldaBody(BaseModel):
    row: int = Field(..., ge=0, le=99)
    col: int = Field(..., ge=0, le=99)


class ZonaGrillaBody(BaseModel):
    cells: list[CeldaBody] | None = None
    grid_cols: int | None = Field(default=None, ge=1, le=100)
    grid_rows: int | None = Field(default=None, ge=1, le=100)
    zone_x: int | None = Field(default=None, ge=0)
    zone_y: int | None = Field(default=None, ge=0)
    zone_w: int | None = Field(default=None, ge=1)
    zone_h: int | None = Field(default=None, ge=1)


@router.get("")
def obtener_plano(plano: ServicioPlano = Depends(get_plano)) -> dict[str, Any]:
    return plano.metadata()


@router.get("/imagen")
def obtener_imagen_plano(plano: ServicioPlano = Depends(get_plano)) -> Response:
    resultado = plano.imagen()
    if resultado is None:
        raise HTTPException(status_code=404, detail="Este bridge todavía no tiene plano guardado.")
    contenido, content_type = resultado
    return Response(
        content=contenido,
        media_type=content_type,
        headers={"Cache-Control": "no-store"},
    )


def _extraer_bearer(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return None


@router.put("")
async def subir_plano(
    request: Request,
    plano: ServicioPlano = Depends(get_plano),
    conectividad: ServicioConectividad = Depends(get_conectividad),
) -> dict[str, Any]:
    _exigir_conexion_backend(conectividad)
    datos = await request.body()
    nombre = request.headers.get("X-Filename", "plano.jpg")
    try:
        meta = plano.guardar_imagen(datos, nombre)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    bearer = _extraer_bearer(request)
    if bearer:
        meta = plano.sincronizar_subida(bearer)
    return meta


@router.post("/sincronizar")
def sincronizar_plano(
    request: Request,
    plano: ServicioPlano = Depends(get_plano),
    conectividad: ServicioConectividad = Depends(get_conectividad),
) -> dict[str, Any]:
    _exigir_conexion_backend(conectividad)
    bearer = _extraer_bearer(request)
    if not bearer:
        raise HTTPException(
            status_code=401,
            detail="Inicia sesión con Firebase para sincronizar el plano con el frontend grande.",
        )
    try:
        return plano.sincronizar(bearer)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/zona")
def guardar_zona(
    request: Request,
    body: ZonaGrillaBody,
    plano: ServicioPlano = Depends(get_plano),
    conectividad: ServicioConectividad = Depends(get_conectividad),
) -> dict[str, Any]:
    _exigir_conexion_backend(conectividad)
    bearer = _extraer_bearer(request)
    try:
        if body.cells is not None:
            return plano.guardar_celdas(
                [{"row": c.row, "col": c.col} for c in body.cells],
                bearer_token=bearer,
            )
        if None in (body.grid_cols, body.grid_rows, body.zone_x, body.zone_y, body.zone_w, body.zone_h):
            raise ValueError("Debes enviar `cells` con las celdas seleccionadas de la zona.")
        return plano.guardar_zona(
            grid_cols=body.grid_cols,
            grid_rows=body.grid_rows,
            zone_x=body.zone_x,
            zone_y=body.zone_y,
            zone_w=body.zone_w,
            zone_h=body.zone_h,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("")
def eliminar_plano(
    request: Request,
    plano: ServicioPlano = Depends(get_plano),
    conectividad: ServicioConectividad = Depends(get_conectividad),
) -> dict[str, Any]:
    _exigir_conexion_backend(conectividad)
    bearer = _extraer_bearer(request)
    try:
        eliminado = plano.eliminar_sincronizado(bearer_token=bearer)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "deleted": eliminado, **plano.metadata()}
