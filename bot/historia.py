"""Historia diaria «¿Verdadero o falso?»: un video vertical (~16 s) con pregunta, cuenta regresiva y respuesta."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from . import config, estado
from .render import PLANTILLAS, _env

SECUENCIA = [("q", 5.5), ("3", 1.0), ("2", 1.0), ("1", 1.0), ("r", 7.5)]
TRANSICIONES = ["fade", "fade", "fade", "slideup"]


def renderizar(h: dict, destino: Path) -> Path:
    from playwright.sync_api import sync_playwright
    opciones = {"executable_path": os.environ["CHROME_PATH"]} if os.environ.get("CHROME_PATH") else {}
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        with sync_playwright() as p:
            nav = p.chromium.launch(**opciones)
            pag = nav.new_page(viewport={"width": 1080, "height": 1920})
            for fase, _ in SECUENCIA:
                html = _env.get_template("historia.html.j2").render(h=h, fase=fase, usuario=config.USUARIO_IG)
                tmp = PLANTILLAS / f"_historia_{os.getpid()}.html"
                tmp.write_text(html, encoding="utf-8")
                pag.goto(tmp.resolve().as_uri())
                pag.evaluate("document.fonts.ready")
                pag.wait_for_timeout(120)
                pag.screenshot(path=str(td / f"{fase}.png"))
                tmp.unlink(missing_ok=True)
            nav.close()
        from .video import componer
        componer([td / f"{f}.png" for f, _ in SECUENCIA], [d for _, d in SECUENCIA],
                 [(t, 0.3) for t in TRANSICIONES], destino)
    return destino


def usadas() -> list[str]:
    return [x["afirmacion"] for x in estado.cargar("historias", {}).values()][-120:]
