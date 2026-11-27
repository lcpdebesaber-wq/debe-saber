"""Publicación en la Página de Facebook con la API oficial de Meta (mismo token de usuario del sistema)."""
from __future__ import annotations

import requests

from . import config

_token_pagina: str | None = None


def activo() -> bool:
    return bool(config.FB_PAGE_ID and (config.FB_PAGE_TOKEN or config.IG_ACCESS_TOKEN))


def _token() -> str:
    """Token de la Página: el secreto FB_PAGE_TOKEN o el que entrega Meta a partir del token del sistema."""
    global _token_pagina
    if config.FB_PAGE_TOKEN:
        return config.FB_PAGE_TOKEN
    if not _token_pagina:
        res = requests.get(f"{config.IG_API}/{config.FB_PAGE_ID}",
                           params={"fields": "access_token", "access_token": config.IG_ACCESS_TOKEN}, timeout=60).json()
        if "access_token" not in res:
            raise RuntimeError(f"Facebook: no obtuve el token de la Página ({res.get('error', {}).get('message', res)})")
        _token_pagina = res["access_token"]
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
