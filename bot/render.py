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


# Colores de las hojas interiores según la sección (y una segunda variante que se alterna por día),
# para que no todas las publicaciones se vean iguales. El cierre y el mito van siempre en oscuro.
BASE = {"portada": "oscuro", "punto": "claro", "dato": "lima", "lista": "claro", "mito": "oscuro",
        "calendario": "claro", "cierre": "oscuro"}
TEMAS = {
    "novedad":    [{}, {"punto": "hueso", "dato": "salvia"}],
    "encorto":    [{"punto": "hueso", "dato": "oscuro", "lista": "lima"}, {"dato": "salvia", "lista": "hueso"}],
    "mito":       [{"punto": "oscuro", "lista": "hueso"}, {"punto": "salvia", "dato": "oscuro"}],
    "caso":       [{"punto": "salvia", "lista": "hueso"}, {"punto": "hueso", "dato": "oscuro", "lista": "lima"}],
    "calendario": [{"dato": "salvia", "lista": "hueso"}, {"punto": "hueso"}],
    "paso":       [{"punto": "claro", "lista": "hueso"}, {"punto": "hueso", "dato": "salvia"}],
    "error":      [{"punto": "oscuro", "dato": "lima", "lista": "hueso"}, {"punto": "salvia", "dato": "oscuro"}],
    "checklist":  [{"lista": "lima", "punto": "hueso"}, {"lista": "oscuro", "dato": "salvia"}],
    "semana":     [{"punto": "hueso", "dato": "salvia"}, {}],
}


def tema_de(layout: str, clase: str, variante: int = 0) -> str:
    opciones = TEMAS.get(clase) or [{}]
    return opciones[variante % len(opciones)].get(layout, BASE.get(layout, "claro"))


PORTADA_POR_DEFECTO = {"clase": "novedad", "tag": "Debe saber", "num": "", "hashtag": "#DebeSaber"}


def html_de_slide(slide: dict, n: int, total: int, portada: dict | None = None, variante: int = 0) -> str:
    if slide.get("layout") not in LAYOUTS:
        raise ValueError(f"Layout desconocido: {slide.get('layout')}")
    portada = portada or PORTADA_POR_DEFECTO
    return _env.get_template("slide.html.j2").render(
        slide=slide, n=n, total=total, usuario=config.USUARIO_IG, portada=portada,
        tema=tema_de(slide["layout"], portada.get("clase", "novedad"), variante)
    )


def _variante(publicacion: dict) -> int:
    """Alterna la paleta por día (el mismo día y sección siempre dan el mismo resultado, también al rehacer)."""
    from datetime import date
    v = publicacion.get("variante_color")
    return int(v) if v is not None else date.today().toordinal()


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
            tmp.write_text(html_de_slide(slide, i, len(slides), publicacion.get("portada"), _variante(publicacion)),
                           encoding="utf-8")
            pagina.goto(tmp.resolve().as_uri())
            pagina.evaluate("document.fonts.ready")
            pagina.wait_for_timeout(150)
            destino = carpeta_salida / f"{i:02d}.jpg"
            pagina.screenshot(path=str(destino), type="jpeg", quality=92, full_page=False)
            tmp.unlink(missing_ok=True)
            rutas.append(destino)
        navegador.close()
    return rutas
