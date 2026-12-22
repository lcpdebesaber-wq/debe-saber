"""Ficha «Publicar en TikTok» dentro de Telegram, conforme a las guías de Direct Post de TikTok:
cuenta destino visible, privacidad elegida a mano (sin valor por defecto), interacciones desmarcadas por defecto,
divulgación de contenido comercial, declaración de uso de música, vista previa, consentimiento explícito y estado.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from . import config, estado, telegram, tiktok

ETIQUETAS = {"PUBLIC_TO_EVERYONE": "🌎 Todos", "MUTUAL_FOLLOW_FRIENDS": "👥 Amigos",
             "FOLLOWER_OF_CREATOR": "➕ Seguidores", "SELF_ONLY": "🔒 Solo yo"}
MUSICA = "https://www.tiktok.com/legal/page/global/music-usage-confirmation/en"
MARCA = "https://www.tiktok.com/legal/page/global/bc-policy/en"


def _fichas() -> dict:
    return estado.cargar("tiktok_fichas", {})


def _guardar(f: dict) -> None:
    todas = _fichas()
    todas[f["pid"]] = f
    for viejo in sorted(todas, key=lambda k: todas[k].get("creado", ""))[:-20]:
        del todas[viejo]
    estado.guardar("tiktok_fichas", todas)


def _duracion(ruta: Path) -> float:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        return float(out)
    except Exception:
        return 0.0


def _opciones(info: dict) -> list[str]:
    ops = info.get("privacy_level_options") or ["SELF_ONLY"]
    if config.TIKTOK_PRIVACIDAD == "SELF_ONLY":  # app sin auditar: TikTok solo admite «Solo yo»
        ops = [o for o in ops if o == "SELF_ONLY"] or ["SELF_ONLY"]
    return ops


def _texto(f: dict) -> str:
    l = [f"🎵 PUBLICAR EN TIKTOK", f"Cuenta: {f['cuenta']}", "",
         f"📝 Título (responde a este mensaje para cambiarlo):\n{f['titulo'][:900]}", ""]
    l.append("🔐 Privacidad: " + (ETIQUETAS.get(f["privacidad"], f["privacidad"]) if f["privacidad"] else "— elige una —"))
    if config.TIKTOK_PRIVACIDAD == "SELF_ONLY":
        l.append("   (Mientras TikTok no apruebe la app, solo se permite «Solo yo».)")
    inter = []
    for c, n in (("comentar", "Comentarios"), ("duo", "Dúo"), ("stitch", "Stitch")):
        if f["bloqueado"].get(c):
            inter.append(f"🚫 {n} (desactivado en tu cuenta)")
        else:
            inter.append(f"{'☑' if f[c] else '☐'} {n}")
    l.append("💬 Interacciones: " + " · ".join(inter))
    l.append("💼 Contenido comercial: " + ("Sí" if f["comercial"] else "No"))
    if f["comercial"]:
        l.append(f"   {'☑' if f['tu_marca'] else '☐'} Tu marca · {'☑' if f['de_marca'] else '☐'} Contenido de marca")
        if f["de_marca"]:
            l.append("   ℹ️ Se etiquetará como «Colaboración pagada». El contenido de marca no puede ser privado.")
        elif f["tu_marca"]:
            l.append("   ℹ️ Se etiquetará como «Contenido promocional».")
        else:
            l.append("   ⚠️ Indica si promociona tu marca, a un tercero o ambos para poder publicar.")
    l.append("")
    if f["comercial"] and f["de_marca"]:
        l.append(f"Al publicar aceptas la Política de contenido de marca ({MARCA}) y la Confirmación de uso de música "
                 f"({MUSICA}) de TikTok.")
    else:
        l.append(f"Al publicar aceptas la Confirmación de uso de música de TikTok ({MUSICA}).")
    if f.get("estado"):
        l += ["", f["estado"]]
    return "\n".join(l)


def _teclado(f: dict) -> dict:
    if f.get("cerrada"):
        return {"inline_keyboard": []}
    p = f["pid"]
    filas = [[{"text": ("● " if f["privacidad"] == o else "") + ETIQUETAS.get(o, o), "callback_data": f"tt|{p}|priv|{o}"}
              for o in f["opciones"] if not (o == "SELF_ONLY" and f["comercial"] and f["de_marca"])]]
    filas.append([{"text": f"{'☑' if f[c] else '☐'} {n}", "callback_data": f"tt|{p}|{c}"}
                  for c, n in (("comentar", "Comentarios"), ("duo", "Dúo"), ("stitch", "Stitch"))
                  if not f["bloqueado"].get(c)])
    fila = [{"text": f"💼 Comercial: {'Sí' if f['comercial'] else 'No'}", "callback_data": f"tt|{p}|comercial"}]
    if f["comercial"]:
        fila += [{"text": f"{'☑' if f['tu_marca'] else '☐'} Tu marca", "callback_data": f"tt|{p}|tu_marca"},
                 {"text": f"{'☑' if f['de_marca'] else '☐'} De marca", "callback_data": f"tt|{p}|de_marca"}]
    filas.append(fila)
    listo = _falta(f) is None
    filas.append([{"text": "🎵 Publicar en TikTok" if listo else "🎵 Publicar (falta elegir)", "callback_data": f"tt|{p}|publicar"},
                  {"text": "✖ Omitir", "callback_data": f"tt|{p}|omitir"}])
    return {"inline_keyboard": [x for x in filas if x]}


def _falta(f: dict) -> str | None:
    if not f["privacidad"]:
        return "Elige primero la privacidad del video."
    if f["comercial"] and not (f["tu_marca"] or f["de_marca"]):
        return "Indica si el video promociona tu marca, a un tercero o ambos."
    if f["comercial"] and f["de_marca"] and f["privacidad"] == "SELF_ONLY":
        return "El contenido de marca no puede ser «Solo yo»: elige otra privacidad."
    return None


def _refrescar(f: dict) -> None:
    try:
        telegram._api("editMessageText", {"chat_id": config.TELEGRAM_CHAT_ID, "message_id": f["mensaje_id"],
                                          "text": _texto(f)[:4000], "disable_web_page_preview": True,
                                          "reply_markup": json.dumps(_teclado(f))})
    except Exception as e:
        if "not modified" not in str(e):
            print(f"[TikTok] no se pudo actualizar la ficha: {e}")


def crear(pid: str, ruta: Path, titulo: str) -> None:
    """Se llama cuando el reel ya salió en Instagram. No sube nada a TikTok hasta que el usuario lo confirme."""
    info = tiktok._post("/post/publish/creator_info/query/")
    cuenta = info.get("creator_nickname") or info.get("creator_username") or "tu cuenta"
    dur, maxima = _duracion(ruta), int(info.get("max_video_post_duration_sec") or 600)
    if dur and dur > maxima:
        telegram.aviso(f"⚠️ TikTok: el video dura {dur:.0f} s y tu cuenta permite máximo {maxima} s. No se puede publicar.")
        return
    f = {"pid": pid, "ruta": str(ruta), "titulo": titulo[:2200], "cuenta": cuenta, "creado": estado.ahora().isoformat(),
         "opciones": _opciones(info), "privacidad": None, "comentar": False, "duo": False, "stitch": False,
         "comercial": False, "tu_marca": False, "de_marca": False,
         "bloqueado": {"comentar": bool(info.get("comment_disabled")), "duo": bool(info.get("duet_disabled")),
                       "stitch": bool(info.get("stitch_disabled"))}}
    with open(ruta, "rb") as v:  # vista previa: el video exacto que se subirá
        m = telegram._api("sendVideo", {"chat_id": config.TELEGRAM_CHAT_ID, "caption": "👀 Vista previa para TikTok",
                                        "supports_streaming": "true"}, {"video": v})
    f["preview_id"] = m.get("message_id")
    m = telegram._api("sendMessage", {"chat_id": config.TELEGRAM_CHAT_ID, "text": _texto(f)[:4000],
                                      "disable_web_page_preview": True, "reply_markup": json.dumps(_teclado(f))})
    f["mensaje_id"] = m["message_id"]
    _guardar(f)


def ficha_por_mensaje(mensaje_id: int | None) -> str | None:
    if not mensaje_id:
        return None
    return next((p for p, f in _fichas().items() if f.get("mensaje_id") == mensaje_id and not f.get("cerrada")), None)


def cambiar_titulo(pid: str, texto: str) -> None:
    f = _fichas().get(pid)
    if f and not f.get("cerrada"):
        f["titulo"] = texto[:2200]
        _guardar(f)
        _refrescar(f)


def atender(dato: str) -> None:
    """dato = «pid|campo[|valor]» desde un botón de la ficha."""
    partes = dato.split("|")
    pid, campo, valor = partes[0], partes[1], (partes[2] if len(partes) > 2 else None)
    f = _fichas().get(pid)
    if not f or f.get("cerrada"):
        return
    f["estado"] = None
    if campo == "priv" and valor in f["opciones"]:
        f["privacidad"] = valor
    elif campo in ("comentar", "duo", "stitch") and not f["bloqueado"].get(campo):
        f[campo] = not f[campo]
    elif campo in ("comercial", "tu_marca", "de_marca"):
        f[campo] = not f[campo]
        if not f["comercial"]:
            f["tu_marca"] = f["de_marca"] = False
        if f["de_marca"] and f["privacidad"] == "SELF_ONLY":
            f["privacidad"] = None
            f["estado"] = "ℹ️ Quité «Solo yo»: el contenido de marca no puede ser privado. Elige otra privacidad."
    elif campo == "omitir":
        f["cerrada"] = True
        f["estado"] = "✖ No se publicará en TikTok."
    elif campo == "publicar":
        falta = _falta(f)
        if falta:
            f["estado"] = f"⚠️ {falta}"
        else:
            f["cerrada"] = True
            f["estado"] = "⏳ Subiendo a TikTok… El procesamiento puede tardar unos minutos y el video podría no verse en tu perfil de inmediato."
            _guardar(f)
            _refrescar(f)
            try:
                res = tiktok.publicar_video(Path(f["ruta"]), f["titulo"], ajustes=f)
                f["estado"] = ("✅ Publicado en TikTok." if res == "PUBLISH_COMPLETE"
                               else "⏳ TikTok sigue procesando el video; aparecerá en tu perfil en unos minutos.")
            except Exception as e:
                f["estado"] = f"⚠️ No se publicó en TikTok: {e}"
    _guardar(f)
    _refrescar(f)


# ------------------------------------------------------------------ modo manual (lo subes tú desde el teléfono)
ETIQUETAS_TIKTOK = "#SAT #Impuestos #Contabilidad #FinanzasPersonales #Contador #AprendeEnTikTok #DebeSaber"


def texto_manual(caption: str) -> str:
    """Texto corto para TikTok: las primeras ideas del caption + hashtags propios de TikTok."""
    import re
    lineas = [l.strip() for l in caption.splitlines()
              if l.strip() and not l.strip().startswith(("#", "💬")) and "link en bio" not in l.lower()
              and not l.lower().startswith(("fuente", "resumen informativo"))]
    cuerpo = ""
    for l in lineas:
        if len(cuerpo) + len(l) > 280:
            break
        cuerpo += l + "\n"
    cuerpo = re.sub(r"https?://\S+", "", cuerpo).strip()
    mencion = next((l.strip() for l in caption.splitlines() if l.strip().startswith("📗")), "")
    if mencion and mencion not in cuerpo:
        cuerpo = f"{cuerpo}\n\n{mencion}"  # el manual del tema, también en TikTok
    pregunta = next((l.strip() for l in caption.splitlines() if l.strip().startswith("💬")), "")
    if pregunta and pregunta not in cuerpo:
        cuerpo = f"{cuerpo}\n\n{pregunta}"  # la pregunta de cierre también va en TikTok
    return f"{cuerpo}\n\nFuente oficial en el perfil de Instagram @debesaber.mx\n{ETIQUETAS_TIKTOK}"


def manual(pid: str, ruta: Path, caption: str) -> None:
    """Manda el video y el texto listos para subir a mano; un botón deja registro de que ya se subió."""
    import html
    with open(ruta, "rb") as v:
        telegram._api("sendVideo", {"chat_id": config.TELEGRAM_CHAT_ID, "supports_streaming": "true",
                                    "caption": "📲 Para TikTok: mantén presionado el video → Guardar"}, {"video": v})
    texto = texto_manual(caption)
    mensaje = ("🎵 <b>SUBIR A TIKTOK</b>\n1. Guarda el video de arriba.\n2. Toca el texto de abajo para copiarlo.\n"
               "3. En TikTok: <b>+</b> → sube el video → pega el texto → el video ya trae voz; si agregas un sonido en tendencia, ponlo casi sin volumen → Publicar.\n\n"
               f"<pre>{html.escape(texto)}</pre>")
    telegram._api("sendMessage", {"chat_id": config.TELEGRAM_CHAT_ID, "text": mensaje[:4000], "parse_mode": "HTML",
                                  "disable_web_page_preview": True,
                                  "reply_markup": json.dumps({"inline_keyboard": [[{"text": "✅ Ya lo subí", "callback_data": f"tts|{pid}"}]]})})


def marcar_subido(pid: str) -> None:
    reg = estado.cargar("tiktok_manual", {})
    reg[pid] = estado.ahora().isoformat(timespec="minutes")
    estado.guardar("tiktok_manual", reg)
