"""Convierte las láminas de un carrusel en un Reel vertical (1080x1920, MP4 H.264, ~20-45 s)."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from . import config
from .render import PLANTILLAS

ANCHO, ALTO = 1080, 1920
TRANSICION = 0.45

FONDO_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><link rel="stylesheet" href="estilos.css">
<style>
html,body{{width:1080px;height:1920px;margin:0;background:#15191E;overflow:hidden}}
.arriba{{position:absolute;top:0;left:0;right:0;height:285px;display:flex;align-items:center;justify-content:center}}
.abajo{{position:absolute;bottom:0;left:0;right:0;height:285px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;color:#fff;font-family:Inter}}
.abajo b{{font-family:Bricolage;font-weight:800;font-size:44px;letter-spacing:-1px}}
.abajo b em{{font-style:normal;color:#B8E62E}}
.abajo span{{font-size:26px;color:#A3B2A8;font-weight:600;letter-spacing:1px}}
.logo{{color:#fff;font-size:46px}} .logo .l,.logo .r{{border-color:#B8E62E!important}}
</style></head><body>
<div class="arriba"><span style="font-family:Inter;font-weight:700;font-size:28px;letter-spacing:3px;color:#A3B2A8">LO FISCAL Y CONTABLE, EN CORTO</span></div>
<div class="abajo"><b>Síguenos: <em>{usuario}</em></b><span>Siempre con fuente oficial · Guárdalo para después</span></div>
</body></html>"""


def _texto(slide: dict) -> str:
    partes = [str(slide.get(k) or "") for k in ("titulo", "subtitulo", "pregunta", "texto", "recuadro", "afirmacion",
                                                  "en_corto", "cifra", "unidad")]
    partes += [str(x) for x in slide.get("items") or []]
    partes += [f.get("que", "") for f in slide.get("filas") or []]
    return " ".join(partes)


def duraciones(slides: list[dict]) -> list[float]:
    """Tiempo de lectura por lámina (unos 17 caracteres por segundo), entre 3 y 7 s; total máx. ~55 s."""
    ds = []
    for s in slides:
        if s.get("layout") == "portada":
            ds.append(3.2)
        elif s.get("layout") == "cierre":
            ds.append(4.0)
        else:
            ds.append(min(7.0, max(3.5, 1.5 + len(_texto(s)) / 17)))
    total = sum(ds)
    if total > 55:
        ds = [d * 55 / total for d in ds]
    return ds


def _fondo(destino: Path) -> None:
    from playwright.sync_api import sync_playwright
    opciones = {"executable_path": os.environ["CHROME_PATH"]} if os.environ.get("CHROME_PATH") else {}
    tmp = PLANTILLAS / f"_fondo_{os.getpid()}.html"
    tmp.write_text(FONDO_HTML.format(usuario=config.USUARIO_IG), encoding="utf-8")
    try:
        with sync_playwright() as p:
            nav = p.chromium.launch(**opciones)
            pag = nav.new_page(viewport={"width": ANCHO, "height": ALTO})
            pag.goto(tmp.resolve().as_uri())
            pag.evaluate("document.fonts.ready")
            pag.wait_for_timeout(150)
            pag.screenshot(path=str(destino))
            nav.close()
    finally:
        tmp.unlink(missing_ok=True)


def renderizar(pub: dict, imagenes: list[Path], destino: Path) -> Path:
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        _fondo(td / "fondo.png")
        fondo = Image.open(td / "fondo.png").convert("RGB")
        cuadros = []
        for i, ruta in enumerate(imagenes):
            lienzo = fondo.copy()
            lamina = Image.open(ruta).convert("RGB").resize((1080, 1350))
            lienzo.paste(lamina, (0, (ALTO - 1350) // 2))
            c = td / f"c{i:02d}.png"
            lienzo.save(c)
            cuadros.append(c)
        ds = duraciones(pub["slides"][: len(cuadros)])
        ds = ds + [4.0] * (len(cuadros) - len(ds))
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for c, d in zip(cuadros, ds):
            cmd += ["-loop", "1", "-t", f"{d + TRANSICION:.2f}", "-i", str(c)]
        cmd += ["-f", "lavfi", "-t", f"{sum(ds) + TRANSICION:.2f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
        filtros, previo, desplaz = [], "[0:v]", 0.0
        for i in range(1, len(cuadros)):
            desplaz += ds[i - 1]
            salida = f"[v{i}]"
            filtros.append(f"{previo}[{i}:v]xfade=transition=slideleft:duration={TRANSICION}:offset={desplaz:.2f}{salida}")
            previo = salida
        filtros.append(f"{previo}fps=30,format=yuv420p[v]")
        cmd += ["-filter_complex", ";".join(filtros), "-map", "[v]", "-map", f"{len(cuadros)}:a",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-profile:v", "high",
                "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(destino)]
        subprocess.run(cmd, check=True)
    return destino
