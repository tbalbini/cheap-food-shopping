"""Búsqueda de productos en cada supermercado.

Solo usa páginas que el robots.txt de cada tienda permite. Vivanda excluye /api/,
por eso se lee su página de búsqueda y no su API.
"""

import asyncio
import json
import re
import unicodedata
from collections.abc import Awaitable, Callable
from urllib.parse import quote

import httpx
from pydantic import BaseModel

MAX_CANDIDATOS = 8
PETICIONES_POR_TIENDA = 3


class Producto(BaseModel):
    nombre: str
    # Precio por kg si por_peso es True; si no, por envase.
    precio: float
    por_peso: bool
    # Compra mínima e incremento en kg (solo si por_peso es True).
    paso_kg: float = 0
    url: str
    imagen: str = ""


class ErrorTienda(Exception):
    """La tienda no respondió o cambió su formato."""


def normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in sin_tildes if not unicodedata.combining(c))


def priorizar(productos: list[Producto], consulta: str) -> list[Producto]:
    """Los productos que mejor coinciden con la consulta, por palabras completas.

    Los buscadores coinciden por fragmentos: "ajo" también devuelve "cajones".
    """
    palabras = [p for p in normalizar(consulta).split() if len(p) > 2]
    patrones = [re.compile(rf"\b{re.escape(re.sub('e?s$', '', p))}(e?s)?\b") for p in palabras]

    def puntaje(producto: Producto) -> tuple[int, bool]:
        nombre = normalizar(producto.nombre)
        faltan = sum(not p.search(nombre) for p in patrones)
        # "Sal de mesa" antes que "Mantequilla con sal".
        return faltan, not (patrones and patrones[0].match(nombre))

    utiles = [p for p in productos if puntaje(p)[0] < max(1, len(patrones))]
    return sorted(utiles, key=puntaje)[:MAX_CANDIDATOS]


# --- Plaza Vea, Wong y Metro (plataforma VTEX) ---


def _miniatura_vtex(sku: dict) -> str:
    imagenes = sku.get("images") or [{}]
    return re.sub(r"(/ids/\d+)(?=/)", r"\1-240-240", imagenes[0].get("imageUrl", ""))


def leer_vtex(datos: list[dict]) -> list[Producto]:
    productos = []
    for p in datos:
        sku = p["items"][0]
        vendedor = next((s for s in sku["sellers"] if s.get("sellerDefault")), sku["sellers"][0])
        oferta = vendedor["commertialOffer"]
        if not oferta["AvailableQuantity"] or not oferta["Price"]:
            continue
        por_peso = sku["measurementUnit"].lower() == "kg"
        productos.append(
            Producto(
                nombre=p["productName"],
                precio=oferta["Price"],
                por_peso=por_peso,
                paso_kg=sku["unitMultiplier"] if por_peso else 0,
                url=p["link"],
                imagen=_miniatura_vtex(sku),
            )
        )
    return productos


def _buscador_vtex(dominio: str):
    async def buscar(cliente: httpx.AsyncClient, consulta: str) -> list[Producto]:
        r = await cliente.get(
            f"https://{dominio}/api/catalog_system/pub/products/search/{quote(consulta)}",
            params={"O": "OrderByTopSaleDESC", "_from": 0, "_to": 49},
        )
        r.raise_for_status()
        return leer_vtex(r.json())

    return buscar


# --- Vivanda ---


def leer_vivanda(html: str) -> list[Producto]:
    trozos = re.findall(r"self\.__next_f\.push\((\[.*?\])\)</script>", html, re.S)
    texto = "".join(t[1] for t in map(json.loads, trozos) if len(t) > 1 and isinstance(t[1], str))
    marca = '"initialProducts":'
    inicio = texto.find(marca)
    if inicio < 0:
        raise ErrorTienda("Vivanda cambió el formato de su página")
    datos, _ = json.JSONDecoder().raw_decode(texto[inicio + len(marca) :])
    productos = []
    for p in datos["products"]:
        if not p["stock"]["available"]:
            continue
        por_peso = p["stockManagement"]["unit"] == "KILOGRAM"
        enlace = p["seo"]["permalink"]
        productos.append(
            Producto(
                nombre=p["name"],
                precio=p["pricing"]["finalPrice"]["amount"],
                por_peso=por_peso,
                paso_kg=p["stockManagement"]["quantity"] if por_peso else 0,
                url=f"https://www.vivanda.com.pe/{enlace}/p",
                imagen=(p.get("images") or [{}])[0].get("url", ""),
            )
        )
    return productos


