"""Memoria del bot: qué ya se vio, qué está pendiente de aprobar y qué se publicó.
Todo vive en archivos JSON dentro de /estado y se guarda en el repositorio después de cada corrida."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import config

TZ = ZoneInfo(config.ZONA_HORARIA)


def ahora() -> datetime:
    return datetime.now(TZ)


def _ruta(nombre):
    return config.DIR_ESTADO / f"{nombre}.json"


def cargar(nombre: str, defecto):
    ruta = _ruta(nombre)
    if ruta.exists():
        try:
            return json.loads(ruta.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return defecto


def guardar(nombre: str, datos) -> None:
    config.DIR_ESTADO.mkdir(parents=True, exist_ok=True)
    _ruta(nombre).write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- Historial ----------
def historial() -> dict:
    h = cargar("historial", {})
    h.setdefault("publicados", [])      # publicaciones que ya salieron a Instagram
    h.setdefault("fuentes_vistas", [])  # ids de documentos ya evaluados (no se vuelven a proponer)
    h.setdefault("temas_usados", [])    # temas de contenido de respaldo ya usados
    return h


def marcar_fuentes_vistas(ids: list[str]) -> None:
    h = historial()
    vistos = set(h["fuentes_vistas"])
    vistos.update(ids)
    h["fuentes_vistas"] = sorted(vistos)[-3000:]
    guardar("historial", h)


def registrar_publicado(pub: dict, media_id: str, permalink: str | None) -> None:
    h = historial()
    h["publicados"].append({
        "id": pub["id"],
        "fecha": ahora().isoformat(timespec="minutes"),
        "tipo": pub.get("tipo"),
        "tema": pub.get("tema"),
        "titulo": pub.get("titulo_interno"),
        "fuentes": pub.get("fuentes", []),
        "ig_media_id": media_id,
        "permalink": permalink,
    })
    h["publicados"] = h["publicados"][-500:]
    if pub.get("tema"):
        h["temas_usados"] = (h["temas_usados"] + [pub["tema"]])[-400:]
    guardar("historial", h)


def publicados_desde(dias: int) -> list[dict]:
    limite = ahora() - timedelta(days=dias)
    return [p for p in historial()["publicados"] if datetime.fromisoformat(p["fecha"]) >= limite]


def publicados_hoy() -> int:
    hoy = ahora().date()
    return sum(1 for p in historial()["publicados"] if datetime.fromisoformat(p["fecha"]).date() == hoy)


# ---------- Borradores pendientes de aprobación ----------
def pendientes() -> dict:
    return cargar("pendientes", {})


def guardar_pendiente(pub: dict, mensaje_id: int | None, candidato: dict | None) -> None:
    p = pendientes()
    p[pub["id"]] = {
        "creado": ahora().isoformat(timespec="minutes"),
        "estado": "esperando",
        "mensaje_id": mensaje_id,
        "publicacion": pub,
        "candidato": candidato,
    }
    guardar("pendientes", p)


def actualizar_pendiente(pid: str, **cambios) -> None:
    p = pendientes()
    if pid in p:
        p[pid].update(cambios)
        guardar("pendientes", p)


def limpiar_pendientes() -> list[str]:
    """Marca como «caducado» lo que lleva más de HORAS_VIGENCIA_BORRADOR sin aprobarse (se puede
    seguir publicando a mano) y borra del registro todo lo que tenga más de 7 días."""
    p = pendientes()
    caducados = []
    for pid, d in list(p.items()):
        creado = datetime.fromisoformat(d["creado"])
        if d["estado"] == "esperando" and ahora() - creado > timedelta(hours=config.HORAS_VIGENCIA_BORRADOR):
            d["estado"] = "caducado"
            caducados.append(pid)
        if d["estado"] != "esperando" and ahora() - creado > timedelta(days=7):
            del p[pid]
    guardar("pendientes", p)
    return caducados


# ---------- Publicaciones rutinarias (para el resumen del sábado) ----------
def guardar_rutinarias(items: list[dict]) -> None:
    r = cargar("rutinarias", [])
    vistos = {x["id"] for x in r}
    for it in items:
        if it["id"] not in vistos:
            r.append({"id": it["id"], "titulo": it["titulo"], "fecha": it.get("fecha"), "url": it["url"]})
    guardar("rutinarias", r[-200:])


def rutinarias_semana() -> list[dict]:
    from datetime import date
    limite = ahora().date() - timedelta(days=7)
    salida = []
    for x in cargar("rutinarias", []):
        try:
            d, m, a = (int(v) for v in (x.get("fecha") or "").split("/"))
            if date(a, m, d) >= limite:
                salida.append(x)
        except ValueError:
            continue
    return salida
