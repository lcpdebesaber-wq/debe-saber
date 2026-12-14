"""Video vertical «llamativo» para Reel y TikTok (formato aprobado por Beto el 3 dic 2026).

Gancho en el primer segundo, una idea por pantalla, las palabras entran una por una, todo dentro de la zona segura
de TikTok. Sin voz por omisión desde el 7 dic (4 s por pantalla); con voz, solo si Beto la pide (bot/narracion.py),
cada pantalla dura lo que dura su frase.
El color de apertura, la forma de entrada de las palabras y el ciclo de colores los elige bot/diseno_video.py
para que no todos los videos se vean iguales ni empiecen con la misma pantalla.
"""
from __future__ import annotations

import math
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import config

W, H, FPS = 1080, 1920, 30
SEG_PANTALLA = 4.0
FUENTES = Path(__file__).parent / "plantillas" / "fuentes"
F_TIT = str(FUENTES / "bricolage-grotesque-latin-800-normal.ttf")
F_SELLO = str(FUENTES / "inter-latin-700-normal.ttf")
C = {"tinta": (21, 25, 30), "lima": (184, 230, 46), "blanco": (255, 255, 255), "salvia": (95, 122, 106),
     "salviac": (163, 178, 168)}
TEMAS = {  # fondo, texto, resaltado(fondo, texto), etiqueta(fondo, texto)
    "oscuro": (C["tinta"], C["blanco"], (C["lima"], C["tinta"]), (C["lima"], C["tinta"])),
    "lima": (C["lima"], C["tinta"], (C["tinta"], C["lima"]), (C["tinta"], C["lima"])),
    "blanco": (C["blanco"], C["tinta"], (C["lima"], C["tinta"]), (C["tinta"], C["lima"])),
    "salvia": (C["salvia"], C["blanco"], (C["tinta"], C["lima"]), (C["lima"], C["tinta"])),
    "salviac": (C["salviac"], C["tinta"], (C["tinta"], C["lima"]), (C["tinta"], C["lima"])),
}
# Color del gancho según la sección (igual que la portada del carrusel) y ciclo de colores para el resto
GANCHO = {"novedad": "oscuro", "encorto": "blanco", "mito": "lima", "caso": "salviac", "calendario": "salvia",
          "semana": "lima", "paso": "salvia", "error": "lima", "checklist": "blanco"}
CICLO = ["blanco", "oscuro", "lima", "salvia"]
ULTIMA_VOZ = ""  # motor de voz del último video (o el motivo por el que salió sin voz)
X0, X1, Y0, Y1 = 90, 920, 430, 1380  # zona segura: lejos de los botones (derecha) y del texto (abajo) de TikTok


def _f(tam):
    return ImageFont.truetype(F_TIT, tam)


def _piezas(texto):
    """*frase* = una pieza resaltada; la puntuación final queda fuera del resaltado."""
    # El guion a veces trae **dobles** asteriscos (como el carrusel) o uno suelto: se normalizan para que
    # ningún asterisco llegue a la pantalla (Beto, 8 y 10 dic: «no debe haber en ninguna publicación o video»).
    texto = re.sub(r"\*{2,}", "*", str(texto or ""))
    out = []
    for m in re.finditer(r"\*([^*]+)\*([?.,!:]*)|(\S+)", texto):
        if m.group(1):
            out.append((m.group(1).strip(), True))
            if m.group(2):
                out.append((m.group(2), False))
        else:
            out.append((m.group(3), False))
    out = [(p.replace("*", ""), r) for p, r in out]
    return [(p, r) for p, r in out if p]


def _maqueta(ps, tam):
    while tam > 50 and max(_f(tam).getlength(p) + 28 for p, _ in ps) > X1 - X0:
        tam -= 4
    f, esp = _f(tam), tam * 0.28
    renglones, actual, ancho = [], [], 0
    for p, r in ps:
        w = f.getlength(p) + (28 if r else 0)
        if not r and p in "?.,!:" and actual:
            actual.append((p, False, w)); ancho += w
            continue
        if actual and ancho + esp + w > X1 - X0:
            renglones.append(actual); actual, ancho = [], 0
        actual.append((p, r, w)); ancho += (esp if ancho else 0) + w
    renglones.append(actual)
    alto = tam * 1.12
    y = (Y0 + Y1) / 2 - len(renglones) * alto / 2
    pos = []
    for ren in renglones:
        x = X0
        for p, r, w in ren:
            if not r and p in "?.,!:":
                x -= esp - 4
            pos.append((p, r, x, y, w, alto)); x += w + esp
        y += alto
    return pos, tam


