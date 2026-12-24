"""Cálculo de cuánto hay que comprar y cuánto cuesta en cada tienda."""

import math
import re
from typing import Literal

from pydantic import BaseModel, Field

from tiendas import Producto, normalizar

Unidad = Literal["g", "ml", "un"]


class Ingrediente(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)
    cantidad: float = Field(gt=0, le=100_000)
    unidad: Unidad
    busqueda: str = Field(min_length=1, max_length=60)


class Compra(BaseModel):
    producto: str
    url: str
    imagen: str
    detalle: str
    # Lo que se paga en caja, por la compra mínima que cubre la receta.
    costo: float
    # La parte de ese precio que corresponde a lo que usa la receta.
    usado: float


_MEDIDAS = {
    "kg": ("g", 1000), "kilo": ("g", 1000), "kilos": ("g", 1000),
    "g": ("g", 1), "gr": ("g", 1), "grs": ("g", 1), "gramos": ("g", 1),
    "l": ("ml", 1000), "lt": ("ml", 1000), "litro": ("ml", 1000), "litros": ("ml", 1000),
    "ml": ("ml", 1), "cc": ("ml", 1),
    "un": ("un", 1), "und": ("un", 1), "unid": ("un", 1), "unidad": ("un", 1), "unidades": ("un", 1),
}  # fmt: skip
_PATRON = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(" + "|".join(sorted(_MEDIDAS, key=len, reverse=True)) + r")\b"
)


def contenido(producto: Producto, unidad: Unidad) -> float | None:
    """Cuánto trae un envase (o un kg, si va por peso) en la unidad pedida. None si no se sabe."""
    if producto.por_peso:
        return 1000 if unidad != "un" else None
    for numero, medida in _PATRON.findall(normalizar(producto.nombre)):
        tipo, factor = _MEDIDAS[medida]
        # Para cocinar, 1 ml y 1 g se tratan como equivalentes.
        if (tipo == "un") == (unidad == "un"):
            return float(numero.replace(",", ".")) * factor or None
    return None


def calcular(ingrediente: Ingrediente, producto: Producto, trae: float) -> Compra:
    veces = ingrediente.cantidad / trae
    if producto.por_peso:
        paso = producto.paso_kg or 0.1
        kilos = max(1, math.ceil(round(veces / paso, 6))) * paso
        costo, detalle = kilos * producto.precio, f"{kilos:.2f} kg a S/ {producto.precio:.2f}/kg"
    else:
        envases = max(1, math.ceil(round(veces, 6)))
        costo, detalle = envases * producto.precio, f"{envases} × S/ {producto.precio:.2f}"
    return Compra(
        producto=producto.nombre,
        url=producto.url,
        imagen=producto.imagen,
        detalle=detalle,
        costo=round(costo, 2),
        usado=round(veces * producto.precio, 2),
    )


def mejor_compra(
    ingrediente: Ingrediente, validos: list[tuple[Producto, float | None]]
) -> Compra | None:
    """La compra más barata que cubre la cantidad. Descarta productos sin contenido conocido."""
    compras = [calcular(ingrediente, p, trae) for p, trae in validos if trae and trae > 0]
    return min(compras, key=lambda c: c.costo, default=None)
