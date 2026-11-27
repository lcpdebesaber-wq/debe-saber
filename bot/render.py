"""Convierte una publicación (JSON) en imágenes JPG 1080x1350 usando las plantillas HTML."""
from __future__ import annotations

import os
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup, escape

from . import config

PLANTILLAS = Path(__file__).parent / "plantillas"
LAYOUTS = {"portada", "punto", "dato", "lista", "mito", "calendario", "cierre"}


def _resaltar(texto) -> Markup:
    """Escapa el texto y convierte **palabra** en <mark>palabra</mark>."""
    seguro = str(escape(texto or ""))
    seguro = re.sub(r"\*\*(.+?)\*\*", r"<mark>\1</mark>", seguro)
    return Markup(seguro)


_env = Environment(loader=FileSystemLoader(PLANTILLAS), autoescape=True)
_env.filters["resaltar"] = _resaltar


PORTADA_POR_DEFECTO = {"clase": "novedad", "tag": "Debe saber", "num": "", "hashtag": "#DebeSaber"}


def html_de_slide(slide: dict, n: int, total: int, portada: dict | None = None) -> str:
    if slide.get("layout") not in LAYOUTS:
        raise ValueError(f"Layout desconocido: {slide.get('layout')}")
    return _env.get_template("slide.html.j2").render(
        slide=slide, n=n, total=total, usuario=config.USUARIO_IG, portada=portada or PORTADA_POR_DEFECTO
    )


def renderizar(publicacion: dict, carpeta_salida: Path) -> list[Path]:
    """Genera un JPG por slide y devuelve las rutas en orden."""
    from playwright.sync_api import sync_playwright

    carpeta_salida.mkdir(parents=True, exist_ok=True)
    slides = publicacion["slides"]
    rutas: list[Path] = []
    opciones = {}
    if os.environ.get("CHROME_PATH"):
        opciones["executable_path"] = os.environ["CHROME_PATH"]

    with sync_playwright() as p:
        navegador = p.chromium.launch(**opciones)
        pagina = navegador.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=1)
        for i, slide in enumerate(slides, start=1):
            tmp = PLANTILLAS / f"_tmp_{os.getpid()}.html"
            tmp.write_text(html_de_slide(slide, i, len(slides), publicacion.get("portada")), encoding="utf-8")
            pagina.goto(tmp.resolve().as_uri())
            pagina.evaluate("document.fonts.ready")
            pagina.wait_for_timeout(150)
            destino = carpeta_salida / f"{i:02d}.jpg"
            pagina.screenshot(path=str(destino), type="jpeg", quality=92, full_page=False)
            tmp.unlink(missing_ok=True)
            rutas.append(destino)
        navegador.close()
    return rutas
