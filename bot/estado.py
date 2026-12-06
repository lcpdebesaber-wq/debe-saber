"""Memoria del bot: qué ya se vio, qué está pendiente de aprobar y qué se publicó.
Todo vive en archivos JSON dentro de /estado y se guarda en el repositorio después de cada corrida."""
from __future__ import annotations

import json
from pathlib import Path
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


def _url_clave(url: str) -> str:
    """Normaliza una URL para reconocer el mismo documento aunque cambie el formato del enlace."""
    import re
    from urllib.parse import parse_qs, urlparse
    u = urlparse((url or "").strip().lower())
    host = u.netloc.replace("www.", "")
    q = parse_qs(u.query)
    if "codigo" in q:  # DOF: el código identifica la nota
        return f"dof:{q['codigo'][0]}"
    return host + re.sub(r"/+$", "", u.path)


def _titulo_clave(t: str) -> str:
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", (t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", t))


def ya_visto(c: dict) -> bool:
    """¿Ya se evaluó, propuso, publicó o descartó este documento antes? (por id, por URL o por título casi igual)."""
    from difflib import SequenceMatcher
    h = historial()
    if c.get("id") in set(h["fuentes_vistas"]):
        return True
    if c.get("codigo") and f"dof:{str(c['codigo']).lower()}" in set(h.get("urls_vistas", [])):
        return True
    if c.get("url") and _url_clave(c["url"]) in set(h.get("urls_vistas", [])):
        return True
    t = _titulo_clave(c.get("titulo", ""))
    if len(t) >= 20:
        for v in h.get("titulos_vistos", []):
            if SequenceMatcher(None, t, v).ratio() >= 0.85:
                return True
    return False


def marcar_candidatos_vistos(candidatos: list[dict]) -> None:
    h = historial()
    urls = set(h.get("urls_vistas", []))
    titulos = list(h.get("titulos_vistos", []))
    for c in candidatos:
        if c.get("url"):
            urls.add(_url_clave(c["url"]))
        if c.get("codigo"):
            urls.add(f"dof:{str(c['codigo']).lower()}")
        t = _titulo_clave(c.get("titulo", ""))
        if len(t) >= 20 and t not in titulos:
            titulos.append(t)
    h["urls_vistas"] = sorted(urls)[-3000:]
    h["titulos_vistos"] = titulos[-1500:]
    guardar("historial", h)
    marcar_fuentes_vistas([c["id"] for c in candidatos if c.get("id")])


def sembrar_vistos() -> None:
    """Una sola vez: registra como vistos los documentos de borradores anteriores (propuestos, descartados,
    caducados o publicados), para que ninguno se vuelva a proponer."""
    h = historial()
    if h.get("vistos_sembrados"):
        return
    previos = []
    for d in pendientes().values():
        if d.get("candidato"):
            previos.append(d["candidato"])
        for f in (d.get("publicacion") or {}).get("fuentes") or []:
            if f.get("url"):
                previos.append({"url": f["url"], "titulo": ""})
    marcar_candidatos_vistos(previos)
    h = historial()
    h["vistos_sembrados"] = True
    guardar("historial", h)


def marcar_fuentes_vistas(ids: list[str]) -> None:
    h = historial()
    vistos = set(h["fuentes_vistas"])
    vistos.update(ids)
    h["fuentes_vistas"] = sorted(vistos)[-3000:]
    guardar("historial", h)


def registrar_reel(pub_id: str, reel_id: str) -> None:
    h = historial()
    for p in reversed(h["publicados"]):
        if p["id"] == pub_id:
            p["ig_reel_id"] = reel_id
            break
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
        if d["estado"] not in ("esperando", "programado") and ahora() - creado > timedelta(days=7):
            del p[pid]
    guardar("pendientes", p)
    limpiar_textos_pdf(p)
    return caducados


def limpiar_textos_pdf(p: dict | None = None) -> list[str]:
    """Borra de estado/pdfs/ los textos de documentos del Drive o de Telegram que ya no hacen falta.

    El repositorio es público: un texto solo se conserva mientras su borrador puede rehacerse o publicarse
    (esperando, programado, caducado, rehecho, publicando) o mientras el documento sigue en espera.
    Un texto sin borrador vivo espera 24 horas antes de borrarse, por si su borrador aún se está preparando.
    Decisión de Beto (auditoría de la red de agentes, 5 dic 2026, opción A)."""
    carpeta = config.DIR_ESTADO / "pdfs"
    if not carpeta.exists():
        return []
    p = pendientes() if p is None else p
    vivos = {"esperando", "programado", "caducado", "rehecho", "publicando"}
    en_uso = {Path((d.get("candidato") or {}).get("texto_archivo", "")).name
              for d in p.values() if d.get("estado") in vivos}
    en_uso |= {Path((d.get("candidato") or {}).get("texto_archivo", "")).name
               for d in cargar("pdfs_en_espera", {}).values()}
    # Un texto sin borrador vivo se borra en la siguiente limpieza después de 24 horas de verlo así
    # (la fecha del archivo no sirve: GitHub Actions la reinicia en cada checkout).
    vistos = cargar("textos_pdf_sin_uso", {})
    hoy = ahora()
    borrados = []
    for f in carpeta.glob("*.txt"):
        if f.name in en_uso:
            vistos.pop(f.name, None)
            continue
        desde = datetime.fromisoformat(vistos.setdefault(f.name, hoy.isoformat(timespec="minutes")))
        if hoy - desde > timedelta(hours=24):
            f.unlink()
            vistos.pop(f.name, None)
            borrados.append(f.name)
    vistos = {k: v for k, v in vistos.items() if (carpeta / k).exists()}
    guardar("textos_pdf_sin_uso", vistos)
    return borrados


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
