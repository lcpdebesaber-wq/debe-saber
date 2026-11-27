"""Publicación en la Página de Facebook con la API oficial de Meta (mismo token de usuario del sistema)."""
from __future__ import annotations

import requests

from . import config

_token_pagina: str | None = None


def activo() -> bool:
    return config.FACEBOOK_ACTIVO and bool(config.FB_PAGE_ID and (config.FB_PAGE_TOKEN or config.IG_ACCESS_TOKEN))


def _token() -> str:
    """Token de la Página. Si el secreto guardado es un token de usuario, Meta entrega a partir de él el de la Página."""
    global _token_pagina
    if not _token_pagina:
        base = config.FB_PAGE_TOKEN or config.IG_ACCESS_TOKEN
        res = requests.get(f"{config.IG_API}/{config.FB_PAGE_ID}",
                           params={"fields": "access_token", "access_token": base}, timeout=60).json()
        if res.get("access_token"):
            _token_pagina = res["access_token"]
        elif config.FB_PAGE_TOKEN:
            _token_pagina = config.FB_PAGE_TOKEN  # ya era el token de la Página
        else:
            raise RuntimeError(f"Facebook: no obtuve el token de la Página ({res.get('error', {}).get('message', res)})")
    return _token_pagina


def _post(ruta: str, datos: dict) -> dict:
    r = requests.post(f"{config.IG_API}/{ruta}", data={**datos, "access_token": _token()}, timeout=120)
    res = r.json()
    if "error" in res:
        raise RuntimeError(f"Facebook {ruta}: {res['error'].get('message')}")
    return res


def publicar(urls_imagenes: list[str], texto: str) -> tuple[str, str]:
    """Publica las imágenes como un álbum en el muro de la Página. Devuelve (id, enlace)."""
    pid = config.FB_PAGE_ID
    if len(urls_imagenes) == 1:
        res = _post(f"{pid}/photos", {"url": urls_imagenes[0], "caption": texto})
        post_id = res.get("post_id") or res["id"]
    else:
        fotos = [_post(f"{pid}/photos", {"url": u, "published": "false"})["id"] for u in urls_imagenes[:10]]
        datos = {"message": texto}
        for i, f in enumerate(fotos):
            datos[f"attached_media[{i}]"] = '{"media_fbid":"%s"}' % f
        post_id = _post(f"{pid}/feed", datos)["id"]
    return post_id, f"https://www.facebook.com/{post_id}"


def ocultar_comentarios(dias: int = 30) -> int:
    """Oculta los comentarios de terceros en las publicaciones recientes de la Página. Devuelve cuántos ocultó."""
    import time as _t
    pid = config.FB_PAGE_ID
    desde = int(_t.time()) - dias * 86400
    res = requests.get(f"{config.IG_API}/{pid}/feed", params={
        "fields": "id,comments.limit(100){id,is_hidden,from}", "since": desde, "limit": 50,
        "access_token": _token()}, timeout=60).json()
    if "error" in res:
        raise RuntimeError(f"Facebook feed: {res['error'].get('message')}")
    ocultos = 0
    for post in res.get("data", []):
        for c in (post.get("comments") or {}).get("data", []):
            if c.get("is_hidden") or (c.get("from") or {}).get("id") == pid:
                continue
            _post(c["id"], {"is_hidden": "true"})
            ocultos += 1
    return ocultos


def publicar_reel(ruta_video, descripcion: str) -> tuple[str, str]:
    """Sube un Reel a la Página desde un archivo local y lo publica."""
    from pathlib import Path
    datos = Path(ruta_video).read_bytes()
    pid = config.FB_PAGE_ID
    ini = _post(f"{pid}/video_reels", {"upload_phase": "start"})
    r = requests.post(ini["upload_url"], data=datos, timeout=300, headers={
        "Authorization": f"OAuth {_token()}", "offset": "0", "file_size": str(len(datos))})
    if r.status_code >= 300:
        raise RuntimeError(f"Facebook: no se pudo subir el video ({r.status_code} {r.text[:200]})")
    _post(f"{pid}/video_reels", {"upload_phase": "finish", "video_id": ini["video_id"],
                                  "video_state": "PUBLISHED", "description": descripcion})
    return ini["video_id"], f"https://www.facebook.com/reel/{ini['video_id']}"
