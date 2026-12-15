from fastapi import Request

from app.negocio.catalogo_sensores import ServicioCatalogoSensores
from app.negocio.conectividad import ServicioConectividad
from app.negocio.graficas import ServicioGraficas
from app.negocio.ingesta import ServicioIngesta
from app.negocio.plano import ServicioPlano
from app.negocio.registro_nodo import ServicioRegistro


def get_ingesta(request: Request) -> ServicioIngesta:
    return request.app.state.contenedor.ingesta


def get_graficas(request: Request) -> ServicioGraficas:
    return request.app.state.contenedor.graficas


def get_registro(request: Request) -> ServicioRegistro:
    return request.app.state.contenedor.registro


def get_conectividad(request: Request) -> ServicioConectividad:
    return request.app.state.contenedor.conectividad


def get_plano(request: Request) -> ServicioPlano:
    return request.app.state.contenedor.plano


def get_catalogo_sensores(request: Request) -> ServicioCatalogoSensores:
    return request.app.state.contenedor.catalogo_sensores
