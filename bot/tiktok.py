"""Publicación en TikTok con la Content Posting API oficial (Direct Post, subida de archivo).

Conexión una sola vez: en Telegram escribe «tiktok», abre el enlace, autoriza y pega el código que muestra la
página. Los tokens se guardan cifrados en el estado (el repositorio es público): la llave sale del secreto
TIKTOK_CLIENT_SECRET, que nunca se guarda en el repositorio.
"""
from __future__ import annotations

import base64
import hashlib
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode

import requests
from cryptography.fernet import Fernet, InvalidToken

from . import config, estado

API = "https://open.tiktokapis.com/v2"
AUTORIZAR = "https://www.tiktok.com/v2/auth/authorize/"
SCOPES = "user.info.basic,video.publish,video.upload"
TROZO = 10 * 1024 * 1024  # 10 MB por trozo

EXPLICACION = {
    "unaudited_client_can_only_post_to_private_accounts":
        "la app aún no está aprobada y la cuenta de TikTok no está en privado (o TikTok aún no registra el cambio).",
    "privacy_level_option_mismatch": "la privacidad elegida no está permitida para esta cuenta.",
    "spam_risk_too_many_posts": "TikTok limitó publicaciones por hoy en esta cuenta.",
    "spam_risk_user_banned_from_posting": "TikTok bloqueó temporalmente las publicaciones de esta cuenta.",
    "reached_active_user_cap": "se alcanzó el límite diario de cuentas de la app.",
    "access_token_invalid": "la conexión venció; escribe «tiktok» para reconectar.",
    "scope_not_authorized": "falta el permiso de publicar; escribe «tiktok» para reconectar.",
}


def activo() -> bool:
    return bool(config.TIKTOK_ACTIVO and config.TIKTOK_CLIENT_KEY and config.TIKTOK_CLIENT_SECRET and _tokens())


# ------------------------------------------------------------------ tokens cifrados
def _fernet() -> Fernet:
    llave = base64.urlsafe_b64encode(hashlib.sha256(("debe-saber|" + config.TIKTOK_CLIENT_SECRET).encode()).digest())
    return Fernet(llave)


def _tokens() -> dict | None:
    cifrado = estado.cargar("tiktok", {}).get("tokens")
    if not cifrado or not config.TIKTOK_CLIENT_SECRET:
        return None
    try:
        import json
        return json.loads(_fernet().decrypt(cifrado.encode()).decode())
    except (InvalidToken, ValueError):
        return None


def _guardar_tokens(t: dict) -> None:
    import json
    ahora = time.time()
    datos = {"access_token": t["access_token"], "refresh_token": t["refresh_token"], "open_id": t.get("open_id", ""),
             "expira": ahora + int(t.get("expires_in", 86400)) - 300,
             "refresh_expira": ahora + int(t.get("refresh_expires_in", 31536000)) - 86400}
    info = estado.cargar("tiktok", {})
    info["tokens"] = _fernet().encrypt(json.dumps(datos).encode()).decode()
    info["conectado"] = estado.ahora().isoformat(timespec="minutes")
    info.pop("state", None)
    estado.guardar("tiktok", info)


def _pedir_token(datos: dict) -> dict:
    r = requests.post(f"{API}/oauth/token/", data={"client_key": config.TIKTOK_CLIENT_KEY,
                                                   "client_secret": config.TIKTOK_CLIENT_SECRET, **datos},
                      headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30)
    j = r.json()
    if "access_token" not in j:
        raise RuntimeError(f"TikTok no entregó el token: {j.get('error_description') or j.get('error') or j}")
    return j


def enlace_autorizacion() -> str:
    state = secrets.token_urlsafe(12)
    info = estado.cargar("tiktok", {})
    info["state"] = state
    estado.guardar("tiktok", info)
    return AUTORIZAR + "?" + urlencode({"client_key": config.TIKTOK_CLIENT_KEY, "scope": SCOPES,
                                        "response_type": "code", "redirect_uri": config.TIKTOK_REDIRECT,
                                        "state": state})


def conectar(codigo: str) -> str:
    """Cambia el código de autorización por tokens. Devuelve el nombre de la cuenta conectada."""
    from urllib.parse import unquote
    t = _pedir_token({"code": unquote(codigo.strip()), "grant_type": "authorization_code",
                      "redirect_uri": config.TIKTOK_REDIRECT})
    _guardar_tokens(t)
    try:
        return cuenta().get("display_name", "cuenta")
    except Exception:
        return "cuenta"


