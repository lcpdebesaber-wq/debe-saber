"""Aprobación con un clic vía un bot privado de Telegram."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests

from . import config, estado

API = "https://api.telegram.org/bot{token}/{metodo}"
ENVIOS = {"sendMessage": "text", "sendVideo": "caption", "sendPhoto": "caption", "editMessageText": "text"}


def _bitacora(direccion: str, texto: str) -> None:
    """Registro breve de lo que el bot manda y lo que se le responde (estado/bitacora.json, últimos 400).
    El repositorio es público: solo la primera línea, sin enlaces largos ni claves."""
    import re
    try:
        linea = next((l.strip() for l in (texto or "").splitlines() if l.strip()), "")
        linea = re.sub(r"[A-Za-z0-9_\-]{32,}", "…", linea)[:200]
        if not linea:
            return
        b = estado.cargar("bitacora", [])
        b.append({"t": estado.ahora().isoformat(timespec="minutes"), "d": direccion, "x": linea})
        estado.guardar("bitacora", b[-400:])
    except Exception as e:
        print(f"[Bitácora] {e}")


def _api(metodo: str, datos=None, archivos=None):
    import time
    for intento in range(4):
        try:
            if archivos:
                for f in archivos.values():
                    if hasattr(f, "seek"):
                        f.seek(0)
            r = requests.post(API.format(token=config.TELEGRAM_TOKEN, metodo=metodo), data=datos, files=archivos, timeout=90)
            break
        except (requests.ConnectionError, requests.Timeout) as e:
            if intento == 3:
                raise
            print(f"[Telegram] {metodo}: {e}; reintento {intento + 1}")
            time.sleep(3 * (intento + 1))
    res = r.json()
    if not res.get("ok"):
        raise RuntimeError(f"Telegram {metodo}: {res}")
    if metodo in ENVIOS and isinstance(datos, dict):
        _bitacora("bot", datos.get(ENVIOS[metodo]) or "")
    return res["result"]


def _limpiar(texto: str) -> str:
    """Evita mandar a Telegram volcados técnicos larguísimos (comandos completos, rutas del servidor)."""
    import re
    texto = re.sub(r"Command '\[.*?\]' (died with <Signals\.\w+: \d+>|returned non-zero exit status \d+)\.?",
                   "el programa de video falló", texto, flags=re.S)
    return texto


def aviso(texto: str) -> None:
    texto = _limpiar(texto)
    try:
        _api("sendMessage", {"chat_id": config.TELEGRAM_CHAT_ID, "text": texto[:4000], "disable_web_page_preview": True})
    except Exception as e:
        print(f"[Telegram] No se pudo enviar aviso: {e}")


def enviar_borrador(pub: dict, imagenes: list[Path], candidato: dict | None) -> int:
    """Manda el carrusel como álbum y, debajo, la ficha de revisión con los botones."""
    medios, archivos = [], {}
    for i, ruta in enumerate(imagenes[:10]):
        clave = f"img{i}"
        archivos[clave] = (ruta.name, ruta.read_bytes(), "image/jpeg")
        medios.append({"type": "photo", "media": f"attach://{clave}"})
    _api("sendMediaGroup", {"chat_id": config.TELEGRAM_CHAT_ID, "media": json.dumps(medios)}, archivos)
    reel = imagenes[0].parent / "reel.mp4" if imagenes else None
    if reel and reel.exists():
        try:
            from .diseno_video import describir
            diseno = describir(pub.get("diseno_video"))
            _api("sendVideo", {"chat_id": config.TELEGRAM_CHAT_ID,
                               "caption": "🎬 Reel de esta publicación" + (f"\nDiseño: {diseno}" if diseno else ""),
                               "supports_streaming": "true", "width": 1080, "height": 1920},
                 {"video": ("reel.mp4", reel.read_bytes(), "video/mp4")})
        except Exception as e:
            print(f"[Telegram] no se pudo mandar el Reel: {e}")

    verif = "\n".join(f"• {v.get('afirmacion')}\n   ↳ «{v.get('respaldo')}»" for v in pub.get("verificacion", [])[:6])
    fuentes = "\n".join(f"• {f.get('nombre')}\n  {f.get('url')}" for f in pub.get("fuentes", []))
    alertas = "\n".join(f"⚠️ {a}" for a in pub.get("alertas", []))
    rel = f" · relevancia {candidato.get('relevancia')}/5 ({candidato.get('razon')})" if candidato else ""
    ficha = (
        f"📝 BORRADOR · {pub['tipo'].upper()}{rel}\n"
        f"{pub.get('titulo_interno','')}\n"
        f"Confianza del redactor: {pub.get('confianza','?')}\n\n"
        f"🔎 FUENTES\n{fuentes}\n\n"
        f"✅ DATOS A VERIFICAR\n{verif or '—'}\n\n"
        + (f"{alertas}\n\n" if alertas else "")
        + (f"👀 Para revisar: {pub['notas_para_revisor']}\n\n" if pub.get("notas_para_revisor") else "")
        + f"✍️ CAPTION\n{pub['caption_final']}\n\n"
        "Para corregir algo, RESPONDE a este mensaje con tus indicaciones y lo rehago."
    )
    botones = {"inline_keyboard": [[
        {"text": "✅ Publicar", "callback_data": f"pub|{pub['id']}"},
        {"text": "🔁 Rehacer", "callback_data": f"reh|{pub['id']}"},
        {"text": "🗑 Descartar", "callback_data": f"des|{pub['id']}"},
    ]]}
    msg = _api("sendMessage", {
        "chat_id": config.TELEGRAM_CHAT_ID,
        "text": ficha[:4090],
        "reply_markup": json.dumps(botones),
        "disable_web_page_preview": True,
    })
    return msg["message_id"]


def quitar_botones(mensaje_id: int) -> None:
    try:
        _api("editMessageReplyMarkup", {"chat_id": config.TELEGRAM_CHAT_ID, "message_id": mensaje_id,
                                        "reply_markup": json.dumps({"inline_keyboard": []})})
    except Exception as e:
        print(f"[Telegram] {e}")


def cerrar_ficha(mensaje_id: int, nota: str) -> None:
    try:
        _api("editMessageReplyMarkup", {"chat_id": config.TELEGRAM_CHAT_ID, "message_id": mensaje_id,
                                        "reply_markup": json.dumps({"inline_keyboard": []})})
        _api("sendMessage", {"chat_id": config.TELEGRAM_CHAT_ID, "text": nota,
                             "reply_to_message_id": mensaje_id, "disable_web_page_preview": True})
    except Exception as e:
        print(f"[Telegram] {e}")


def _responder(texto: str, a_mensaje: int | None = None) -> None:
    datos = {"chat_id": config.TELEGRAM_CHAT_ID, "text": texto, "disable_web_page_preview": True}
    if a_mensaje:
        datos["reply_to_message_id"] = a_mensaje
        datos["allow_sending_without_reply"] = True
    try:
        _api("sendMessage", datos)
    except Exception as e:
        print(f"[Telegram] {e}")


def escribiendo() -> None:
    """Muestra «escribiendo…» en el chat mientras el bot trabaja."""
    try:
        _api("sendChatAction", {"chat_id": config.TELEGRAM_CHAT_ID, "action": "typing"})
    except Exception:
        pass


AYUDA = ("ℹ️ Recibí tu mensaje, pero no hay ningún borrador en espera al que aplicarlo.\n"
         "Para corregir uno: mantén presionada la ficha del borrador → «Responder» y escribe tus indicaciones.\n"
         "Para cambiar la hora: «Publícalo a las 9 am hoy» o «El de las 13:00 que sea a las 9».\n"
         "Comandos: «estado» (resumen del día) · «respaldo» (pedir un post educativo extra) · "
         "«historia» (pedir la historia ¿Verdadero o falso? de hoy) · «consumo» (gasto de IA de la semana) · "
         "«saldo 25» (registrar el saldo de la API; «saldo» solo da el estimado) · "
         "«tiktok» (conectar TikTok) · «métricas» (estadísticas de la semana).")


_VERBO_HORA = r"(?:publ[ií]ca(?:lo|la|r)?|que (?:sea|salga)|s[aá]ca(?:lo|la)|mu[eé]ve(?:lo|la)|p[aá]sa(?:lo|la)|" \
              r"progr[aá]ma(?:lo|la)?|c[aá]mbia(?:lo|la)|ad[eé]lanta(?:lo|la)|r[eé]trasa(?:lo|la)|pon(?:lo|la))"
_HORA = r"a las (\d{1,2})(?:[:.](\d{2}))?\s*(a\.?\s?m\.?|p\.?\s?m\.?|hrs?\.?|horas|de la (?:ma[nñ]ana|tarde|noche))?"
_DE_LAS = re.compile(r"\b(?:el|la) de las (\d{1,2})(?:[:.](\d{2}))?\s*(a\.?\s?m\.?|p\.?\s?m\.?|hrs?\.?|horas)?", re.I)
# Todo el mensaje debe ser solo la orden de hora (AG02, 17 dic: «Pásalo a las 7 láminas» o «el plazo vence a las
# 6 pm» son correcciones del borrador, no cambios de hora).
_SOLO_HORA = re.compile(rf"^\s*(?:(?:ok|oye|mejor|porfa|por favor|y)\s*,?\s*)*{_VERBO_HORA}\s+(?:hoy\s+|ma[nñ]ana\s+)?"
                        rf"{_HORA}\s*(?:,?\s*(hoy|ma[nñ]ana))?\s*(?:,?\s*(?:mejor|porfa|por favor|gracias))?\s*[.!]*\s*$",
                        re.I)


def _a_24h(hora: int, sufijo: str) -> int:
    suf = (sufijo or "").lower().replace(" ", "").replace(".", "")
    if suf.startswith(("p", "delatarde", "delanoche")):
        return hora + 12 if hora < 12 else hora
    if suf.startswith(("a", "delama")):
        return hora  # «12 am» se deja en 12:00: el bot no publica de madrugada
    return hora + 12 if 1 <= hora <= 6 else hora  # «a las 2» = 14:00


def interpretar_horario(texto: str) -> dict | None:
    """«Publícalo a las 9 am hoy», «El de las 13:00 que sea a las 9», «muévelo a las 6:30 pm mañana».
    Devuelve {"hora", "minuto", "dia" ("hoy"/"mañana"/None), "de_las" (["13:00", …]/None)} o None si el mensaje
    no es SOLO una orden de hora. (16 dic 2026: Beto escribió dos mensajes así y el bot no los entendió.)"""
    t = (texto or "").strip()
    if not t or len(t) > 70:
        return None
    de_las = None
    m_de = _DE_LAS.search(t)
    if m_de:
        h0, mi0 = int(m_de.group(1)), int(m_de.group(2) or 0)
        if h0 > 23 or mi0 > 59:
            return None
        opciones = {_a_24h(h0, m_de.group(3))} if m_de.group(3) else {h0, h0 + 12} if h0 < 12 else {h0}
        de_las = sorted(f"{h:02d}:{mi0:02d}" for h in opciones if h <= 23)
        t = (t[:m_de.start()] + t[m_de.end():]).strip(" ,")
    dia_previo = re.match(rf"^.*?{_VERBO_HORA}\s+(hoy|ma[nñ]ana)\s+a las", t, re.I)
    m = _SOLO_HORA.match(t)
    if not m:
        return None
    hora, minuto = _a_24h(int(m.group(1)), m.group(3)), int(m.group(2) or 0)
    if hora > 23 or minuto > 59:
        return None
    dia = (m.group(4) or (dia_previo.group(1) if dia_previo else "") or "").lower()
    dia = "mañana" if dia.startswith("ma") else "hoy" if dia == "hoy" else None
    return {"hora": hora, "minuto": minuto, "dia": dia, "de_las": de_las}


def _borrador_reciente(pendientes: dict) -> str | None:
    """El borrador en espera más reciente de las últimas 48 h (al que se aplica un mensaje suelto de Beto)."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    limite = (datetime.now(ZoneInfo(config.ZONA_HORARIA)) - timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")
    en_espera = [(d.get("creado", ""), pid) for pid, d in pendientes.items()
                 if d.get("estado") == "esperando" and d.get("creado", "") >= limite]
    return max(en_espera)[1] if en_espera else None