def _suave(t):
    return 1 - (1 - min(max(t, 0), 1)) ** 3


def _cuadro(esc, t, pos, tam):
    dur = esc.get("dur", SEG_PANTALLA)
    tema, etq, gancho = esc["tema"], esc.get("etiqueta", ""), esc.get("gancho", False)
    entrada = esc.get("entrada", "pop")
    fondo, color, (rf, rt), (ef, et) = TEMAS[tema]
    img = Image.new("RGB", (W, H), fondo)
    d = ImageDraw.Draw(img)
    fm = _f(40)
    d.text((90, 150), "debe", font=fm, fill=color)
    d.text((90 + fm.getlength("debe "), 150), "saber", font=fm, fill=rf if tema not in ("lima",) else C["tinta"])
    if etq:
        fe = _f(46)
        k = _suave(t / 0.18)
        wv = fe.getlength(etq) + 56
        d.rounded_rectangle((X0, Y0 - 150, X0 + wv * k, Y0 - 70), radius=18, fill=ef)
        if k > .9:
            d.text((X0 + 28, Y0 - 142), etq, font=fe, fill=et)
    f = _f(tam)
    paso = min(0.11, 1.2 / max(1, len(pos)))
    inicio = 0.0 if gancho else 0.08
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for i, (p, r, x, y, w, alto) in enumerate(pos):
        tp = t - (inicio + i * paso)
        if tp < 0:
            break
        k = _suave(tp / (0.16 if entrada == "pop" else 0.22))
        esc_p = 1.35 - 0.35 * k if entrada == "pop" else 1
        wi, hi = int(w + 40), int(alto + 30)
        pi = Image.new("RGBA", (wi, hi), (0, 0, 0, 0))
        dp = ImageDraw.Draw(pi)
        if r:
            dp.rounded_rectangle((0, 8, w, alto + 4), radius=16, fill=rf)
            dp.text((14, 0), p, font=f, fill=rt)
        else:
            dp.text((0, 0), p, font=f, fill=color)
        if esc_p != 1:
            pi = pi.resize((max(1, int(wi * esc_p)), max(1, int(hi * esc_p))), Image.LANCZOS)
        cx, cy = x + wi / 2, y + hi / 2
        if entrada == "deslizar":
            cx -= 90 * (1 - k)
        elif entrada == "subir":
            cy += 70 * (1 - k)
        if entrada != "pop" and k < 1 and not gancho:  # el gancho se ve desde el cuadro 0 (portada de TikTok)
            pi.putalpha(pi.getchannel("A").point(lambda a, k=k: int(a * k)))
        if gancho and r and tp < 0.35:
            cx += 10 * math.sin(tp * 90)  # sacudida en la palabra clave del gancho
        capa.alpha_composite(pi, (int(cx - pi.width / 2), int(cy - pi.height / 2)))
    if gancho:
        z = 1 + 0.06 * (t / dur)
        cz = capa.resize((int(W * z), int(H * z)), Image.LANCZOS)
        ox, oy = (cz.width - W) // 2, (cz.height - H) // 2
        capa = cz.crop((ox, oy, ox + W, oy + H))
    img.paste(capa, (0, 0), capa)
    d = ImageDraw.Draw(img)
    if esc.get("sello"):  # sello de la fuente oficial, abajo de la zona del texto y fuera de los botones de TikTok
        fs, fb = ImageFont.truetype(F_SELLO, 32), ImageFont.truetype(F_SELLO, 24)
        etq_s = "FUENTE"
        ws = 24 + fb.getlength(etq_s) + 16 + fs.getlength(esc["sello"]) + 26
        y = Y1 + 30
        d.rounded_rectangle((X0, y, X0 + ws, y + 62), radius=16, fill=ef)
        d.text((X0 + 24, y + 19), etq_s, font=fb, fill=et)
        d.text((X0 + 24 + fb.getlength(etq_s) + 16, y + 13), esc["sello"], font=fs, fill=et)
    d.rectangle((90, 215, 90 + (W - 180) * min(t / dur, 1), 221), fill=rf if tema != "lima" else C["tinta"])
    return img


