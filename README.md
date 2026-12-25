# ¿Dónde cocino más barato?

Escribes un plato, como «lomo saltado», y la app arma la lista de ingredientes, busca sus precios en cinco supermercados de Perú y te dice dónde te sale más barato comprarlos.

Compara **Plaza Vea, Wong, Metro, Vivanda y Tottus**.

![Resultado para un ceviche de cuatro porciones: Plaza Vea es la tienda más barata con la lista completa, con S/ 67.36](docs/escritorio.jpg)

<p align="center">
  <img src="docs/celular-resultado.jpg" width="300" alt="La búsqueda y el resultado en un celular">
  &nbsp;&nbsp;
  <img src="docs/celular-lista.jpg" width="300" alt="La lista de compras de una tienda en un celular">
</p>

<sub>Capturas con precios del 24 de diciembre de 2026.</sub>

## Qué hace

- **Arma la lista de compras** para las porciones que pidas, con nombres de productos peruanos.
- **Compara lo que pagarías en caja**: cuenta envases completos y pesos mínimos, no solo el precio por kilo.
- **Separa lo que usas de lo que te sobra**, porque una botella de aceite dura más que una receta.
- **Compara listas equivalentes**: solo pueden ganar las tiendas a las que les faltan menos productos.
- **Recalcula al instante** cuando desmarcas lo que ya tienes en casa.
- **Muestra fotos** de cada producto y del plato terminado.

## Arquitectura

```mermaid
flowchart TD
    U["<b>Navegador</b><br/>web/index.html"]
    F["<b>Wikipedia</b><br/>Wikimedia Commons"]
    S["<b>Servidor FastAPI en Modal</b><br/>app.py y servidor.py"]
    D[("<b>Caché</b><br/>modal.Dict")]
    C["<b>Claude</b><br/>cocina.py"]
    T["<b>5 supermercados</b><br/>tiendas.py"]

    U -->|"foto del plato"| F
    U -->|"plato y porciones"| S
    S <-->|"recetas y precios"| D
    S -->|"escribir receta y<br/>filtrar productos"| C
    S -->|"buscar productos<br/>y precios"| T
```

Los precios de Plaza Vea, Wong y Metro salen de la API de catálogo de VTEX, la plataforma que usan sus webs. Los de Vivanda y Tottus se leen de sus páginas de búsqueda. La API key y la contraseña se guardan en un Secret de Modal, fuera del código.

Las fotos de productos las carga el navegador directamente desde cada supermercado. La foto del plato también se pide desde ahí, porque Wikipedia rechazó las consultas hechas desde Modal.

## Cómo funciona una búsqueda

```mermaid
sequenceDiagram
    actor P as Persona
    participant N as Navegador
    participant S as Servidor
    participant C as Claude
    participant T as Supermercados
    participant W as Wikipedia

    P->>N: Lomo saltado, 4 porciones
    N->>S: POST /api/receta
    S->>C: ¿Qué hay que comprar?
    C-->>S: Ingredientes y cantidades
    S-->>N: Lista de ingredientes
    par Precios
        N->>S: POST /api/comparar
        S->>T: Una búsqueda por ingrediente y tienda
        T-->>S: Productos, precios y fotos
        S->>C: ¿Cuáles sirven para este plato?
        C-->>S: Productos válidos
        S->>S: Elegir la compra más barata
        S-->>N: Comparación por tienda
    and Foto del plato
        N->>W: Buscar una foto libre
        W-->>N: Foto, autor y licencia
    end
    N-->>P: Tienda más barata y lista de compras
```

Las recetas ya consultadas y los precios de las últimas 3 horas salen de la caché, sin volver a llamar a Claude ni a las tiendas. Si alguna tienda falló, los precios se guardan solo 15 minutos.

### Cómo se elige cada producto

```mermaid
flowchart TD
    A["Resultados de la tienda"] --> B["Ordenar por coincidencia<br/>de palabras completas"]
    B --> C["Hasta 8 candidatos<br/>por ingrediente"]
    C --> D{"¿Claude lo usaría<br/>en este plato?"}
    D -->|"No"| X["Descartado"]
    D -->|"Sí"| E{"¿Se sabe cuánto<br/>trae el envase?"}
    E -->|"No"| X
    E -->|"Sí"| F["Calcular envases o kilos<br/>para cubrir la receta"]
    F --> G["Gana el menor<br/>costo en caja"]
```

Por ejemplo, si la receta pide 600 g y el envase trae 500 g, se cuentan dos envases. El primer filtro existe porque los buscadores coinciden por fragmentos: «ajo» también devuelve «cajones».

## Archivos

| Archivo | Qué hace |
|---|---|
| [`cocina.py`](cocina.py) | Claude escribe la lista de ingredientes y descarta los productos que no sirven |
| [`tiendas.py`](tiendas.py) | Busca los productos y precios en cada supermercado |
| [`comparador.py`](comparador.py) | Calcula cuánto hay que comprar y cuánto cuesta |
| [`servidor.py`](servidor.py) | API, contraseña y caché |
| [`web/index.html`](web/index.html) | La página. También busca la foto del plato y cita a su autor |
| [`app.py`](app.py) | Configuración de Modal |
| [`tests/`](tests) | Pruebas automáticas |

