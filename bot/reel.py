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

FONDOS_SECCION = {"novedad": "oscuro", "encorto": "claro", "mito": "lima", "caso": "salviac",
                  "calendario": "salvia", "semana": "verde"}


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


def _fondo_de(slide: dict, i: int, clase_portada: str) -> str:
    """Portada con el color de la sección; el resto alterna oscuro y claro; el cierre en lima."""
    if slide.get("layout") == "portada":
        return FONDOS_SECCION.get(clase_portada, "oscuro")
    if slide.get("layout") == "cierre":
        return "lima"
    return "oscuro" if i % 2 else "claro"


def _cuadros(pub: dict, td: Path) -> list[tuple[Path, int, int]]:
    """Renderiza cada lámina en dos fases (titular / titular + explicación). Devuelve (png, lámina, fase)."""
    from playwright.sync_api import sync_playwright
    from .render import _env
    portada = pub.get("portada") or {"clase": "novedad", "tag": "Debe saber", "num": "", "hashtag": "#DebeSaber"}
    slides = pub["slides"]
    opciones = {"executable_path": os.environ["CHROME_PATH"]} if os.environ.get("CHROME_PATH") else {}
    salida = []
    with sync_playwright() as p:
        nav = p.chromium.launch(**opciones)
        pag = nav.new_page(viewport={"width": ANCHO, "height": ALTO})
        for i, s in enumerate(slides):
            fases = (1,) if s.get("layout") == "cierre" else (1, 2)
            for fase in fases:
                html = _env.get_template("reel.html.j2").render(
                    slide=s, n=i + 1, total=len(slides), fase=fase, portada=portada,
                    fondo=_fondo_de(s, i, portada.get("clase", "novedad")), usuario=config.USUARIO_IG)
                tmp = PLANTILLAS / f"_reel_{os.getpid()}.html"
                tmp.write_text(html, encoding="utf-8")
                pag.goto(tmp.resolve().as_uri())
                pag.evaluate("document.fonts.ready")
                pag.wait_for_timeout(120)
                png = td / f"c{i:02d}_{fase}.png"
                pag.screenshot(path=str(png))
                tmp.unlink(missing_ok=True)
                salida.append((png, i, fase))
        nav.close()
    return salida


def renderizar(pub: dict, imagenes, destino: Path) -> Path:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cuadros = _cuadros(pub, td)
        ds_lamina = duraciones(pub["slides"])
        # duración de cada cuadro: la fase 1 (solo titular) dura ~30 % de la lámina, mínimo 1.2 s
        ds, transiciones = [], []
        for k, (_, i, fase) in enumerate(cuadros):
            d = ds_lamina[i]
            tiene_f2 = any(c[1] == i and c[2] == 2 for c in cuadros)
            if not tiene_f2:
                ds.append(d)
            elif fase == 1:
                ds.append(max(1.2, d * 0.3))
            else:
                ds.append(d - max(1.2, d * 0.3))
            if k > 0:
                misma = cuadros[k - 1][1] == i
                transiciones.append(("fade", 0.25) if misma else ("slideup", TRANSICION))
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for (png, _, _), d in zip(cuadros, ds):
            cmd += ["-loop", "1", "-t", f"{d + TRANSICION:.2f}", "-i", str(png)]
        total = sum(ds)
        cmd += ["-f", "lavfi", "-t", f"{total + TRANSICION:.2f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
        filtros, previo, desplaz = [], "[0:v]", 0.0
        for k in range(1, len(cuadros)):
            tipo, dur = transiciones[k - 1]
            desplaz += ds[k - 1]
            filtros.append(f"{previo}[{k}:v]xfade=transition={tipo}:duration={dur}:offset={desplaz - dur / 2:.2f}[v{k}]")
            previo = f"[v{k}]"
        filtros.append(f"{previo}fps=30,format=yuv420p[v]")
        cmd += ["-filter_complex", ";".join(filtros), "-map", "[v]", "-map", f"{len(cuadros)}:a",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-profile:v", "high",
                "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(destino)]
        subprocess.run(cmd, check=True)
    return destino