def _ficha_de(respuesta_a: int | None, pendientes: dict) -> str | None:
    """Encuentra el borrador al que respondiste, aunque hayas respondido a una de sus imágenes."""
    if not respuesta_a:
        return None
    mejor = None
    for pid, d in pendientes.items():
        mid = d.get("mensaje_id")
        if mid is None:
            continue
        if mid == respuesta_a:
            return pid
        if 0 < mid - respuesta_a <= 10 and (mejor is None or mid < pendientes[mejor]["mensaje_id"]):
            mejor = pid  # respondiste a una imagen del álbum que va justo antes de la ficha
    return mejor


def leer_acciones(espera: int = 0) -> list[dict]:
    """Lee clics y respuestas nuevas (esperando hasta `espera` segundos). Solo acepta las de TU chat.
    Confirma de inmediato cada mensaje recibido para que sepas que el bot está trabajando."""
    tg = estado.cargar("telegram", {"offset": 0})
    updates = _api("getUpdates", {"offset": tg["offset"], "timeout": espera,
                                  "allowed_updates": json.dumps(["callback_query", "message"])})
    acciones = []
    pend = estado.pendientes()
    avisos = {"pub": "📅 Aprobado: lo programo en el mejor horario disponible…",
              "ya": "🚀 Publicando ahora… te confirmo en un momento.",
              "reh": "🔁 Rehaciendo el borrador… llega en 1 a 3 minutos.",
              "des": "🗑 Descartando…",
              "pdfgo": "📄 Va: preparo el carrusel del documento… llega en 1 a 3 minutos.",
              "pdfno": "👍 Cancelado, no preparo nada de ese documento.",
              "drvsi": "📝 Va: preparo el borrador y te lo mando para aprobar en 1 a 3 minutos.",
              "drvno": "👍 Ok, esa no se publica.",
              "tts": "✅ Anotado: ya está en TikTok.",
              "hsi": "📅 Va, lo apruebo a esa hora…",
              "hok": "✅ Historia aprobada.",
              "hreh": "🔁 Preparo otra historia… llega en 1 a 3 minutos.",
              "hdes": "🗑 Historia descartada: hoy no habrá historia."}
    for u in updates:
        tg["offset"] = u["update_id"] + 1
        if "callback_query" in u:
            cq = u["callback_query"]
            if str(cq["message"]["chat"]["id"]) != str(config.TELEGRAM_CHAT_ID):
                continue
            accion, pid = cq["data"].split("|", 1)
            try:
                _api("answerCallbackQuery", {"callback_query_id": cq["id"], "text": "✅ Recibido"})
            except Exception:
                pass
            if accion == "tt":  # botones de la ficha de TikTok: la ficha misma se actualiza
                acciones.append({"accion": "tt", "id": pid})
                continue
            _responder(avisos.get(accion, "✅ Recibido"), cq["message"].get("message_id"))
            acciones.append({"accion": accion, "id": pid, "mensaje_id": cq["message"].get("message_id")})
        elif "message" in u:
            m = u["message"]
            if str(m["chat"]["id"]) != str(config.TELEGRAM_CHAT_ID):
                continue
            doc = m.get("document")
            if doc and (doc.get("mime_type") == "application/pdf" or doc.get("file_name", "").lower().endswith(".pdf")):
                if doc.get("file_size", 0) > 20 * 1024 * 1024:
                    _responder("⚠️ El PDF pesa más de 20 MB, el límite de Telegram para bots. "
                               "Mándame la parte relevante o la liga oficial.", m.get("message_id"))
                    continue
                _responder(f"📄 Recibí «{doc.get('file_name', 'documento.pdf')}». Primero reviso si ya publicamos algo "
                           "de este documento; luego preparo el carrusel. Te aviso en 2 a 4 minutos.", m.get("message_id"))
                acciones.append({"accion": "pdf", "file_id": doc["file_id"], "nombre": doc.get("file_name", "documento.pdf"),
                                 "indicaciones": (m.get("caption") or "").strip()})
                continue
            texto = (m.get("text") or "").strip()
            from . import tiktok_ficha
            tt = tiktok_ficha.ficha_por_mensaje(m.get("reply_to_message", {}).get("message_id"))
            if tt and texto:
                _responder("✏️ Título de TikTok actualizado.", m.get("message_id"))
                acciones.append({"accion": "tttitulo", "id": tt, "texto": texto})
                continue
            pid = _ficha_de(m.get("reply_to_message", {}).get("message_id"), pend)
            hor = interpretar_horario(texto)
            if not hor and len(texto) <= 70 and re.search(_VERBO_HORA, texto, re.I) and re.search(r"\ba las \d", texto) \
                    and re.search(r"\b(lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo)\b", texto, re.I):
                _responder("📅 Para cambiar la hora solo entiendo «hoy» o «mañana» (por ejemplo, «Publícalo mañana a las "
                           "9»). Para otro día, responde a la ficha cuando falte un día.", m.get("message_id"))
                continue
            if hor:
                _bitacora("tú", f"(cambio de horario) {texto}")
                acciones.append({"accion": "horario", "id": pid or "", **hor, "texto": texto})
                continue
            if pid and texto:
                _responder("✅ Recibido. Estoy rehaciendo el borrador con tus indicaciones; "
                           "la nueva versión llega en 1 a 3 minutos.", m.get("message_id"))
                acciones.append({"accion": "reh", "id": pid, "indicaciones": texto})
            elif texto.lower() in ("/estado", "estado"):
                acciones.append({"accion": "estado"})
            elif texto.lower() in ("/metricas", "metricas", "métricas", "estadisticas", "estadísticas"):
                acciones.append({"accion": "metricas"})
            elif texto.lower() in ("/consumo", "consumo", "gasto"):
                acciones.append({"accion": "consumo"})
            elif texto.lower().lstrip("/").split(" ")[0] == "saldo":
                # «saldo 23.50» registra el saldo que ves en console.anthropic.com; «saldo» solo pide el estimado
                partes = texto.split(None, 1)
                acciones.append({"accion": "saldo", "valor": partes[1] if len(partes) > 1 else ""})
            elif texto.lower() in ("/historia", "historia"):
                _responder("📱 Preparo la historia «¿Verdadero o falso?»… llega en 2 a 4 minutos.", m.get("message_id"))
                acciones.append({"accion": "historia"})
            elif texto.lower() in ("/tiktok", "tiktok"):
                acciones.append({"accion": "tiktok"})
            elif texto.lower().startswith(("tiktok ", "/tiktok ")):
                _responder("🎵 Preparando la prueba de TikTok…" if texto.lower().endswith(" prueba") else "🔗 Conectando TikTok…",
                           m.get("message_id"))
                acciones.append({"accion": "tiktok", "codigo": texto.split(None, 1)[1]})
            elif texto.lower() in ("/respaldo", "respaldo"):
                _responder("✅ Recibido. Preparo un post educativo; llega en 1 a 3 minutos.", m.get("message_id"))
                acciones.append({"accion": "respaldo"})
            elif texto.lower() in ("/start", "start"):
                continue
            elif texto and (reciente := _borrador_reciente(pend)):
                # Mensaje suelto (sin «Responder»): va al borrador en espera más reciente, p. ej. el que salió de un
                # documento que Beto guardó en Drive (regla de Beto del 8 dic de 2026: que se atiendan sus solicitudes).
                titulo = (pend[reciente].get("publicacion") or {}).get("titulo") or reciente
                _responder(f"✅ Recibido. Lo aplico al borrador más reciente («{titulo[:80]}»); la nueva versión "
                           "llega en 1 a 3 minutos. Si era para otro, responde a su ficha.", m.get("message_id"))
                acciones.append({"accion": "reh", "id": reciente, "indicaciones": texto})
            else:
                if texto:
                    _bitacora("tú", f"(mensaje sin borrador) {texto}")
                _responder(AYUDA, m.get("message_id"))
    estado.guardar("telegram", tg)
    for a in acciones:
        if a["accion"] == "tiktok" and a.get("codigo"):
            _bitacora("tú", "tiktok prueba" if a["codigo"].lower() == "prueba" else "tiktok (código de autorización)")
        else:
            extra = a.get("indicaciones") or a.get("texto") or a.get("nombre") or ""
            _bitacora("tú", f"{a['accion']} {a.get('id', '')} {extra}".strip())
    if acciones:
        escribiendo()
    return acciones


