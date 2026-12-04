"""Voz en off con Piper (código abierto, corre en GitHub Actions, sin costo por uso)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from . import config

VOCES = ["es_MX-claude-high", "es_MX-ald-medium"]
BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_MX"


def _modelo(nombre: str) -> Path:
    d = Path.home() / ".piper"
    d.mkdir(exist_ok=True)
    onnx = d / f"{nombre}.onnx"
    if not onnx.exists():
        hablante, calidad = nombre.split("-")[1], nombre.split("-")[2]
        for ext in (".onnx", ".onnx.json"):
            subprocess.run(["curl", "-sSfL", "-o", str(d / f"{nombre}{ext}"),
                            f"{BASE}/{hablante}/{calidad}/{nombre}{ext}"], check=True)
    return onnx


def sintetizar(texto: str, salida: Path, voz: str = VOCES[0]) -> Path:
    modelo = _modelo(voz)
    subprocess.run([sys.executable, "-m", "piper", "-m", str(modelo), "-f", str(salida)],
                   input=texto, text=True, check=True, capture_output=True)
    return salida


def muestra_voz() -> None:
    """Genera la narración de la muestra (una pista por escena) y la deja en media/muestra_voz/ para revisarla."""
    frases = json.loads((config.RAIZ / "muestras" / "voz_alta_rfc.json").read_text(encoding="utf-8"))
    for voz in VOCES:
        dest = config.RAIZ / "media" / "muestra_voz" / voz
        dest.mkdir(parents=True, exist_ok=True)
        for i, f in enumerate(frases):
            sintetizar(f, dest / f"{i:02d}.wav", voz)
        print(f"[Voz] {voz}: {len(frases)} pistas")
