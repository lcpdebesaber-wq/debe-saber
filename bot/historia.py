"""Historia diaria «¿Verdadero o falso?»: un video vertical (~16 s) con pregunta, cuenta regresiva y respuesta."""
from __future__ import annotations

import os
import subprocess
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
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for fase, d in SECUENCIA:
            cmd += ["-loop", "1", "-t", f"{d + 0.3:.2f}", "-i", str(td / f"{fase}.png")]
        total = sum(d for _, d in SECUENCIA)
        cmd += ["-f", "lavfi", "-t", f"{total + 0.3:.2f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
        filtros, previo, desplaz = [], "[0:v]", 0.0
        for i in range(1, len(SECUENCIA)):
            desplaz += SECUENCIA[i - 1][1]
            filtros.append(f"{previo}[{i}:v]xfade=transition={TRANSICIONES[i - 1]}:duration=0.3:offset={desplaz - 0.15:.2f}[v{i}]")
            previo = f"[v{i}]"
        filtros.append(f"{previo}fps=30,format=yuv420p[v]")
        cmd += ["-filter_complex", ";".join(filtros), "-map", "[v]", "-map", f"{len(SECUENCIA)}:a",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-b:a", "128k",
                "-shortest", "-movflags", "+faststart", str(destino)]
        subprocess.run(cmd, check=True)
    return destino


def usadas() -> list[str]:
    return [x["afirmacion"] for x in estado.cargar("historias", {}).values()][-120:]