def escenas(guion: list[dict], clase: str, variante: int = 0, diseno: dict | None = None,
            sello: str = "") -> list[dict]:
    """Asigna colores: el gancho con el color de apertura elegido (o el de la sección si no hay diseño) y el resto
    en ciclo, sin repetir el color de la pantalla de al lado."""
    diseno = diseno or {}
    out, previo = [], diseno.get("apertura") or GANCHO.get(clase, "oscuro")
    variante = diseno.get("ciclo", variante)
    entrada = diseno.get("entrada", "pop")
    ciclo = CICLO[variante % len(CICLO):] + CICLO[:variante % len(CICLO)]
    k = 0
    for i, g in enumerate(guion):
        if i == 0:
            tema = previo
        else:
            tema = ciclo[k % len(ciclo)]
            if tema == previo:
                k += 1
                tema = ciclo[k % len(ciclo)]
            k += 1
        out.append({**g, "tema": tema, "gancho": i == 0, "entrada": entrada, "sello": sello})
        previo = tema
    return out


def renderizar(guion: list[dict], clase: str, destino: Path, variante: int = 0, diseno: dict | None = None,
               sello: str = "", con_voz: bool = False) -> Path:
    """Desde el 7 dic de 2026 (regla de Beto) los videos salen SIN voz, solo con música y texto. La voz en off
    solo se pone cuando Beto la pide para una pieza concreta (con_voz=True; en la pieza, "con_voz": true)."""
    escs = escenas(guion, clase, variante, diseno, sello)
    musica = config.RAIZ / "bot" / "audio" / "fondo.m4a"
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.parent / "_voz"
    audio = None
    try:  # voz en off (solo si se pidió): cada pantalla dura lo que su frase
        if not con_voz:
            raise RuntimeError("sin voz por regla (solo cuando Beto la pide)")
        from . import narracion
        rutas, durs, motor = narracion.pistas(escs, tmp)
        audio = narracion.mezcla(rutas, durs, musica, tmp / "mezcla.wav")
        for e, d in zip(escs, durs):
            e["dur"] = d
        print(f"[Voz] {motor}: {len(rutas)} pistas, {sum(durs):.1f} s")
        globals()["ULTIMA_VOZ"] = motor
    except Exception as e:
        print(f"[Voz] sin voz, video con música: {e}")
        globals()["ULTIMA_VOZ"] = f"sin voz ({str(e)[:160]})"
        for e2 in escs:
            e2["dur"] = SEG_PANTALLA
    total = sum(e["dur"] for e in escs)
    if audio:
        entrada_audio = ["-i", str(audio)]
        mapa = ["-map", "0:v", "-map", "1:a"]
        filtro = []
    else:
        entrada_audio = ["-i", str(musica)]
        mapa = ["-map", "0:v", "-map", "[a]"]
        filtro = ["-filter_complex", f"[1:a]atrim=0:{total},afade=t=out:st={max(0, total - 1)}:d=1,volume=0.8[a]"]
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", *entrada_audio, *filtro, *mapa, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.3f}", "-movflags", "+faststart",
         str(destino)], stdin=subprocess.PIPE)
    for esc in escs:
        pos, tam = _maqueta(_piezas(esc["texto"]), 150 if esc["gancho"] else 104)
        for j in range(int(round(esc["dur"] * FPS))):
            ff.stdin.write(_cuadro(esc, j / FPS, pos, tam).tobytes())
    ff.stdin.close()
    ok = ff.wait() == 0
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    if not ok:
        raise RuntimeError("ffmpeg no pudo armar el video llamativo")
    return destino
