import pytest

from comparador import Ingrediente, contenido, mejor_compra
from tiendas import Producto, leer_tottus, leer_vtex, priorizar


def envase(nombre, precio=1.0):
    return Producto(nombre=nombre, precio=precio, por_peso=False, url="https://x")


def a_granel(precio, paso):
    return Producto(nombre="Cebolla x kg", precio=precio, por_peso=True, paso_kg=paso, url="https://x")


def ingrediente(cantidad, unidad="g"):
    return Ingrediente(nombre="x", cantidad=cantidad, unidad=unidad, busqueda="x")


@pytest.mark.parametrize(
    "nombre, unidad, esperado",
    [
        ("Arroz Extra COSTEÑO Bolsa 750g", "g", 750),
        ("Arroz Extra BELL'S Bolsa 5Kg", "g", 5000),
        ("Aceite Vegetal PRIMOR Botella 1.8L", "ml", 1800),
        ("Aceite Primor Botella 900 ml", "g", 900),
        ("Sillao Kikko 0,5 Lt", "ml", 500),
        ("Huevos Pardos 15un", "un", 15),
        ("Huevos La Calera Bandeja 30 Unidades", "un", 30),
        ("Cebollita China Tottus (Unidad)", "g", None),
        ("Huevos Pardos 1kg", "un", None),
        ("Arroz 100 granos", "g", None),
    ],
)
def test_contenido(nombre, unidad, esperado):
    assert contenido(envase(nombre), unidad) == esperado


def test_a_granel_respeta_el_minimo_y_el_paso():
    assert mejor_compra(ingrediente(200), [(a_granel(10, 0.35), 1000)]).costo == 3.5
    assert mejor_compra(ingrediente(400), [(a_granel(10, 0.35), 1000)]).costo == 7.0
    assert mejor_compra(ingrediente(600), [(a_granel(10, 0.3), 1000)]).costo == 6.0


def test_compra_envases_completos_y_elige_lo_mas_barato():
    opciones = [(envase("chico 250g", 2), 250), (envase("grande 1kg", 5), 1000)]
    assert mejor_compra(ingrediente(500), opciones).costo == 4
    assert mejor_compra(ingrediente(800), opciones).costo == 5


def test_separa_lo_que_pagas_de_lo_que_usas():
    compra = mejor_compra(ingrediente(600), [(a_granel(100, 1.6), 1000)])
    assert (compra.costo, compra.usado) == (160, 60)


def test_sin_opciones_o_sin_contenido_no_hay_compra():
    assert mejor_compra(ingrediente(1), []) is None
    assert mejor_compra(ingrediente(1), [(envase("?"), None)]) is None


def test_priorizar_pone_primero_lo_que_coincide():
    orden = priorizar([envase("Shampoo cebolla"), envase("Cebollas Rojas 1kg")], "cebolla roja")
    assert orden[0].nombre == "Cebollas Rojas 1kg"


def test_priorizar_ignora_fragmentos_de_palabra():
    productos = [envase("Escritorio 2 Cajones"), envase("Mantequilla con ajo"), envase("Ajos Pelados 150g")]
    nombres = [p.nombre for p in priorizar(productos, "ajo")]
    assert nombres == ["Ajos Pelados 150g", "Mantequilla con ajo"]


def test_vtex_descarta_agotados():
    def item(cantidad):
        oferta = {"Price": 5.79, "AvailableQuantity": cantidad}
        return {
            "productName": "Cebolla", "link": "https://x",
            "items": [{"measurementUnit": "kg", "unitMultiplier": 0.35,
                       "sellers": [{"sellerDefault": True, "commertialOffer": oferta}]}],
        }  # fmt: skip

    productos = leer_vtex([item(0), item(3)])
    assert len(productos) == 1
    assert productos[0].por_peso and productos[0].paso_kg == 0.35


def test_tottus_ignora_precio_con_tarjeta_y_precio_tachado():
    html = """<script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":{"results":[
      {"displayName":"Arroz","url":"https://x","measurements":{"format":"Bolsa 5 kg","unit":"UN"},"prices":[
        {"type":"cmrPrice","crossed":false,"price":["20"]},
        {"type":"internetPrice","crossed":false,"price":["1,024.50"]},
        {"type":"normalPrice","crossed":true,"price":["10"]}]}]}}}</script>"""
    (arroz,) = leer_tottus(html)
    assert arroz.precio == 1024.5
    assert arroz.nombre == "Arroz (Bolsa 5 kg)"