def descargar(file_id: str) -> bytes:
    info = _api("getFile", {"file_id": file_id})
    url = f"https://api.telegram.org/file/bot{config.TELEGRAM_TOKEN}/{info['file_path']}"
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    return r.content


def preguntar(texto: str, botones: list[tuple[str, str]]) -> None:
    teclado = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in botones]]}
    _api("sendMessage", {"chat_id": config.TELEGRAM_CHAT_ID, "text": texto[:4000],
                         "reply_markup": json.dumps(teclado), "disable_web_page_preview": True})


def enviar_historia(hid: str, h: dict, video, hora: str) -> int:
    """Manda el video de la historia con su ficha y botones. Devuelve el id del mensaje de la ficha."""
    _api("sendVideo", {"chat_id": config.TELEGRAM_CHAT_ID, "supports_streaming": "true", "width": 1080, "height": 1920,
                       "caption": f"📱 HISTORIA · ¿Verdadero o falso? · se publica a las {hora}"},
         {"video": ("historia.mp4", video.read_bytes(), "video/mp4")})
    ficha = (f"📱 HISTORIA DEL DÍA ({hid})\n\n«{h['afirmacion'].replace('**', '')}»\n➡️ {h['veredicto']}\n\n"
             f"{h['explicacion'].replace('**', '')}\n\n📚 FUENTE\n{h['fuente']}\n{h.get('url', '')}\n"
             f"↳ «{h.get('cita', '')}»\n\n🔎 Para revisar: {h.get('notas_para_revisor') or '—'}\n\n"
             f"Si la apruebas, sale a las {hora}. Si la apruebas después de esa hora, sale en cuanto la apruebes (hasta las 22:30).")
    teclado = {"inline_keyboard": [[{"text": "✅ Aprobar", "callback_data": f"hok|{hid}"},
                                    {"text": "🔁 Otra", "callback_data": f"hreh|{hid}"},
                                    {"text": "🗑 Hoy no", "callback_data": f"hdes|{hid}"}]]}
    r = _api("sendMessage", {"chat_id": config.TELEGRAM_CHAT_ID, "text": ficha[:4000],
                             "reply_markup": json.dumps(teclado), "disable_web_page_preview": True})
    return r["message_id"]