async def _buscar_vivanda(cliente: httpx.AsyncClient, consulta: str) -> list[Producto]:
    r = await cliente.get(f"https://www.vivanda.com.pe/{quote(consulta)}")
    r.raise_for_status()
    return leer_vivanda(r.text)


# --- Tottus ---


# El mismo tamaño que usa su página de resultados.
MINIATURA_TOTTUS = "/width=240,height=240,quality=70,format=webp,fit=pad"


def leer_tottus(html: str) -> list[Producto]:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        raise ErrorTienda("Tottus cambió el formato de su página")
    resultados = json.loads(m[1])["props"]["pageProps"].get("results") or []
    productos = []
    for p in resultados:
        # Se ignora cmrPrice: exige pagar con la tarjeta de la tienda.
        precios = [
            float(x["price"][0].replace(",", ""))
            for x in p["prices"]
            if not x["crossed"] and x["type"] != "cmrPrice"
        ]
        if not precios:
            continue
        medidas = p.get("measurements") or {}
        por_peso = medidas.get("unit") == "KG"
        nombre, formato = p["displayName"], medidas.get("format") or ""
        if formato and normalizar(formato) not in normalizar(nombre):
            nombre = f"{nombre} ({formato})"
        productos.append(
            Producto(
                nombre=nombre,
                precio=min(precios),
                por_peso=por_peso,
                paso_kg=(medidas.get("minSaleQty") or 1) if por_peso else 0,
                url=p["url"],
                imagen=(p.get("mediaUrls") or [""])[0].replace("/public", MINIATURA_TOTTUS),
            )
        )
    return productos


async def _buscar_tottus(cliente: httpx.AsyncClient, consulta: str) -> list[Producto]:
    r = await cliente.get("https://www.tottus.com.pe/tottus-pe/buscar", params={"Ntt": consulta})
    r.raise_for_status()
    return leer_tottus(r.text)


Buscador = Callable[[httpx.AsyncClient, str], Awaitable[list[Producto]]]

TIENDAS: dict[str, Buscador] = {
    "Plaza Vea": _buscador_vtex("www.plazavea.com.pe"),
    "Wong": _buscador_vtex("www.wong.pe"),
    "Metro": _buscador_vtex("www.metro.pe"),
    "Vivanda": _buscar_vivanda,
    "Tottus": _buscar_tottus,
}


async def buscar_todo(consultas: list[str]) -> dict[str, list[list[Producto] | None]]:
    """Por tienda, los candidatos de cada consulta. None significa que la búsqueda falló.

    Si una tienda rechaza a la app (403 o 429), no se le hacen más consultas en esta búsqueda.
    """
    rechazos: set[str] = set()
    limites = {t: asyncio.Semaphore(PETICIONES_POR_TIENDA) for t in TIENDAS}

    async with httpx.AsyncClient(timeout=25, follow_redirects=True) as cliente:

        async def una(tienda: str, consulta: str) -> list[Producto] | None:
            async with limites[tienda]:
                if tienda in rechazos:
                    return None
                try:
                    encontrados = await TIENDAS[tienda](cliente, consulta)
                except (httpx.HTTPError, ErrorTienda, ValueError, KeyError, IndexError, TypeError) as e:
                    if isinstance(e, httpx.HTTPStatusError) and e.response.status_code in (403, 429):
                        rechazos.add(tienda)
                    print(f"[{tienda}] falló la búsqueda '{consulta}': {e!r}")
                    return None
            return priorizar(encontrados, consulta)

        filas = await asyncio.gather(
            *(asyncio.gather(*(una(t, c) for c in consultas)) for t in TIENDAS)
        )
    return dict(zip(TIENDAS, filas))
