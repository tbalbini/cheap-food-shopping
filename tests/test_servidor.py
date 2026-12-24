import pytest
from fastapi.testclient import TestClient

import cocina
import servidor
from comparador import Ingrediente
from tiendas import TIENDAS, Producto

ARROZ = Ingrediente(nombre="Arroz", cantidad=500, unidad="g", busqueda="arroz")
PEDIDO = {"plato": "arroz", "ingredientes": [ARROZ.model_dump()]}


@pytest.fixture
def busquedas(monkeypatch):
    """Reemplaza tiendas y Claude; Tottus falla siempre que `fallar` lo contenga."""
    control = {"veces": 0, "fallar": set()}

    async def buscar(consultas):
        control["veces"] += 1
        p = Producto(nombre="Arroz 750g", precio=4.5, por_peso=False, url="https://x")
        return {t: [None if t in control["fallar"] else [p]] for t in TIENDAS}

    monkeypatch.setattr(servidor, "buscar_todo", buscar)
    monkeypatch.setattr(
        cocina, "_preguntar", lambda *_: cocina.Seleccion(validos=[0, 1, 2, 999], contenidos=[])
    )
    return control


def test_pide_clave():
    cliente = TestClient(servidor.crear_app(clave="secreta"))
    assert cliente.get("/").status_code == 401
    assert cliente.post("/api/receta", json={"plato": "ceviche", "porciones": 2}).status_code == 401
    assert cliente.get("/", auth=("x", "otra")).status_code == 401
    assert cliente.get("/", auth=("x", "secreta")).status_code == 200


def test_compara_y_guarda_en_cache(busquedas):
    cliente = TestClient(servidor.crear_app())
    r = cliente.post("/api/comparar", json=PEDIDO).json()
    assert r["tiendas"]["Plaza Vea"][0]["costo"] == 4.5
    assert r["tiendas"]["Tottus"] == [None]  # Claude no validó su producto
    assert cliente.post("/api/comparar", json=PEDIDO).json() == r
    assert busquedas["veces"] == 1


def test_no_guarda_resultados_con_fallas(busquedas):
    busquedas["fallar"] = {"Tottus"}
    cliente = TestClient(servidor.crear_app())
    assert cliente.post("/api/comparar", json=PEDIDO).json()["con_fallas"] == ["Tottus"]
    cliente.post("/api/comparar", json=PEDIDO)
    assert busquedas["veces"] == 2


def test_texto_que_no_es_comida(monkeypatch):
    vacia = cocina.Receta(es_comida=False, plato="", ingredientes=[])
    monkeypatch.setattr(cocina, "_preguntar", lambda *_: vacia)
    r = TestClient(servidor.crear_app()).post("/api/receta", json={"plato": "silla", "porciones": 2})
    assert r.status_code == 422
