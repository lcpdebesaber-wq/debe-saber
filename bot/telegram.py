"""Aprobación con un clic vía un bot privado de Telegram."""
from __future__ import annotations

import json
from pathlib import Path

import requests

from . import config, estado

API = "https://api.telegram.org/bot{token}/{metodo}"


def _api(metodo: str, datos=None, archivos=None):
    r = requests.post(API.format(token=config.TELEGRAM_TOKEN, metodo=metodo), data=datos, files=archivos, timeout=90)
    res = r.json()
    if not res.get("ok"):
        raise RuntimeError(f"Telegram {metodo}: {res}")
    return res["result"]


def aviso(texto: str) -> None:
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


def cerrar_ficha(mensaje_id: int, nota: str) -> None:
    try:
        _api("editMessageReplyMarkup", {"chat_id": config.TELEGRAM_CHAT_ID, "message_id": mensaje_id,
                                        "reply_markup": json.dumps({"inline_keyboard": []})})
        _api("sendMessage", {"chat_id": config.TELEGRAM_CHAT_ID, "text": nota,
                             "reply_to_message_id": mensaje_id, "disable_web_page_preview": True})
    except Exception as e:
        print(f"[Telegram] {e}")


def leer_acciones(espera: int = 0) -> list[dict]:
    """Lee clics y respuestas nuevas (esperando hasta `espera` segundos). Solo acepta las de TU chat."""
    tg = estado.cargar("telegram", {"offset": 0})
    updates = _api("getUpdates", {"offset": tg["offset"], "timeout": espera,
                                  "allowed_updates": json.dumps(["callback_query", "message"])})
    acciones = []
    mapa_mensajes = {d.get("mensaje_id"): pid for pid, d in estado.pendientes().items()}
    for u in updates:
        tg["offset"] = u["update_id"] + 1
        if "callback_query" in u:
            cq = u["callback_query"]
            if str(cq["message"]["chat"]["id"]) != str(config.TELEGRAM_CHAT_ID):
                continue
            try:
                _api("answerCallbackQuery", {"callback_query_id": cq["id"], "text": "Recibido, en un momento…"})
            except Exception:
                pass
            accion, pid = cq["data"].split("|", 1)
            acciones.append({"accion": accion, "id": pid})
        elif "message" in u:
            m = u["message"]
            if str(m["chat"]["id"]) != str(config.TELEGRAM_CHAT_ID):
                continue
            texto = (m.get("text") or "").strip()
            resp = m.get("reply_to_message", {}).get("message_id")
            if resp in mapa_mensajes and texto:
                acciones.append({"accion": "reh", "id": mapa_mensajes[resp], "indicaciones": texto})
            elif texto.lower() in ("/estado", "estado"):
                acciones.append({"accion": "estado"})
            elif texto.lower() in ("/respaldo", "respaldo"):
                acciones.append({"accion": "respaldo"})
    estado.guardar("telegram", tg)
    return acciones
