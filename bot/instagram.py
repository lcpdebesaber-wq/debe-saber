"""Publicación en Instagram con la API oficial de Meta (graph.facebook.com, token de usuario del sistema)."""
from __future__ import annotations

import time

import requests

from . import config


def _tok() -> str:
    """Token para publicar y leer. Prefiere el de la Página (derivado de IG_INSIGHTS_TOKEN, no caduca y tiene
    instagram_content_publish); si no está configurado o falla, usa el token original."""
    if config.IG_INSIGHTS_TOKEN:
        try:
            from . import metricas
            t = metricas._token()
            if t:
                return t
        except Exception as e:
            print(f"[Instagram] sin token de Página, uso el original: {e}")
    return config.IG_ACCESS_TOKEN


def _post(ruta: str, datos: dict) -> dict:
    datos = {**datos, "access_token": _tok()}
    r = requests.post(f"{config.IG_API}/{ruta}", data=datos, timeout=90)
    res = r.json()
    if "error" in res:
        raise RuntimeError(f"Instagram {ruta}: {res['error'].get('message')}")
    return res


def _get(ruta: str, params: dict, token: str | None = None) -> dict:
    params = {**params, "access_token": token or _tok()}
    res = requests.get(f"{config.IG_API}/{ruta}", params=params, timeout=60).json()
    if "error" in res:
        raise RuntimeError(f"Instagram {ruta}: {res['error'].get('message')}")
    return res


def _esperar(contenedor: str, intentos: int = 20) -> None:
    for _ in range(intentos):
        estado = _get(contenedor, {"fields": "status_code"}).get("status_code")
        if estado == "FINISHED":
            return
        if estado in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Contenedor {contenedor} terminó en {estado}")
        time.sleep(4 if intentos <= 20 else 8)
    raise RuntimeError("Instagram tardó demasiado en procesar las imágenes")


def publicar(urls_imagenes: list[str], caption: str, textos_alt: list[str] | None = None) -> tuple[str, str | None]:
    """Publica una imagen o un carrusel. Devuelve (id de la publicación, enlace permanente)."""
    uid = config.IG_USER_ID
    textos_alt = textos_alt or [""] * len(urls_imagenes)
    if len(urls_imagenes) == 1:
        cont = _post(f"{uid}/media", {"image_url": urls_imagenes[0], "caption": caption, "alt_text": textos_alt[0]})["id"]
    else:
        hijos = []
        for url, alt in zip(urls_imagenes[:10], textos_alt):
            hijos.append(_post(f"{uid}/media", {"image_url": url, "is_carousel_item": "true", "alt_text": alt})["id"])
        for h in hijos:
            _esperar(h)
        cont = _post(f"{uid}/media", {"media_type": "CAROUSEL", "children": ",".join(hijos), "caption": caption})["id"]
    _esperar(cont)
    media_id = _post(f"{uid}/media_publish", {"creation_id": cont})["id"]
    try:
        permalink = _get(media_id, {"fields": "permalink"}).get("permalink")
    except Exception:
        permalink = None
    return media_id, permalink


def refrescar_token() -> str:
    """Solo para tokens de inicio de sesión de Instagram (60 días). El token de usuario del
    sistema que usa Debe Saber no caduca, así que este paso normalmente no hace falta."""
    r = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": config.IG_ACCESS_TOKEN},
                     timeout=60).json()
    if "access_token" not in r:
        raise RuntimeError(f"No se pudo renovar el token: {r}")
    return r["access_token"]


def comentar(media_id: str, texto: str) -> str:
    """Deja un comentario de la cuenta en la publicación (requiere instagram_manage_comments)."""
    return _post(f"{media_id}/comments", {"message": texto[:2200]})["id"]


def desactivar_comentarios(media_id: str) -> None:
    """Apaga los comentarios de una publicación (requiere el permiso instagram_manage_comments)."""
    _post(media_id, {"comment_enabled": "false"})


def publicaciones() -> list[str]:
    """IDs de todas las publicaciones de la cuenta."""
    ids, params = [], {"fields": "id", "limit": 100}
    ruta = f"{config.IG_USER_ID}/media"
    while ruta:
        res = _get(ruta, params)
        ids += [m["id"] for m in res.get("data", [])]
        siguiente = res.get("paging", {}).get("next")
        if not siguiente:
            break
        ruta, params = siguiente.split(config.IG_API + "/", 1)[1], {}
    return ids


def publicar_historia(ruta_video) -> str:
    """Sube una historia de video desde un archivo local y la publica. Devuelve el id."""
    return publicar_reel(ruta_video, "", tipo="STORIES")[0]


def publicar_reel(ruta_video, caption: str, en_feed: bool = False, tipo: str = "REELS") -> tuple[str, str | None]:
    """Sube un Reel (o una historia, tipo=STORIES) desde un archivo local (subida reanudable) y lo publica."""
    from pathlib import Path
    datos = Path(ruta_video).read_bytes()
    params = {"media_type": tipo, "upload_type": "resumable"}
    if tipo == "REELS":
        params.update(caption=caption, share_to_feed="true" if en_feed else "false")
    cont = _post(f"{config.IG_USER_ID}/media", params)
    r = requests.post(cont["uri"], data=datos, timeout=300, headers={
        "Authorization": f"OAuth {_tok()}", "offset": "0", "file_size": str(len(datos))})
    if r.status_code >= 300:
        raise RuntimeError(f"Instagram: no se pudo subir el video ({r.status_code} {r.text[:200]})")
    _esperar(cont["id"], intentos=60)
    media_id = _post(f"{config.IG_USER_ID}/media_publish", {"creation_id": cont["id"]})["id"]
    try:
        permalink = _get(media_id, {"fields": "permalink"}).get("permalink")
    except Exception:
        permalink = None
    return media_id, permalink
