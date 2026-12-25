"""API y página web."""

import asyncio
import os
import secrets
import time
from collections.abc import MutableMapping
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

import cocina
from comparador import Compra, Ingrediente, mejor_compra
from tiendas import TIENDAS, buscar_todo

PAGINA = Path(__file__).parent / "web" / "index.html"
VIGENCIA_PRECIOS = 3 * 3600
# Si alguna tienda falló, se vuelve a intentar pronto.
VIGENCIA_CON_FALLAS = 15 * 60


class PedidoReceta(BaseModel):
    plato: str = Field(min_length=2, max_length=80)
    porciones: int = Field(ge=1, le=20)


class PedidoComparar(BaseModel):
    plato: str = Field(min_length=2, max_length=80)
    ingredientes: list[Ingrediente] = Field(min_length=1, max_length=20)


class Comparacion(BaseModel):
    # Por tienda, una compra por ingrediente (None si no se encontró).
    tiendas: dict[str, list[Compra | None]]
    # Tiendas en las que falló alguna búsqueda: sus faltantes pueden ser un error.
    con_fallas: list[str]
    # Tiendas en las que fallaron todas: no respondieron o rechazaron a la app.
    sin_acceso: list[str] = []


def crear_app(cache: MutableMapping | None = None, clave: str | None = None) -> FastAPI:
    """`cache` guarda recetas y precios. Si hay `clave`, la app pide contraseña."""
    memoria = {} if cache is None else cache

    def autorizar(
        datos: Annotated[HTTPBasicCredentials | None, Depends(HTTPBasic(auto_error=False))],
    ) -> None:
        if clave is None:
            return
        if datos is None or not secrets.compare_digest(datos.password.encode(), clave.encode()):
            raise HTTPException(401, "Contraseña incorrecta", {"WWW-Authenticate": "Basic"})

    app = FastAPI(
        title="Comparador de ingredientes",
        dependencies=[Depends(autorizar)],
        docs_url=None, redoc_url=None, openapi_url=None,
    )  # fmt: skip

    @app.get("/")
    def inicio() -> FileResponse:
        return FileResponse(PAGINA)

    @app.post("/api/receta")
    def receta(pedido: PedidoReceta) -> cocina.Receta:
        llave = f"receta:{pedido.plato.strip().lower()}:{pedido.porciones}"
        if guardada := memoria.get(llave):
            return cocina.Receta.model_validate(guardada)
        try:
            nueva = cocina.escribir_receta(pedido.plato, pedido.porciones)
        except cocina.ErrorClaude as e:
            raise HTTPException(502, str(e)) from e
        if not nueva.es_comida or not nueva.ingredientes:
            raise HTTPException(422, "No reconozco ese plato. Prueba con otro nombre.")
        memoria[llave] = nueva.model_dump()
        return nueva

    @app.post("/api/comparar")
    def comparar(pedido: PedidoComparar) -> Comparacion:
        llave = "precios-v2:" + pedido.model_dump_json()
        guardada = memoria.get(llave)
        if guardada:
            anterior = Comparacion.model_validate(guardada["datos"])
            fallo = anterior.con_fallas or anterior.sin_acceso
            if time.time() - guardada["hora"] < (VIGENCIA_CON_FALLAS if fallo else VIGENCIA_PRECIOS):
                return anterior

        candidatos = asyncio.run(buscar_todo([i.busqueda for i in pedido.ingredientes]))
        try:
            validos = cocina.elegir_validos(pedido.plato, pedido.ingredientes, candidatos)
        except cocina.ErrorClaude as e:
            raise HTTPException(502, str(e)) from e
        sin_acceso = [t for t in TIENDAS if all(c is None for c in candidatos[t])]
        resultado = Comparacion(
            tiendas={
                t: [mejor_compra(ing, validos[t][i]) for i, ing in enumerate(pedido.ingredientes)]
                for t in TIENDAS
            },
            con_fallas=[t for t in TIENDAS if None in candidatos[t] and t not in sin_acceso],
            sin_acceso=sin_acceso,
        )
        if len(sin_acceso) < len(TIENDAS):
            memoria[llave] = {"hora": time.time(), "datos": resultado.model_dump()}
        return resultado

    return app


# Para correr en local: uv run uvicorn servidor:app --reload
app = crear_app(clave=os.environ.get("APP_PASSWORD"))