def _access_token() -> str:
    t = _tokens()
    if not t:
        raise RuntimeError("TikTok no está conectado. Escribe «tiktok» en Telegram para conectarlo.")
    if time.time() < t["expira"]:
        return t["access_token"]
    if time.time() > t["refresh_expira"]:
        raise RuntimeError("La conexión con TikTok venció. Escribe «tiktok» en Telegram para reconectar.")
    nuevo = _pedir_token({"grant_type": "refresh_token", "refresh_token": t["refresh_token"]})
    _guardar_tokens(nuevo)
    return nuevo["access_token"]


def _post(ruta: str, cuerpo: dict | None = None, params: dict | None = None) -> dict:
    r = requests.post(f"{API}{ruta}", json=cuerpo or {}, params=params, timeout=60,
                      headers={"Authorization": f"Bearer {_access_token()}",
                               "Content-Type": "application/json; charset=UTF-8"})
    j = r.json() if r.content else {}
    err = j.get("error", {})
    if r.status_code >= 400 or (err.get("code") not in (None, "ok")):
        codigo = err.get("code") or r.status_code
        raise RuntimeError(f"TikTok [{codigo}]: {EXPLICACION.get(codigo, err.get('message') or '')}".strip())
    return j.get("data", {})


def cuenta() -> dict:
    r = requests.get(f"{API}/user/info/", params={"fields": "open_id,display_name"}, timeout=30,
                     headers={"Authorization": f"Bearer {_access_token()}"})
    return r.json().get("data", {}).get("user", {})


# ------------------------------------------------------------------ publicar
def publicar_video(ruta: Path, texto: str, ajustes: dict) -> str:
    """Publica el video con los ajustes que el usuario eligió en la ficha. Devuelve el estado final de TikTok."""
    info = _post("/post/publish/creator_info/query/")
    print(f"[TikTok] cuenta {info.get('creator_username')} · privacidad permitida {info.get('privacy_level_options')}")
    if ajustes["privacidad"] not in (info.get("privacy_level_options") or []):
        raise RuntimeError("esa privacidad ya no está disponible para la cuenta; vuelve a elegirla.")
    tam = ruta.stat().st_size
    trozo = tam if tam <= TROZO else TROZO
    n = max(1, tam // trozo)
    post_info = {"title": texto[:2200], "privacy_level": ajustes["privacidad"],
                 "disable_comment": not ajustes.get("comentar"), "disable_duet": not ajustes.get("duo"),
                 "disable_stitch": not ajustes.get("stitch"),
                 "brand_organic_toggle": bool(ajustes.get("comercial") and ajustes.get("tu_marca")),
                 "brand_content_toggle": bool(ajustes.get("comercial") and ajustes.get("de_marca"))}
    datos = _post("/post/publish/video/init/", {
        "post_info": post_info,
        "source_info": {"source": "FILE_UPLOAD", "video_size": tam, "chunk_size": trozo, "total_chunk_count": n}})
    url, pid = datos["upload_url"], datos["publish_id"]
    with open(ruta, "rb") as f:
        for i in range(n):
            ini = i * trozo
            fin = tam - 1 if i == n - 1 else ini + trozo - 1
            f.seek(ini)
            parte = f.read(fin - ini + 1)
            r = requests.put(url, data=parte, timeout=300, headers={
                "Content-Type": "video/mp4", "Content-Length": str(len(parte)),
                "Content-Range": f"bytes {ini}-{fin}/{tam}"})
            if r.status_code not in (200, 201, 206):
                raise RuntimeError(f"TikTok rechazó la subida del video ({r.status_code})")
    s = ""
    for _ in range(30):
        time.sleep(6)
        st = _post("/post/publish/status/fetch/", {"publish_id": pid})
        s = st.get("status", "")
        if s == "PUBLISH_COMPLETE":
            return s
        if s == "FAILED":
            raise RuntimeError(f"TikTok no publicó el video: {st.get('fail_reason', 'sin motivo')}")
    return s or "PROCESSING"


def texto_para_tiktok(caption: str) -> str:
    """El caption de Instagram sirve; se quita la mención a la biografía de Instagram."""
    lineas = [l for l in caption.splitlines() if "link en bio" not in l.lower() and "enlace en la bio" not in l.lower()]
    return "\n".join(lineas).strip()
