"""Estado de la conexión del bridge a la red. Público, como /health: no expone secretos."""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.negocio.conectividad import ServicioConectividad
from app.presentacion.dependencias import get_conectividad

router = APIRouter()


class RedIn(BaseModel):
    online: bool


@router.get("/api/conectividad")
async def conectividad(servicio: ServicioConectividad = Depends(get_conectividad)) -> dict[str, Any]:
    # El sondeo a REST es E/S bloqueante: va fuera del event loop.
    return await asyncio.to_thread(servicio.estado)


@router.post("/api/red")
async def cambiar_red(
    cuerpo: RedIn,
    servicio: ServicioConectividad = Depends(get_conectividad),
) -> dict[str, Any]:
    """Simula pérdida o recuperación de Wi-Fi/red en este bridge (manteniendo LoRa activo)."""
    estado = await asyncio.to_thread(servicio.establecer_red, cuerpo.online)
    return {"ok": True, "online": cuerpo.online, "conectividad": estado}
