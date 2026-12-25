import asyncio

import httpx

import tiendas


def test_no_insiste_si_la_tienda_rechaza(monkeypatch):
    pedidos = []

    async def rechaza(cliente, consulta):
        pedidos.append(consulta)
        await asyncio.sleep(0)
        peticion = httpx.Request("GET", "https://x")
        raise httpx.HTTPStatusError("no", request=peticion, response=httpx.Response(403, request=peticion))

    async def responde(cliente, consulta):
        return [tiendas.Producto(nombre=consulta, precio=1, por_peso=False, url="https://x")]

    monkeypatch.setattr(tiendas, "TIENDAS", {"Cerrada": rechaza, "Abierta": responde})
    r = asyncio.run(tiendas.buscar_todo([f"producto {n}" for n in range(12)]))
    assert r["Cerrada"] == [None] * 12
    assert len(pedidos) <= tiendas.PETICIONES_POR_TIENDA
    assert all(r["Abierta"])
