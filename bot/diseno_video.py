"""Control de diseños de video (Reel y TikTok), pedido por Beto el 4 dic 2026.

Cada video combina tres cosas:
  - apertura: color de la primera pantalla (oscuro, lima, blanco, salvia, salvia claro)
  - entrada: cómo aparecen las palabras (pop, deslizar, subir)
  - ciclo: en qué orden se alternan los colores de las pantallas siguientes

Lo entregado se anota en estado/disenos_video.json. Para el siguiente video se elige la combinación menos usada
recientemente, sin repetir la apertura de los últimos 3 videos ni la entrada y el ciclo del anterior. Así ningún
video empieza siempre con la misma pantalla (antes las noticias abrían siempre en fondo oscuro).
Si se rehace un borrador, conserva el diseño que ya tenía.
"""
from __future__ import annotations

import random
from collections import Counter

from . import estado

APERTURAS = ["oscuro", "lima", "blanco", "salvia", "salviac"]
ENTRADAS = ["pop", "deslizar", "subir"]
CICLOS = [0, 1, 2, 3]
NOMBRES = {"oscuro": "fondo oscuro", "lima": "fondo lima", "blanco": "fondo blanco", "salvia": "fondo salvia",
           "salviac": "fondo salvia claro", "pop": "palabras con pop", "deslizar": "palabras que se deslizan",
           "subir": "palabras que suben"}
ARCHIVO = "disenos_video"
SIN_REPETIR_APERTURA = 3   # la apertura no se repite en los últimos N videos
VENTANA = 12               # para contar qué se ha usado menos
MAXIMO_REGISTRO = 60


def _registro() -> dict:
    r = estado.cargar(ARCHIVO, {})
    r.setdefault("entregados", [])
    return r


def _menos_usado(opciones: list, usados: list, prohibidos: set) -> object:
    libres = [o for o in opciones if o not in prohibidos] or list(opciones)
    cuenta = Counter(usados)
    minimo = min(cuenta.get(o, 0) for o in libres)
    return random.choice([o for o in libres if cuenta.get(o, 0) == minimo])


def elegir(pid: str, guardar: bool = True) -> dict:
    """Devuelve {'apertura', 'entrada', 'ciclo'} para el video `pid` y lo anota en el control."""
    reg = _registro()
    previo = next((d for d in reg["entregados"] if d.get("id") == pid), None)
    if previo:
        return {k: previo[k] for k in ("apertura", "entrada", "ciclo")}
    recientes = reg["entregados"][-VENTANA:]
    ultimo = recientes[-1] if recientes else {}
    diseno = {
        "apertura": _menos_usado(APERTURAS, [d["apertura"] for d in recientes],
                                 {d["apertura"] for d in recientes[-SIN_REPETIR_APERTURA:]}),
        "entrada": _menos_usado(ENTRADAS, [d["entrada"] for d in recientes], {ultimo.get("entrada")}),
        "ciclo": _menos_usado(CICLOS, [d["ciclo"] for d in recientes], {ultimo.get("ciclo")}),
    }
    if guardar:
        reg["entregados"].append({"id": pid, "fecha": estado.ahora().strftime("%Y-%m-%d %H:%M"), **diseno})
        reg["entregados"] = reg["entregados"][-MAXIMO_REGISTRO:]
        estado.guardar(ARCHIVO, reg)
    return diseno


def describir(diseno: dict | None) -> str:
    if not diseno:
        return ""
    return f"abre con {NOMBRES.get(diseno.get('apertura'), diseno.get('apertura'))}, " \
           f"{NOMBRES.get(diseno.get('entrada'), diseno.get('entrada'))}, ciclo de color {diseno.get('ciclo')}"