## Usarlo en tu computadora

Necesitas una API key de la [consola de Anthropic](https://platform.claude.com) con saldo. No hace falta una cuenta de Modal.

1. Instala [uv](https://docs.astral.sh/uv/), que se encarga de Python y de las dependencias. Después, cierra y vuelve a abrir la terminal.

   En Mac o Linux:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

   En Windows, desde PowerShell:

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

2. Descarga el proyecto:

   ```bash
   git clone https://github.com/tbalbini/cheap-food-shopping.git
   cd cheap-food-shopping
   ```

   Si no tienes git, usa **Code → Download ZIP** en GitHub, descomprime el archivo y abre la terminal en esa carpeta.

3. Crea en esa carpeta un archivo llamado `.env` con tu API key. Git lo ignora, así que no se sube por accidente:

   ```
   ANTHROPIC_API_KEY=tu-clave
   ```

4. Inicia la app y abre http://localhost:8000. Se cierra con Ctrl+C:

   ```bash
   uv run --env-file .env uvicorn servidor:app
   ```

Cada búsqueda nueva consume saldo de tu API key. En tu computadora la app no pide contraseña, y las recetas y los precios guardados se borran al cerrarla.

## Publicarlo en Modal

Necesitas [uv](https://docs.astral.sh/uv/), una cuenta en [Modal](https://modal.com) y una API key de la [consola de Anthropic](https://platform.claude.com). Cada búsqueda nueva consume saldo de esa API key.

1. Descarga el proyecto:

   ```bash
   git clone https://github.com/tbalbini/cheap-food-shopping.git
   cd cheap-food-shopping
   ```

2. Conecta tu computadora con Modal (una sola vez):

   ```bash
   uv run modal setup
   ```

3. En el panel de Modal, abre **Secrets** y crea uno personalizado llamado `anthropic` con dos variables:
   - `ANTHROPIC_API_KEY`: tu API key.
   - `APP_PASSWORD`: la contraseña para entrar a la app (letras sin tildes y números).

4. Pruébalo con una URL temporal. Se cierra con Ctrl+C:

   ```bash
   uv run modal serve app.py
   ```

5. Publícalo con una URL permanente. Repite este paso cada vez que cambies el código:

   ```bash
   uv run modal deploy app.py
   ```

Al abrir la página, el navegador pide usuario y contraseña: el usuario puede ser cualquiera y la contraseña es `APP_PASSWORD`.

Para retirarla de internet: `uv run modal app stop cheaper-delivery`.

## Pruebas

No usan internet ni la API key:

```bash
uv run pytest
```

## Límites

- Los precios son los que cada web muestra por defecto; no se elige distrito ni se suma el envío.
- No se cuentan los descuentos que exigen la tarjeta de la tienda.
- Las cantidades y la selección de productos las propone Claude y pueden tener errores. Revisa la lista antes de comprar.
- Las fotos de productos se cargan directamente desde cada supermercado. Si no hay una foto del plato que coincida con su nombre, no se muestra ninguna.
- Una tienda puede rechazar las consultas de la app. En ese caso aparece como «No disponible» y no entra en la comparación. Desde el 24 de diciembre de 2026, Tottus bloquea las que salen de Modal; en una computadora sigue funcionando.
- Si una tienda cambia su web, la app avisa que sus búsquedas fallaron. El arreglo va en `tiendas.py`.

## Uso responsable

Es un proyecto personal, sin relación con los supermercados. Consulta solo páginas públicas que el `robots.txt` de cada tienda permitía al desarrollarlo, con un máximo de tres búsquedas simultáneas por tienda, y no evita captchas ni bloqueos. Si vas a darle otro uso, revisa antes los términos de cada tienda.

## Referencias

- **Tiendas:** [Plaza Vea](https://www.plazavea.com.pe), [Wong](https://www.wong.pe), [Metro](https://www.metro.pe), [Vivanda](https://www.vivanda.com.pe) y [Tottus](https://www.tottus.com.pe).
- **Tecnología:** [Claude](https://platform.claude.com/docs), [Modal](https://modal.com/docs), [FastAPI](https://fastapi.tiangolo.com), [HTTPX](https://www.python-httpx.org) y [uv](https://docs.astral.sh/uv/).
- **Fotos de platos:** [Wikipedia](https://es.wikipedia.org) y [Wikimedia Commons](https://commons.wikimedia.org), mediante la [API de MediaWiki](https://www.mediawiki.org/wiki/API:Main_page).
- **Tipografía:** [Bricolage Grotesque](https://fonts.google.com/specimen/Bricolage+Grotesque).

### Créditos de las imágenes

- La foto del ceviche en las capturas es de El Mono Español, publicada en [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Ceviche_de_pescado_y_marisco_en_el_restaurante_Arroz_Blanco,_Cocina_Peruana_%28calle_Coral,_Sevilla,_Espa%C3%B1a%29.jpg) con licencia [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) y recortada por la app.
- Las fotos y marcas de productos pertenecen a sus dueños y aparecen solo como referencia.
