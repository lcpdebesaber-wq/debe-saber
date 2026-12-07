"""Voz en off de los videos (Reel = TikTok), una pista por pantalla.

Cada pantalla dura lo que dura su frase (más un respiro), así la voz y el texto siempre coinciden sin transcribir.
Motor principal: OpenAI TTS (decidido por Beto el 4 dic 2026, ~1 USD al mes). Si falla, Piper (gratis, voz más
robótica). Si también falla, el video sale con música como antes: nunca se detiene una publicación por la voz.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import requests

from . import config, estado

INSTRUCCIONES = ("Eres una persona mexicana de unos treinta años platicando con un amigo que acaba de empezar su negocio. "
                 "Acento neutro del centro de México, natural y cálido, con sonrisa en la voz. Habla como en una "
                 "conversación real, no como locutor ni como anuncio: frases con pausas naturales, sin exagerar la "
                 "entonación ni alargar las vocales. Ritmo un poco ágil. Pronuncia SAT como «sat», RFC letra por letra, "
                 "CFDI letra por letra, ISR letra por letra y RESICO como «resico».")  # muestra C, 7 dic 2026
RESPIRO = 0.25      # segundos de silencio después de cada frase (antes 0.45: se sentía lento)
VELOCIDAD = 1.12    # la voz se acelera un poco sin cambiar el tono (Beto, 7 dic: «muy lenta»)
MINIMO = 2.0        # ninguna pantalla dura menos que esto


def texto_hablado(esc: dict) -> str:
    """Lo que se dice en la pantalla: el campo «voz» si el guion lo trae; si no, el mismo texto sin asteriscos."""
    t = esc.get("voz") or esc.get("texto") or ""
    t = re.sub(r"\*", "", t)
    t = re.sub(r"@debesaber\.mx", "arroba debe saber punto m x", t)
    return re.sub(r"\s+", " ", t).strip()


def duracion(ruta: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def _openai(texto: str, salida: Path) -> None:
    if not config.OPENAI_API_KEY:
        raise RuntimeError("falta el secreto OPENAI_API_KEY")
    url = "https://api.openai.com/v1/audio/speech"
    cab = {"Authorization": f"Bearer {config.OPENAI_API_KEY}"}
    ultimo = None
    for modelo in dict.fromkeys([config.OPENAI_TTS_MODELO, "tts-1"]):  # si el modelo principal se retira, tts-1
        voz = "coral" if modelo.startswith("tts-1") else config.OPENAI_VOZ  # tts-1 no tiene las voces nuevas
        cuerpo = {"model": modelo, "voice": voz, "input": texto, "response_format": "wav"}
        if not modelo.startswith("tts-1"):
            cuerpo["instructions"] = INSTRUCCIONES
        r = requests.post(url, headers=cab, json=cuerpo, timeout=120)
        if r.ok and len(r.content) > 1000:
            salida.write_bytes(r.content)
            _registrar(texto, modelo)
            return
        ultimo = f"{modelo}: {r.status_code} {r.text[:160]}"
    raise RuntimeError(ultimo or "sin respuesta")


def _registrar(texto: str, modelo: str) -> None:
    """Lleva la cuenta de caracteres por mes para el reporte de consumo (sin datos sensibles)."""
    mes = estado.ahora().strftime("%Y-%m")
    reg = estado.cargar("voz", {})
    m = reg.setdefault(mes, {"caracteres": 0, "pistas": 0, "modelo": modelo})
    m["caracteres"] += len(texto)
    m["pistas"] += 1
    m["modelo"] = modelo
    estado.guardar("voz", reg)


def _piper(texto: str, salida: Path) -> None:
    from . import voz
    voz.sintetizar(texto, salida)


def pistas(escenas: list[dict], carpeta: Path) -> tuple[list[Path], list[float], str]:
    """Genera una pista por pantalla. Devuelve (pistas, duraciones de pantalla, motor usado).
    Lanza excepción si ningún motor funcionó, para que el video salga con música."""
    carpeta.mkdir(parents=True, exist_ok=True)
    if config.VOZ_VIDEOS == "openai":
        if not config.OPENAI_API_KEY:  # sin clave todavía: el video sale como antes (no con la voz robótica)
            raise RuntimeError("falta el secreto OPENAI_API_KEY")
        motores = [("openai", _openai), ("piper", _piper)]
    elif config.VOZ_VIDEOS == "piper":
        motores = [("piper", _piper)]
    else:
        raise RuntimeError("voz apagada (VOZ_VIDEOS=no)")
    errores = []
    for nombre, motor in motores:
        try:
            rutas, durs = [], []
            for i, esc in enumerate(escenas):
                ruta = carpeta / f"voz_{i:02d}.wav"
                texto = texto_hablado(esc)
                if texto:
                    motor(texto, ruta)
                    if VELOCIDAD != 1:
                        rapida = ruta.with_name(ruta.stem + "_r.wav")
                        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(ruta),
                                        "-filter:a", f"atempo={VELOCIDAD}", str(rapida)], check=True)
                        rapida.replace(ruta)
                    d = duracion(ruta)
                else:
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-t", "1",
                                    "-i", "anullsrc=r=24000:cl=mono", str(ruta)], check=True)
                    d = 0.0
                rutas.append(ruta)
                durs.append(max(MINIMO, d + RESPIRO))
            return rutas, durs, nombre
        except Exception as e:
            errores.append(f"{nombre}: {str(e)[:160]}")
            print(f"[Voz] {nombre} falló: {e}")
    raise RuntimeError(" · ".join(errores))


def mezcla(rutas: list[Path], durs: list[float], musica: Path | None, salida: Path) -> Path:
    """Une las pistas de voz (cada una rellenada hasta la duración de su pantalla) y pone la música muy baja."""
    total = sum(durs)
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for r in rutas:
        cmd += ["-i", str(r)]
    filtros = [f"[{i}:a]aresample=44100,aformat=channel_layouts=mono,apad,atrim=0:{d:.3f}[v{i}]"
               for i, d in enumerate(durs)]
    filtros.append("".join(f"[v{i}]" for i in range(len(rutas))) + f"concat=n={len(rutas)}:v=0:a=1[voz]")
    if musica and musica.exists():
        cmd += ["-stream_loop", "-1", "-i", str(musica)]
        m = len(rutas)
        filtros.append(f"[{m}:a]aresample=44100,atrim=0:{total:.3f},volume=0.12,"
                       f"afade=t=out:st={max(0, total - 1):.3f}:d=1[mus]")
        filtros.append("[voz]volume=1.6[vz];[vz][mus]amix=inputs=2:duration=first:normalize=0[a]")
    else:
        filtros.append("[voz]volume=1.6[a]")
    cmd += ["-filter_complex", ";".join(filtros), "-map", "[a]", "-ac", "2", "-ar", "44100", "-t", f"{total:.3f}",
            str(salida)]
    subprocess.run(cmd, check=True, capture_output=True, timeout=300)
    return salida


def consumo_mes() -> str:
    """Línea para el reporte semanal: caracteres de voz del mes y costo aproximado."""
    reg = estado.cargar("voz", {}).get(estado.ahora().strftime("%Y-%m"))
    if not reg:
        return ""
    usd = reg["caracteres"] / 1000 * 0.015 * 1.2  # ~1.5 ¢ por minuto (~1,000 caracteres); margen del 20 %
    return f"🎙 Voz de videos este mes: {reg['pistas']} pistas, {reg['caracteres']:,} caracteres (~{usd:.2f} USD)"


if __name__ == "__main__":  # prueba rápida: python -m bot.narracion "texto"
    import sys
    sal = config.RAIZ / "media" / "muestra_voz" / "openai.wav"
    sal.parent.mkdir(parents=True, exist_ok=True)
    _openai(" ".join(sys.argv[1:]) or "Hola, esto es Debe Saber.", sal)
    print(json.dumps({"archivo": str(sal), "segundos": duracion(sal)}))
