"""Armado de videos a partir de cuadros PNG, con plan B: si las transiciones fallan, se arma con cortes simples."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

PISTA = Path(__file__).parent / "audio" / "fondo.m4a"  # música original del proyecto (sin derechos de terceros)


def _audio(total: float) -> list[str]:
    """Entrada de audio: la pista propia en bucle, o silencio si no existe."""
    if PISTA.exists():
        return ["-stream_loop", "-1", "-i", str(PISTA)]
    return ["-f", "lavfi", "-t", f"{total:.2f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]


def _filtro_audio(total: float) -> str:
    fin = max(total - 1.5, 0)
    return f"volume=0.55,afade=t=in:d=0.6,afade=t=out:st={fin:.2f}:d=1.5"


def _con_transiciones(cuadros: list[Path], ds: list[float], trans: list[tuple[str, float]], destino: Path) -> None:
    extra = max([d for _, d in trans] + [0.3])
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-threads", "2"]
    for c, d in zip(cuadros, ds):
        cmd += ["-loop", "1", "-framerate", "30", "-t", f"{d + extra + 0.2:.2f}", "-i", str(c)]
    total = sum(ds)
    cmd += _audio(total)
    filtros, previo, desplaz = [], "[0:v]", 0.0
    for i in range(1, len(cuadros)):
        tipo, dur = trans[i - 1]
        desplaz += ds[i - 1]
        filtros.append(f"{previo}[{i}:v]xfade=transition={tipo}:duration={dur}:offset={max(desplaz - dur, 0.1):.2f}[v{i}]")
        previo = f"[v{i}]"
    filtros.append(f"{previo}format=yuv420p[v]")
    filtros.append(f"[{len(cuadros)}:a]{_filtro_audio(total)}[a]")
    cmd += ["-filter_complex", ";".join(filtros), "-map", "[v]", "-map", "[a]", "-r", "30",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-b:a", "128k",
            "-t", f"{total:.2f}", "-movflags", "+faststart", str(destino)]
    subprocess.run(cmd, check=True, capture_output=True, timeout=600)


def _con_cortes(cuadros: list[Path], ds: list[float], destino: Path) -> None:
    """Plan B sin filtros complejos: concatena las imágenes con su duración (cortes simples)."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as lista:
        for c, d in zip(cuadros, ds):
            lista.write(f"file '{c}'\nduration {d:.2f}\n")
        lista.write(f"file '{cuadros[-1]}'\n")
    total = sum(ds)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lista.name, *_audio(total),
           "-map", "0:v", "-map", "1:a", "-vf", "fps=30,format=yuv420p", "-af", _filtro_audio(total), "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "21", "-c:a", "aac", "-b:a", "128k", "-t", f"{total:.2f}", "-movflags", "+faststart", str(destino)]
    subprocess.run(cmd, check=True, capture_output=True, timeout=600)
    Path(lista.name).unlink(missing_ok=True)


def componer(cuadros: list[Path], ds: list[float], trans: list[tuple[str, float]], destino: Path) -> Path:
    try:
        _con_transiciones(cuadros, ds, trans, destino)
        if destino.exists() and destino.stat().st_size > 10_000:
            return destino
        raise RuntimeError("video vacío")
    except Exception as e:
        print(f"[Video] transiciones fallaron ({str(e)[:120]}); uso cortes simples")
        _con_cortes(cuadros, ds, destino)
        return destino
