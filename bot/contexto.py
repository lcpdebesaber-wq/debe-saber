"""Mantiene vivo CONTEXTO.md: el bot reescribe cada domingo la sección «Estado actual (automático)» con datos reales
(sin IA, sin costo) y una vez al mes le manda a Beto una copia del archivo por Telegram."""
from __future__ import annotations

import json
import re
from datetime import timedelta

from . import config, estado

ARCHIVO = config.RAIZ / "CONTEXTO.md"
INICIO, FIN = "<!-- AUTO:INICIO -->", "<!-- AUTO:FIN -->"
NOMBRES = {"cambio": "Noticia", "caso": "Para quien va empezando", "en_corto": "En corto", "paso": "Cómo funciona",
           "error": "Error común", "checklist": "Checklist", "mito": "Mito", "semana": "Semana",
           "calendario": "Calendario"}


def _bloque() -> str:
    ahora = estado.ahora()
    hace7 = (ahora - timedelta(days=7)).isoformat()
    pubs = [p for p in estado.historial()["publicados"] if p.get("fecha", "") >= hace7]
    medidas = estado.cargar("metricas", {})
    alcance = {v.get("pub"): v for v in medidas.values()}
    seg = estado.cargar("seguidores", {})
    ult_seg = (sorted(seg.items())[-1] if seg else ("—", "—"))
    hace7d = (ahora - timedelta(days=7)).date().isoformat()
    previo = next((v for k, v in sorted(seg.items(), reverse=True) if k <= hace7d), None)
    try:
        from . import horarios
        h = horarios.actuales()
        txt_h = f"L-V {', '.join(h['laboral'])} · sáb {', '.join(h['sabado'])} · dom {', '.join(h['domingo'])}"
    except Exception:
        txt_h = "—"
    consumo = estado.cargar("consumo", {})
    gasto = 0.0
    for dia, d in (consumo.items() if isinstance(consumo, dict) else []):
        if dia >= hace7d and isinstance(d, dict):
            gasto += sum(v.get("usd", 0) for v in d.values() if isinstance(v, dict)) if "usd" not in d else d["usd"]
    pend = estado.pendientes()
    esperando = sum(1 for v in pend.values() if v.get("estado") == "esperando")
    programados = sum(1 for v in pend.values() if v.get("estado") == "programado")
    tiktok = sum(1 for f in estado.cargar("tiktok_manual", {}).values() if f >= hace7)
    l = [INICIO, f"_Actualizado por el bot el {ahora:%d/%m/%Y %H:%M}. No edites esta sección a mano: se reescribe cada domingo._", ""]
    l.append(f"- **Seguidores en Instagram:** {ult_seg[1]} (al {ult_seg[0]})"
             + (f", {int(ult_seg[1]) - int(previo):+d} en la semana" if previo not in (None, "—") and str(ult_seg[1]).isdigit() else ""))
    l.append(f"- **Publicado en los últimos 7 días:** {len(pubs)} · **subidos a TikTok:** {tiktok}")
    for p in pubs[-12:]:
        m = alcance.get(p["id"], {})
        l.append(f"  - {p['fecha'][:10]} · {NOMBRES.get(p.get('tipo'), p.get('tipo'))} · {(p.get('titulo') or '')[:80]}"
                 + (f" — alcance {m.get('reach')}, guardados {m.get('saved')}, compartidos {m.get('shares')}" if m else ""))
    l.append(f"- **Horarios vigentes:** {txt_h}")
    l.append(f"- **Gasto en la API de Claude (7 días):** ~{gasto:.2f} USD" if gasto else "- **Gasto en la API de Claude (7 días):** ver reporte del domingo en Telegram")
    l.append(f"- **En cola:** {esperando} borrador(es) esperando aprobación · {programados} programado(s)")
    l.append(FIN)
    return "\n".join(l)


def actualizar() -> bool:
    """Reescribe la sección automática. Devuelve True si cambió el archivo."""
    if not ARCHIVO.exists():
        return False
    texto = ARCHIVO.read_text(encoding="utf-8")
    nuevo_bloque = _bloque()
    if INICIO in texto and FIN in texto:
        nuevo = re.sub(re.escape(INICIO) + r".*?" + re.escape(FIN), lambda _: nuevo_bloque, texto, flags=re.S)
    else:
        nuevo = texto.rstrip() + "\n\n## Estado actual (automático)\n\n" + nuevo_bloque + "\n"
    if nuevo != texto:
        ARCHIVO.write_text(nuevo, encoding="utf-8")
        return True
    return False


def enviar_copia() -> None:
    """Copia mensual de CONTEXTO.md a Telegram (respaldo fuera de GitHub y para actualizar el proyecto de Claude)."""
    from . import telegram
    with open(ARCHIVO, "rb") as f:
        telegram._api("sendDocument", {"chat_id": config.TELEGRAM_CHAT_ID,
                                       "caption": "📘 Copia mensual de CONTEXTO.md. Súbela al proyecto «Debe Saber» "
                                                  "de Claude para reemplazar la anterior."},
                      {"document": ("CONTEXTO.md", f, "text/markdown")})
