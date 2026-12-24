"""Despliegue en Modal: `uv run modal serve app.py` para probar, `uv run modal deploy app.py` para publicar."""

import os

# El valor por defecto de la cuenta (2023.12) ya no es compatible con el cliente actual de Modal.
# Tiene que definirse antes de importar modal.
os.environ.setdefault("MODAL_IMAGE_BUILDER_VERSION", "2025.06")

import modal  # noqa: E402

imagen = (
    modal.Image.debian_slim(python_version="3.12")
    .uv_sync()
    .add_local_python_source("tiendas", "comparador", "cocina", "servidor")
    .add_local_dir("web", "/root/web")
)

app = modal.App("cheaper-delivery", image=imagen)
cache = modal.Dict.from_name("cheaper-delivery-cache", create_if_missing=True)


@app.function(
    secrets=[modal.Secret.from_name("anthropic", required_keys=["ANTHROPIC_API_KEY", "APP_PASSWORD"])],
    timeout=300,
    max_containers=2,
)
@modal.concurrent(max_inputs=10)
@modal.asgi_app(label="cheaper-delivery")
def web():
    from servidor import crear_app

    clave = os.environ["APP_PASSWORD"]
    if not clave:
        raise RuntimeError("APP_PASSWORD está vacío: la app quedaría abierta a cualquiera.")
    return crear_app(cache, clave)
