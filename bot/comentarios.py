"""Comentarios abiertos solo en videos (Reels). Los carruseles siguen cerrados.

Cada 30 minutos se revisan los reels de los últimos 60 días: se ocultan comentarios con enlaces, teléfonos,
promesas de dinero o insultos, y te llegan a Telegram los comentarios nuevos para responderlos o usarlos como temas.
"""
from __future__ import annotations

import re
from datetime import timedelta

from . import estado, instagram

# Pedir contacto (se permite si el comentario trae la palabra clave de venta).
PATRON_CONTACTO = r"whats ?app|telegram|escr[ií]beme|mand(a|e)me (un )?(dm|mensaje)|\bdm\b"
PATRONES = [
    r"https?://|www\.|\.com\b|\.mx\b|bit\.ly|wa\.me",
    r"\+?\d[\d\s\-]{8,}\d",                         # teléfonos
    PATRON_CONTACTO,
    r"inversi[oó]n|criptomoneda|bitcoin|forex|gana dinero|ganancias diarias|trading|duplica",
    r"pendej|idiota|imb[eé]cil|est[uú]pid|chinga|puto|puta|verga|culer",
    r"hackeo|recupera(r)? (tu )?cuenta|pr[eé]stamo inmediato",
]
_RX = re.compile("|".join(PATRONES), re.I)

# Palabras clave de venta (DEC-2026-064): quien comenta «FACTURA» pide el enlace a los manuales. Esos comentarios
# no se ocultan aunque digan «mándame DM» o «escríbeme»; enlaces, teléfonos, estafas e insultos sí se ocultan.
PALABRAS_CLAVE_VENTA = ["facturas?"]
_RX_CLAVE = re.compile(r"\b(" + "|".join(PALABRAS_CLAVE_VENTA) + r")\b", re.I)
_RX_SIN_CONTACTO = re.compile("|".join(p for p in PATRONES if p is not PATRON_CONTACTO), re.I)


def tiene_palabra_clave(texto: str) -> bool:
    return bool(_RX_CLAVE.search(texto or ""))


def es_spam(texto: str) -> bool:
    if tiene_palabra_clave(texto):
        return bool(_RX_SIN_CONTACTO.search(texto or ""))
    return bool(_RX.search(texto or ""))


# Comentarios que piden asesoría sobre su caso: te llega una respuesta sugerida para copiar (no se responde sola)
_RX_ASESORIA = re.compile(
    r"\b(mi caso|en mi caso|yo tengo|yo vendo|me conviene|qu[eé] hago|qu[eé] r[eé]gimen|cu[aá]nto (me toca|pago|tengo)|"
    r"tengo que|debo|puedo|me toca|me ayudas|ay[uú]dame|asesor[ií]a)\b", re.I)
RESPUESTA_ASESORIA = ("¡Gracias por comentar! Aquí compartimos resúmenes informativos de fuentes oficiales, no asesoría "
                      "personal. Para tu caso, revisa el documento original (el enlace está en los comentarios o en la "
                      "leyenda) y consulta con un contador de tu confianza o con Prodecon, que orienta gratis.")


def pide_asesoria(texto: str) -> bool:
    return bool(_RX_ASESORIA.search(texto or ""))


def _reels_recientes() -> list[dict]:
    from datetime import datetime
    limite = estado.ahora() - timedelta(days=60)
    res = instagram._get(f"{instagram.config.IG_USER_ID}/media",
                         {"fields": "id,media_product_type,timestamp,caption,is_comment_enabled", "limit": 50})
    # Reels y, además, los carruseles de noticias (que quedan con comentarios abiertos por el enlace a la fuente)
    return [{"ig_reel_id": m["id"], "titulo": (m.get("caption") or "").split("\n")[0]}
            for m in res.get("data", []) if (m.get("media_product_type") == "REELS" or m.get("is_comment_enabled"))
            and datetime.fromisoformat(m["timestamp"].replace("+0000", "+00:00")) >= limite]


def moderar() -> list[str]:
    """Oculta lo que es spam y devuelve los comentarios nuevos legítimos (texto para Telegram)."""
    vistos = set(estado.cargar("comentarios_vistos", []))
    nuevos = []
    for p in _reels_recientes():
        try:
            res = instagram._get(f"{p['ig_reel_id']}/comments", {"fields": "id,text,username,hidden", "limit": 50})
        except Exception as e:
            print(f"[Comentarios] {p['ig_reel_id']}: {e}")
            continue
        for c in res.get("data", []):
            if c["id"] in vistos:
                continue
            vistos.add(c["id"])
            if (c.get("username") or "").lower() == instagram.config.USUARIO_IG.lstrip("@").lower():
                continue  # comentarios de la propia cuenta (p. ej. el enlace a la fuente)
            if es_spam(c.get("text", "")):
                try:
                    instagram._post(c["id"], {"hide": "true"})
                    print(f"[Comentarios] oculto {c['id']}")
                except Exception as e:
                    print(f"[Comentarios] no pude ocultar {c['id']}: {e}")
                continue
            aviso = f"💬 @{c.get('username', '?')} en «{(p.get('titulo') or '')[:50]}»:\n{c.get('text', '')[:300]}"
            if tiene_palabra_clave(c.get("text", "")):
                aviso += "\n\n🛒 Pide el enlace de los manuales: mándale por mensaje directo la respuesta tipo del lanzamiento."
            elif pide_asesoria(c.get("text", "")):
                aviso += f"\n\n✍️ Parece pedir asesoría. Respuesta sugerida:\n{RESPUESTA_ASESORIA}"
            nuevos.append(aviso)
    estado.guardar("comentarios_vistos", sorted(vistos)[-5000:])
    return nuevos


def abrir_en_reels() -> int:
    """Activa los comentarios en los reels ya publicados (los carruseles no se tocan)."""
    n = 0
    res = instagram._get(f"{instagram.config.IG_USER_ID}/media", {"fields": "id,media_product_type", "limit": 100})
    for m in res.get("data", []):
        if m.get("media_product_type") == "REELS":
            try:
                instagram._post(m["id"], {"comment_enabled": "true"})
                n += 1
            except Exception as e:
                print(f"[Comentarios] {m['id']}: {e}")
    return n
