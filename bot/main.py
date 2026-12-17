"""Punto de entrada.

  python -m bot.main generar          → busca novedades, redacta y te manda los borradores a Telegram
  python -m bot.main revisar          → procesa tus clics (publicar / rehacer / descartar)
  python -m bot.main refrescar_token  → renueva el token de Instagram (lo imprime para guardarlo)
  python -m bot.main chat_id          → muestra tu chat_id de Telegram (configuración inicial)
  python -m bot.main demo             → genera imágenes de muestra sin usar ninguna API
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import requests

from . import config, estado


# ------------------------------------------------------------------ ayudas
def _texto_alt(slide: dict) -> str:
    partes = [str(v) for k, v in slide.items() if k != "layout" and isinstance(v, str)]
    for k in ("items",):
        partes += slide.get(k, [])
    for f in slide.get("filas", []):
        partes.append(f"{f.get('dia')} {f.get('mes')}: {f.get('que')}")
    return re.sub(r"\*\*", "", " · ".join(partes))[:1000]


def _nuevo_id(sufijo: str = "") -> str:
    # Hora incluida: un ID nunca se repite aunque un turno anterior haya perdido su estado.
    base = estado.ahora().strftime("%Y%m%d-%H%M%S")
    while base + sufijo in estado.pendientes():
        base += "b"
    return f"{base}{sufijo}"


MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
SECCIONES = {  # tipo → (clase de color, etiqueta, hashtag)
    "cambio": ("novedad", None, None),
    "en_corto": ("encorto", "En corto", "#DebeSaberEnCorto"),
    "mito": ("mito", "Mito", "#DebeSaberMito"),
    "caso": ("caso", "Caso", "#DebeSaberCaso"),
    "paso": ("paso", "Cómo funciona", "#DebeSaberCómoFunciona"),
    "error": ("error", "Error común", "#DebeSaberErrorComun"),
    "checklist": ("checklist", "Checklist", "#DebeSaberChecklist"),
    "calendario": ("calendario", "Calendario", "#DebeSaberCalendario"),
    "semana": ("semana", "Semana", "#DebeSaberSemana"),
}


def _portada(pub: dict) -> dict:
    """Color, etiqueta y número de serie de la portada según la sección."""
    tipo = pub.get("tipo") or "cambio"
    clase, tag, hashtag = SECCIONES.get(tipo, SECCIONES["cambio"])
    hoy = estado.ahora()
    if tipo == "cambio":
        conocidos = {"DOF": "DOF", "SAT": "SAT", "IMSS": "IMSS", "INFONAVIT": "Infonavit", "SCJN": "SCJN",
                     "PRODECON": "Prodecon", "INEGI": "INEGI", "SHCP": "SHCP", "CINIF": "CINIF", "STPS": "STPS"}
        clave = re.sub(r"[^A-Za-z]", "", pub.get("origen") or "DOF").upper()
        tag = conocidos.get(clave, "Oficial")
        hashtag = f"#DebeSaber{tag}"
        try:
            d, m, _ = (pub.get("fecha_fuente") or "").split("/")
            num = f"{int(d)} {MESES[int(m) - 1]}"
        except Exception:
            num = f"{hoy.day} {MESES[hoy.month - 1]}"
    elif tipo == "semana":
        num = str(hoy.isocalendar()[1])
    elif tipo == "calendario":
        num = MESES[hoy.month % 12] if hoy.day > 20 else MESES[hoy.month - 1]
    else:
        hechos = sum(1 for p in estado.historial()["publicados"] if p.get("tipo") == tipo)
        en_espera = sum(1 for d in estado.pendientes().values()
                        if d["estado"] in ("esperando", "caducado") and (d.get("publicacion") or {}).get("tipo") == tipo)
        num = f"#{hechos + en_espera + 1:02d}"
    return {"clase": clase, "tag": tag, "num": num, "hashtag": hashtag}


def preparar(pub: dict, candidato: dict | None, pid: str | None = None) -> None:
    from . import render, telegram
    pub["id"] = pid or _nuevo_id()
    pub["portada"] = _portada(pub)
    tags = [t for t in pub.get("hashtags", []) if t.lower() != pub["portada"]["hashtag"].lower()]
    pub["hashtags"] = [pub["portada"]["hashtag"]] + tags[:8]
    pub["caption_final"] = f"{pub.get('caption', '').strip()}\n\n{' '.join(pub['hashtags'])}"[:2200]
    carpeta = config.DIR_MEDIA / pub["id"]
    imagenes = render.renderizar(pub, carpeta)
    pub["imagenes"] = [p.name for p in imagenes]
    if config.REELS:
        try:  # formato llamativo (gancho + pantallas de 4 s); si falla, el reel clásico
            from . import diseno_video, editor, reel_llamativo
            from .render import _variante, sello_de
            pub["diseno_video"] = diseno_video.elegir(pub["id"])  # control para no repetir siempre el mismo diseño
            # T-2026-054: al rehacer, el guion se vuelve a escribir con las indicaciones de Beto (antes se heredaba)
            if pub.pop("rehacer_guion", None) is not None or not pub.get("guion_video"):
                pub["guion_video"] = editor.guion_video(pub, pub.pop("indicaciones_video", ""))
            reel_llamativo.renderizar(pub["guion_video"], pub["portada"].get("clase", "novedad"),
                                      carpeta / "reel.mp4", _variante(pub), pub["diseno_video"], sello_de(pub),
                                      con_voz=bool(pub.get("con_voz")))
            pub["reel"] = "reel.mp4"
        except Exception as e:
            print(f"[Reel llamativo] {e}; uso el formato clásico")
            pub.pop("guion_video", None)
            pub.setdefault("alertas", []).append("El guion del video falló; el reel salió en formato clásico (láminas).")
            try:
                from . import reel
                reel.renderizar(pub, imagenes, carpeta / "reel.mp4")
                pub["reel"] = "reel.mp4"
            except Exception as e2:
                print(f"[Reel] no se pudo generar: {e2}")
    pub["textos_alt"] = [_texto_alt(s) for s in pub["slides"]]
    (carpeta / "publicacion.json").write_text(json.dumps(pub, ensure_ascii=False, indent=2), encoding="utf-8")
    mensaje_id = telegram.enviar_borrador(pub, imagenes, candidato)
    estado.guardar_pendiente(pub, mensaje_id, candidato)
    print(f"Borrador {pub['id']} enviado a Telegram")


# ------------------------------------------------------------------ piezas hechas fuera del bot
def importar_externas() -> int:
    """Piezas terminadas fuera del bot (carrusel y/o Reel hechos a mano o con Claude) que se dejan en
    externas/<carpeta>/ con un pieza.json. Se mandan a Telegram como borrador normal, con sus botones;
    nada se publica sin que Beto toque «Publicar». Cada carpeta se importa una sola vez."""
    import shutil
    from . import telegram
    raiz = config.RAIZ / "externas"
    if not raiz.exists():
        return 0
    control = estado.cargar("control", {})
    hechas = set(control.get("externas", []))
    n = 0
    for carpeta in sorted(c for c in raiz.iterdir() if c.is_dir() and (c / "pieza.json").exists()):
        if carpeta.name in hechas:
            continue
        datos = json.loads((carpeta / "pieza.json").read_text(encoding="utf-8"))
        if datos.get("slides") and not any(carpeta.glob("[0-9][0-9].jpg")):
            # Pieza con contenido (slides y, opcional, guion_video): el bot la dibuja con su propio diseño,
            # arma el Reel (sin voz, salvo "con_voz": true) y lo manda a Telegram como cualquier borrador.
            pub = {k: datos[k] for k in ("tipo", "titulo_interno", "tema", "caption", "hashtags", "fuentes",
                                         "slides", "guion_video", "sello_fuente", "notas_para_revisor",
                                         "programar_para", "con_voz") if datos.get(k)}
            pub.setdefault("tipo", "paso")
            pub["externa"] = carpeta.name
            pub["confianza"] = "pieza revisada fuera del bot"
            try:
                preparar(pub, None, _nuevo_id("x"))
                n += 1
                print(f"Pieza externa {carpeta.name} → borrador {pub['id']} (dibujada por el bot)")
            except Exception as e:
                telegram.aviso(f"⚠️ No pude dibujar la pieza externa «{carpeta.name}»: {str(e)[:200]}")
            hechas.add(carpeta.name)
            continue
        pid = _nuevo_id("x")
        destino = config.DIR_MEDIA / pid
        destino.mkdir(parents=True, exist_ok=True)
        imagenes = []
        for i, origen in enumerate(sorted(carpeta.glob("[0-9][0-9].jpg")), 1):
            ruta = destino / f"{i:02d}.jpg"
            shutil.copyfile(origen, ruta)
            imagenes.append(ruta)
        if not imagenes:
            telegram.aviso(f"⚠️ La pieza externa «{carpeta.name}» no trae imágenes 01.jpg, 02.jpg…; no la importé.")
            hechas.add(carpeta.name)
            continue
        pub = {
            "id": pid,
            "externa": carpeta.name,
            "tipo": datos.get("tipo", "error"),
            "titulo_interno": datos.get("titulo_interno", carpeta.name),
            "tema": datos.get("tema"),
            "caption": datos.get("caption", ""),
            "hashtags": datos.get("hashtags", []),
            "fuentes": datos.get("fuentes", []),
            "slides": [],
            "imagenes": [r.name for r in imagenes],
            "textos_alt": (datos.get("textos_alt") or [])[:len(imagenes)],
            "confianza": "pieza revisada fuera del bot",
            "notas_para_revisor": datos.get("notas_para_revisor", ""),
            "programar_para": datos.get("programar_para"),
        }
        pub["caption_final"] = f"{pub['caption'].strip()}\n\n{' '.join(pub['hashtags'])}".strip()[:2200]
        if (carpeta / "reel.mp4").exists():
            shutil.copyfile(carpeta / "reel.mp4", destino / "reel.mp4")
            pub["reel"] = "reel.mp4"
        (destino / "publicacion.json").write_text(json.dumps(pub, ensure_ascii=False, indent=2), encoding="utf-8")
        mensaje_id = telegram.enviar_borrador(pub, imagenes, None)
        estado.guardar_pendiente(pub, mensaje_id, None)
        hechas.add(carpeta.name)
        n += 1
        print(f"Pieza externa {carpeta.name} → borrador {pid}")
    control = estado.cargar("control", {})
    control["externas"] = sorted(hechas)
    estado.guardar("control", control)
    if n:
        _guardar_en_repo()
    return n


def _publicar_facebook(urls: list[str], pub: dict) -> str:
    """Copia la publicación a la Página de Facebook. Un fallo aquí nunca frena Instagram."""
    from . import facebook
    if not facebook.activo():
        return ""
    try:
        fid, enlace = facebook.publicar(urls, pub["caption_final"])
        hechos = estado.cargar("facebook", {})
        hechos[pub["id"]] = {"id": fid, "enlace": enlace}
        estado.guardar("facebook", hechos)
        return f"\nFacebook: {enlace}"
    except Exception as e:
        return f"\n⚠️ Facebook no se publicó: {e}"


BLOQUEOS_META = ("api access blocked", "unusual activity", "actividad inusual", "checkpoint",
                  "temporarily blocked", "account has been restricted", "(#368)", "code\": 368")


def _corto(e: Exception, n: int = 220) -> str:
    """Resumen legible de un error (sin volcar comandos enteros en Telegram)."""
    t = str(e)
    if "Command" in t and "died with" in t:
        t = "el programa de video se cerró inesperadamente"
    elif "returned non-zero exit status" in t:
        t = "el programa de video falló"
    return t if len(t) <= n else t[:n] + "…"


def _explicar_error_meta(pid: str, e: Exception) -> str:
    """Traduce los rechazos de Meta a instrucciones claras. El borrador siempre se conserva."""
    txt = str(e)
    bajo = txt.lower()
    if any(b in bajo for b in BLOQUEOS_META):
        return (f"🔒 Meta bloqueó temporalmente la cuenta de desarrollador (actividad inusual), así que no pudo "
                f"publicarse {pid}. No es una falla del bot.\n\n"
                "Qué hacer:\n1. Entra a https://developers.facebook.com/apps/ con la cuenta Debe Saber.\n"
                "2. Toca «Confirmar cuenta» y sigue los pasos (código por correo y «No soy un robot»).\n"
                "3. Vuelve a tocar «Publicar» en la ficha: el borrador sigue disponible 7 días.")
    if "error validating access token" in bajo or "session has expired" in bajo or "(#190)" in bajo or "code\": 190" in bajo:
        return (f"🔑 El permiso (token) de Instagram dejó de ser válido, así que no pudo publicarse {pid}. "
                "Suele pasar si cambiaste la contraseña de Facebook o Meta pidió confirmar la cuenta. "
                "Avísame y lo renovamos; el borrador sigue disponible 7 días.")
    if "rate limit" in bajo or "(#4)" in bajo or "(#32)" in bajo or "too many" in bajo:
        return (f"⏳ Meta pidió esperar (límite de solicitudes) al publicar {pid}. "
                "Vuelve a tocar «Publicar» en una hora; el borrador sigue disponible.")
    return f"❌ Instagram rechazó la publicación {pid}: {txt}\nEl borrador sigue disponible: puedes volver a tocar «Publicar»."


def _publicar_pendiente(pid: str) -> None:
    """Publica en Instagram un borrador aprobado (a su hora programada o al pedir «Publicar ahora»)."""
    import requests
    from . import instagram, telegram
    pend = estado.pendientes().get(pid)
    if not pend or pend["estado"] not in ("programado", "esperando", "caducado"):
        return
    pub, mid = pend["publicacion"], pend["mensaje_id"]
    urls = [f"{config.URL_MEDIA}/{pub['id']}/{n}" for n in pub["imagenes"]]
    try:
        if requests.head(urls[0], timeout=30).status_code != 200:
            print(f"[Publicar] imágenes de {pid} aún no en línea; reintento en el siguiente ciclo")
            return
        estado.actualizar_pendiente(pid, estado="publicando")
        media_id, enlace = instagram.publicar(urls, pub["caption_final"], pub.get("textos_alt"))
        estado.registrar_publicado(pub, media_id, enlace)
        url_fuente = _url_fuente(pub)
        if url_fuente:
            # Noticias: el enlace a la fuente oficial va en un comentario (los comentarios quedan abiertos y moderados)
            try:
                instagram.comentar(media_id, _texto_fuente(pub, url_fuente))
                h = estado.historial()
                for p in reversed(h["publicados"]):
                    if p["id"] == pub["id"]:
                        p["fuente_comentada"] = True
                        break
                estado.guardar("historial", h)
            except Exception as e:
                telegram.aviso(f"⚠️ Publicado, pero no pude dejar el comentario con la fuente: {_corto(e)}")
        elif "💬" not in pub.get("caption_final", ""):
            # Desde el 4 dic los posts llevan pregunta de cierre y dejan los comentarios abiertos (moderados).
            # Solo se cierran los que no traen pregunta (borradores anteriores a ese cambio).
            try:
                instagram.desactivar_comentarios(media_id)  # carruseles educativos: comentarios cerrados
            except Exception as e:
                telegram.aviso(f"⚠️ Publicado, pero no pude apagar los comentarios del carrusel: {e}")
        estado.actualizar_pendiente(pid, estado="publicado", publicado_en=estado.ahora().isoformat(timespec="minutes"))
        linea_fb = _publicar_facebook(urls, pub)
        linea_reel = _publicar_reels(pub)
        telegram.aviso(f"🚀 ¡Publicado! «{pub.get('titulo_interno', pid)}»\nInstagram: {enlace or ''}{linea_fb}{linea_reel}")
    except Exception as e:
        estado.actualizar_pendiente(pid, estado="programado")
        telegram.aviso(_explicar_error_meta(pid, e))
    _guardar_en_repo()


def repartir_programados() -> None:
    """Separa lo programado que quedó a la misma hora (17 dic: Beto no quiere que se encimen) y avisa qué movió."""
    from . import horarios, telegram
    cambios = horarios.redistribuir()
    if cambios:
        lineas = "\n".join(f"• «{t[:80]}» → {horarios.texto(c)}" for _, t, c in cambios)
        telegram.aviso(f"🗓 Repartí en el día lo que estaba encimado:\n{lineas}\nSi quieres otra hora, dímela "
                       "(«El de las 15:00 que sea a las 17») o toca «⚡ Publicar ahora».")
        _guardar_en_repo()


def publicar_programados() -> None:
    ahora = estado.ahora().isoformat(timespec="minutes")
    for pid, d in sorted(estado.pendientes().items(), key=lambda kv: kv[1].get("programado_para") or ""):
        if d.get("estado") == "programado" and (d.get("programado_para") or "") <= ahora:
            _publicar_pendiente(pid)
            break  # uno por vuelta; el siguiente sale en la próxima revisión (2 min)


def _url_fuente(pub: dict) -> str:
    """Solo las noticias llevan el enlace a la fuente en comentarios (casos, mitos, historias, etc. no)."""
    if pub.get("tipo") != "cambio":
        return ""
    return next((f.get("url") for f in pub.get("fuentes") or [] if (f.get("url") or "").startswith("http")), "")


def _texto_fuente(pub: dict, url: str) -> str:
    nombre = next((f.get("nombre") for f in pub.get("fuentes") or [] if f.get("url") == url), "") or "documento oficial"
    return f"📄 Fuente oficial ({nombre[:120]}): {url}"


def _publicar_reels(pub: dict) -> str:
    """Publica el Reel del borrador en Instagram y Facebook. Un fallo aquí no afecta al carrusel."""
    from . import facebook, instagram
    ruta = config.DIR_MEDIA / pub["id"] / (pub.get("reel") or "reel.mp4")
    if not config.REELS or not ruta.exists():
        return ""
    lineas = []
    try:
        rid, enlace = instagram.publicar_reel(ruta, pub["caption_final"], config.REEL_EN_FEED)
        estado.registrar_reel(pub["id"], rid)  # comentarios abiertos en videos; se moderan cada 30 min
        url_fuente = _url_fuente(pub)
        if url_fuente:
            try:
                instagram.comentar(rid, _texto_fuente(pub, url_fuente))
            except Exception as e:
                lineas.append(f"\n⚠️ Reel: no pude dejar el comentario con la fuente: {_corto(e)}")
        lineas.append(f"\n🎬 Reel Instagram: {enlace or 'publicado'}")
    except Exception as e:
        lineas.append(f"\n⚠️ Reel Instagram no se publicó: {e}")
    from . import tiktok
    if config.TIKTOK_ACTIVO and config.TIKTOK_MODO == "manual":
        try:
            from . import tiktok_ficha
            tiktok_ficha.manual(pub["id"], ruta, pub["caption_final"])
            lineas.append("\n🎵 TikTok: te mandé el video y el texto para que lo subas.")
        except Exception as e:
            lineas.append(f"\n⚠️ TikTok: no pude mandarte el video: {_corto(e)}")
    elif tiktok.activo():
        try:
            from . import tiktok_ficha
            tiktok_ficha.crear(pub["id"], ruta, tiktok.texto_para_tiktok(pub["caption_final"]))
            lineas.append("\n🎵 TikTok: te mandé la ficha para elegir privacidad y publicar.")
        except Exception as e:
            lineas.append(f"\n⚠️ TikTok: no pude preparar la ficha: {_corto(e)}")
    if facebook.activo():
        try:
            _, enlace = facebook.publicar_reel(ruta, pub["caption_final"])
            lineas.append(f"\n🎬 Reel Facebook: {enlace}")
        except Exception as e:
            lineas.append(f"\n⚠️ Reel Facebook no se publicó: {e}")
    return "".join(lineas)


_aviso_moderacion = False


def _moderar_facebook() -> None:
    """Oculta comentarios nuevos en la Página. Si falta el permiso, avisa una sola vez por turno."""
    global _aviso_moderacion
    from . import facebook, telegram
    if not facebook.activo():
        return
    try:
        n = facebook.ocultar_comentarios()
        if n:
            print(f"[Facebook] {n} comentario(s) ocultado(s)")
    except Exception as e:
        if not _aviso_moderacion:
            _aviso_moderacion = True
            print(f"[Facebook] no pude moderar comentarios: {e}")


def _esperando_hoy() -> int:
    hoy = estado.ahora().date().isoformat()
    return sum(1 for d in estado.pendientes().values() if d["estado"] in ("esperando", "programado") and d["creado"].startswith(hoy))


# ------------------------------------------------------------------ comandos
def generar(incluir_web: bool = True) -> int:
    """Busca novedades oficiales nuevas y prepara sus borradores. Devuelve cuántos preparó.

    El DOF se consulta en el servicio oficial de datos abiertos (sin costo de IA); solo las notas nuevas
    se mandan a evaluar. La búsqueda en otros sitios oficiales (SAT, IMSS…) sí usa IA y va aparte."""
    from . import editor, fuentes, telegram

    estado.sembrar_vistos()
    dof = fuentes.notas_dof_recientes()
    try:
        fuentes.archivar_dof(dof)  # lista para el vigía de vigencia de los manuales (eficiencia E5)
    except Exception as e:
        print(f"[DOF] no se pudo archivar: {e}")
    rutinarias = [c for c in dof if c.get("rutinaria")]
    estado.guardar_rutinarias(rutinarias)  # van al resumen del sábado
    web = editor.buscar_novedades_oficiales() if incluir_web else []
    # Solo lo realmente nuevo: nada que ya se haya evaluado, propuesto, publicado o descartado antes
    # (se compara por id, por URL normalizada y por título casi igual, porque la búsqueda web inventa ids distintos)
    candidatos, vistos_ahora = [], []
    for c in [c for c in dof if not c.get("rutinaria")] + web:
        if not (c.get("id") and c.get("url")) or estado.ya_visto(c):
            continue
        if any(estado._url_clave(c["url"]) == estado._url_clave(x["url"]) for x in candidatos):
            continue  # misma noticia en DOF y en la búsqueda web
        candidatos.append(c)
    print(f"{len(candidatos)} candidatos nuevos (web: {'sí' if incluir_web else 'no'})")
    if not candidatos:
        return 0
    try:
        relevantes = editor.evaluar_relevancia(candidatos)
    except Exception as e:
        control = estado.cargar("control", {})
        hoy = estado.ahora().date().isoformat()
        if control.get("aviso_evaluar") != hoy:  # un solo aviso al día, no uno por revisión
            control["aviso_evaluar"] = hoy
            estado.guardar("control", control)
            telegram.aviso(f"⚠️ No pude evaluar novedades nuevas: {_corto(e)}. "
                           "Las reviso en la siguiente revisión.")
        return 0  # no se marcan como vistos: se reintentan en la siguiente revisión
    estado.marcar_candidatos_vistos(candidatos)

    cupo = config.MAX_PUBLICACIONES_DIA - estado.publicados_hoy() - _esperando_hoy()
    hechos = 0
    for c in relevantes[:max(cupo, 0)]:
        try:
            texto = fuentes.texto_nota_dof(c["codigo"]) if c.get("origen") == "DOF" else ""
            preparar(editor.redactar_cambio(c, texto), c)
            hechos += 1
        except Exception as e:
            telegram.aviso(f"⚠️ Novedad sin carrusel: «{c['titulo'][:150]}» — {e}.\nConsúltala aquí: {c['url']}")
    if len(relevantes) > max(cupo, 0):
        extra = relevantes[max(cupo, 0):]
        telegram.aviso("📌 Hay más novedades relevantes hoy, pero ya se llegó al límite diario:\n"
                       + "\n".join(f"• {c['titulo'][:120]}\n  {c['url']}" for c in extra[:5]))
    if hechos:
        control = estado.cargar("control", {})
        hoy = estado.ahora().date().isoformat()
        control["novedades"] = {"fecha": hoy, "n": (control.get("novedades", {}).get("n", 0)
                                                    if control.get("novedades", {}).get("fecha") == hoy else 0) + hechos}
        estado.guardar("control", control)
    return hechos


def _novedades_hoy(control: dict) -> int:
    n = control.get("novedades", {})
    return n.get("n", 0) if n.get("fecha") == estado.ahora().date().isoformat() else 0


def _hora_noticia() -> "datetime":
    """Ahora, o 30 min después de la última noticia de la carpeta programada hoy (para no salir juntas)."""
    from datetime import datetime, timedelta
    ahora = estado.ahora()
    d = estado.cargar("drive", {})
    try:
        ultima = datetime.fromisoformat(d.get("ultima_hora", ""))
    except ValueError:
        ultima = None
    cuando = ahora if not ultima or ultima.date() != ahora.date() else \
        max(ahora, ultima + timedelta(minutes=config.MINUTOS_ENTRE_NOTICIAS))
    d["ultima_hora"] = cuando.isoformat(timespec="minutes")
    estado.guardar("drive", d)
    return cuando


def noticias_drive() -> int:
    """Revisa la carpeta de Drive (sin IA) y PREGUNTA en Telegram cuáles publicar. Devuelve cuántas preguntó."""
    from . import drive, telegram
    try:
        lista = drive.nuevas()
    except Exception as e:
        control = estado.cargar("control", {})
        hoy = estado.ahora().date().isoformat()
        if control.get("aviso_drive") != hoy:
            control["aviso_drive"] = hoy
            estado.guardar("control", control)
            telegram.aviso(f"⚠️ No pude leer la carpeta de noticias en Drive: {_corto(e)}. Reintento en la siguiente vuelta.")
        return 0
    opciones = estado.cargar("drive_opciones", {})
    preguntadas = 0
    for archivo, n in lista:
        drive.marcar_hecha(n)  # ya no se vuelve a preguntar por esta noticia
        repetida = drive.ya_publicada(n)
        opciones[n["clave"]] = {"archivo": archivo["nombre"], "noticia": n,
                                "creado": estado.ahora().isoformat(timespec="minutes")}
        telegram.preguntar(
            f"📂 Nueva noticia en tu carpeta ({archivo['nombre']}):\n«{n['titulo']}»\n"
            + ("🔁 Parece que ya se publicó algo igual.\n" if repetida else "")
            + "¿La desarrollo? Si dices que sí, preparo el borrador y te lo mando para que lo apruebes (no se publica solo).",
            [("📝 Desarrollar", f"drvsi|{n['clave']}"), ("✋ No", f"drvno|{n['clave']}")])
        preguntadas += 1
    if lista:
        estado.guardar("drive_opciones", dict(list(opciones.items())[-200:]))
        _guardar_en_repo()
    return preguntadas


def _drive_decision(a: dict) -> None:
    """Respuesta a «¿La desarrollo?»: con «Desarrollar» se redacta (aquí sí se usa IA) y llega como borrador para aprobar."""
    from . import editor, horarios, telegram
    opciones = estado.cargar("drive_opciones", {})
    op = opciones.pop(a["id"], None)
    estado.guardar("drive_opciones", opciones)
    if not op:
        telegram.aviso("Esa noticia ya no está en espera (quizá ya la respondiste).")
        return
    if a["accion"] == "drvno":
        return
    n = op["noticia"]
    clave = "drv" + n["clave"]
    carpeta = config.DIR_ESTADO / "pdfs"
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / f"{clave}.txt").write_text(n["texto"], encoding="utf-8")
    cand = {"id": clave, "origen": n["origen"] or "Oficial", "organismo": "", "titulo": n["titulo"],
            "fecha": estado.ahora().strftime("%d/%m/%Y"), "url": n["url"], "texto_archivo": f"estado/pdfs/{clave}.txt",
            "relevancia": "—", "razon": f"noticia de tu carpeta ({op['archivo']})"}
    try:
        pub = editor.redactar_cambio(cand, n["texto"])
    except Exception as e:
        opciones[a["id"]] = op  # se puede volver a intentar con el mismo botón
        estado.guardar("drive_opciones", opciones)
        telegram.aviso(f"❌ No pude redactar «{n['titulo']}» ({_corto(e)}). Vuelve a tocar «📝 Desarrollar» para reintentar.")
        return
    preparar(pub, cand)  # llega como borrador normal: se publica solo cuando tú lo apruebas
    estado.marcar_candidatos_vistos([cand])
    _guardar_en_repo()


def cambiar_horario(a: dict) -> str:
    """«Publícalo a las 9 am hoy» / «El de las 13:00 que sea a las 9» (17 dic 2026). Mueve una publicación programada
    a la hora pedida. A un borrador que aún no apruebas NO lo aprueba: pregunta con un botón (AG02).
    A cuál se aplica: la ficha a la que respondiste; si no, la programada que coincide con «el de las…»; si no, el
    borrador en espera si llegó después de la última programada; si no, la programada más reciente."""
    from datetime import datetime, timedelta
    from . import horarios, telegram
    pend = estado.pendientes()
    ahora = estado.ahora()
    ahora_txt = ahora.isoformat(timespec="minutes")
    pid = a.get("id") or ""
    destino_fecha = None
    if not pid:
        programados = sorted((d.get("programado_para") or "", d.get("creado", ""), k) for k, d in pend.items()
                             if d.get("estado") == "programado" and (d.get("programado_para") or "") > ahora_txt)
        if a.get("de_las"):
            coinciden = [x for x in programados if x[0][11:16] in a["de_las"]]
            if not coinciden:
                return (f"⚠️ No encontré ninguna publicación programada a las {' o '.join(a['de_las'])}. "
                        "Responde a su ficha con la hora nueva.")
            pid = coinciden[0][2]  # la más próxima con esa hora
            destino_fecha = datetime.fromisoformat(coinciden[0][0]).date()
        else:
            espera = telegram._borrador_reciente(pend)
            ult_prog = max(programados, key=lambda x: x[1]) if programados else None
            if espera and (not ult_prog or pend[espera].get("creado", "") > ult_prog[1]):
                pid = espera
            elif ult_prog:
                pid = ult_prog[2]
    d = pend.get(pid)
    if not d or d.get("estado") not in ("programado", "esperando", "caducado"):
        return "⚠️ No encontré una publicación programada ni un borrador en espera para cambiarle la hora."
    base = ahora.replace(hour=a["hora"], minute=a["minuto"], second=0, microsecond=0)
    if a.get("dia") == "mañana":
        base += timedelta(days=1)
    elif a.get("dia") is None and destino_fecha:
        base = base.replace(year=destino_fecha.year, month=destino_fecha.month, day=destino_fecha.day)
    elif a.get("dia") is None and base < ahora + timedelta(minutes=5):
        base += timedelta(days=1)
    if base < ahora + timedelta(minutes=5):
        return (f"⚠️ Las {base.strftime('%H:%M')} de hoy ya pasaron (o faltan menos de 5 minutos). "
                "Dime otra hora o toca «⚡ Publicar ahora».")
    nuevo = base.isoformat(timespec="minutes")
    ocupado = [k for k, x in pend.items() if k != pid and x.get("estado") == "programado" and x.get("programado_para") == nuevo]
    if ocupado:
        return f"⚠️ A esa hora ya sale otra publicación. Elige otra hora (por ejemplo, {horarios.texto(base + timedelta(minutes=30))})."
    titulo = ((d.get("publicacion") or {}).get("titulo_interno") or pid)[:90]
    if d.get("estado") != "programado":
        # Borrador sin aprobar: se guarda la hora pedida y se pide el sí con un botón
        estado.actualizar_pendiente(pid, hora_pedida=nuevo)
        telegram.preguntar(f"¿Apruebo «{titulo}» para que salga {horarios.texto(base)}?",
                           [(f"✅ Sí, {horarios.texto(base)}", f"hsi|{pid}")])
        return "👆 Confirma con el botón; todavía no lo apruebo."
    estado.actualizar_pendiente(pid, programado_para=nuevo, hora_fija=True)
    return f"🕘 Listo, cambié la hora: «{titulo}» sale {horarios.texto(base)}."


def confirmar_horario(pid: str) -> str:
    """Botón «✅ Sí» de cambiar_horario: aprueba el borrador a la hora que Beto pidió por mensaje."""
    from datetime import datetime, timedelta
    from . import horarios, telegram
    d = estado.pendientes().get(pid)
    if not d or not d.get("hora_pedida") or d.get("estado") not in ("esperando", "caducado", "programado"):
        return "⚠️ Ese borrador ya no está en espera."
    cuando = datetime.fromisoformat(d["hora_pedida"])
    if cuando < estado.ahora() + timedelta(minutes=5):
        return "⚠️ Esa hora ya pasó. Pídeme otra o toca «Publicar» en su ficha."
    ocupado = any(k != pid and x.get("estado") == "programado" and x.get("programado_para") == d["hora_pedida"]
                  for k, x in estado.pendientes().items())
    if ocupado:
        return "⚠️ A esa hora ya sale otra publicación. Pídeme otra hora."
    estado.actualizar_pendiente(pid, estado="programado", programado_para=d["hora_pedida"], hora_fija=True)
    titulo = ((d.get("publicacion") or {}).get("titulo_interno") or pid)[:90]
    if d.get("mensaje_id"):
        telegram.cerrar_ficha(d["mensaje_id"], f"📅 Aprobado. Se publica {horarios.texto(cuando)}.")
    return f"📅 Aprobado: «{titulo}» sale {horarios.texto(cuando)}."


def fuentes_pendientes() -> None:
    """Deja el comentario con la fuente en las noticias de los últimos 3 días que salieron sin él."""
    from datetime import timedelta
    from . import instagram, telegram
    h = estado.historial()
    limite = (estado.ahora() - timedelta(days=3)).isoformat()
    hechos = []
    for p in h["publicados"]:
        if p.get("tipo") != "cambio" or p.get("fecha", "") < limite or p.get("fuente_comentada"):
            continue
        url = _url_fuente(p)
        if not url:
            continue
        texto = _texto_fuente(p, url)
        try:
            instagram._post(p["ig_media_id"], {"comment_enabled": "true"})
            instagram.comentar(p["ig_media_id"], texto)
            if p.get("ig_reel_id"):
                instagram.comentar(p["ig_reel_id"], texto)
            p["fuente_comentada"] = True
            hechos.append(p.get("titulo") or p["id"])
        except Exception as e:
            telegram.aviso(f"⚠️ No pude comentar la fuente en «{p.get('titulo')}»: {_corto(e)}")
    estado.guardar("historial", h)
    if hechos:
        telegram.aviso("📄 Agregué el enlace a la fuente en:\n• " + "\n• ".join(hechos))


def diagnostico_tokens() -> None:
    """Estado de los tokens de Meta (validez, permisos, vencimiento). No muestra los tokens."""
    import requests
    from . import telegram
    l = ["🔑 Diagnóstico de tokens de Meta:"]
    for nombre, t in (("estadísticas (IG_INSIGHTS_TOKEN)", config.IG_INSIGHTS_TOKEN),
                      ("publicación (IG_ACCESS_TOKEN)", config.IG_ACCESS_TOKEN)):
        if not t:
            l.append(f"• {nombre}: no configurado")
            continue
        try:
            d = requests.get("https://graph.facebook.com/debug_token", params={"input_token": t, "access_token": t},
                             timeout=30).json()
            if "error" in d:
                l.append(f"• {nombre}: ❌ {d['error'].get('message')}")
                continue
            d = d.get("data", {})
            from datetime import datetime
            vence = d.get("expires_at") or 0
            l.append(f"• {nombre}: {'✅ válido' if d.get('is_valid') else '❌ inválido'} · tipo {d.get('type')} · "
                     f"vence {datetime.fromtimestamp(vence).date() if vence else 'nunca'}"
                     + (f" · error: {d['error'].get('message')}" if d.get("error") else "")
                     + f"\n   permisos: {', '.join(d.get('scopes', []))}")
        except Exception as e:
            l.append(f"• {nombre}: no pude revisarlo ({_corto(e)})")
    try:
        r = requests.get(f"https://graph.facebook.com/v21.0/{config.FB_PAGE_ID}", params={
            "fields": "access_token,instagram_business_account", "access_token": config.IG_INSIGHTS_TOKEN}, timeout=30).json()
        l.append("• token de Página: " + ("✅ se obtiene bien" if "access_token" in r else f"❌ {r.get('error', {}).get('message')}"))
        if "access_token" in r:
            p = requests.get(f"https://graph.facebook.com/v21.0/{config.IG_USER_ID}",
                             params={"fields": "username", "access_token": r["access_token"]}, timeout=30).json()
            l.append("• Instagram con token de Página: " + (f"✅ @{p['username']}" if "username" in p else f"❌ {p.get('error', {}).get('message')}"))
    except Exception as e:
        l.append(f"• token de Página: no pude revisarlo ({_corto(e)})")
    telegram.aviso("\n".join(l))
    print("\n".join(l))


def probar_drive() -> None:
    """Solo lectura: lista la carpeta y muestra qué noticias encontraría (no redacta ni publica)."""
    from . import drive, telegram
    archivos = drive.listar()
    l = [f"📂 Carpeta de noticias: {len(archivos)} archivo(s)"]
    for a in archivos[:10]:
        try:
            ns = drive.separar_noticias(drive.descargar_texto(a))
            l.append(f"• {a['nombre']}: {len(ns)} noticia(s)")
            for n in ns:
                l.append(f"   – {n['titulo'][:80]}{' (ya publicada)' if drive.ya_publicada(n) else ''}")
        except Exception as e:
            l.append(f"• {a['nombre']}: no pude leerlo ({_corto(e)})")
    telegram.aviso("\n".join(l))
    print("\n".join(l))


def _plan_ya_hecho() -> str | None:
    """Si el tema del plan de hoy ya tiene borrador o ya salió, regresa el tema (para no pagar un duplicado)."""
    from . import editor
    plan = editor.plan_del_dia(estado.ahora().date())
    if not plan:
        return None
    usados = set(estado.historial()["temas_usados"])
    vivos = {(d.get("publicacion") or {}).get("tema") for d in estado.pendientes().values()
             if d.get("estado") in ("esperando", "programado", "publicado")}
    return plan["tema"] if plan["tema"] in usados | vivos else None


def respaldo_ahora() -> None:
    """Prepara ya el carrusel educativo del día (mismo tipo que toca hoy) y lo manda a aprobar."""
    from . import editor, telegram
    hecho = _plan_ya_hecho()
    if hecho:
        telegram.aviso(f"✋ El educativo de hoy («{hecho}») ya tiene borrador o ya salió. Para cambiarlo usa «Rehacer».")
        return
    preparar(editor.redactar_respaldo(), None)
    _guardar_en_repo()


def respaldo_si_toca() -> None:
    """Carrusel educativo del día (siempre, aunque haya noticias): fin de semana a las 8:30, entre semana a las 12:00."""
    from . import editor, telegram
    ahora = estado.ahora()
    hoy = ahora.date().isoformat()
    control = estado.cargar("control", {})
    if control.get("respaldo") == hoy:
        return
    # fin de semana: se prepara temprano para que salga en el horario de mayor alcance del día
    hora_limite = (8, 30) if ahora.weekday() >= 5 else (12, 0)
    if (ahora.hour, ahora.minute) < hora_limite:
        return
    control["respaldo"] = hoy
    estado.guardar("control", control)
    tipo = None  # sale todos los días, haya o no noticias (lo pidió Beto el 2 dic 2026)
    try:
        from . import lote
        plan = editor.plan_del_dia(ahora.date())  # tema fijo del día (contenido/plan_educativo.yaml)
        hoy_tipo = tipo or editor.tipo_del_dia(ahora.date())
        pub = lote.respaldo_de_reserva(hoy_tipo, plan["tema"] if plan else None) \
            if hoy_tipo not in ("semana", "calendario") else None
        preparar(pub or editor.redactar_respaldo(tipo), None)
    except Exception as e:
        telegram.aviso(f"⚠️ Falló el contenido de respaldo de hoy: {_corto(e)}")


def rehacer_sin_voz() -> None:
    """Borradores en espera que Beto pidió rehacer sin voz (cola `rehacer_sin_voz` de estado/control.json).
    Se vuelven a dibujar con el mismo contenido y el mismo guion (sin llamar a la IA, sin costo) y se mandan
    a Telegram como borrador nuevo para aprobar; el anterior queda como «rehecho»."""
    from . import telegram
    control = estado.cargar("control", {})
    cola = control.get("rehacer_sin_voz") or []
    if not cola:
        return
    pend = estado.pendientes()
    for pid in list(cola):
        d = pend.get(pid)
        if d and d.get("estado") == "esperando":
            try:
                pub = {k: v for k, v in d["publicacion"].items()
                       if k not in ("id", "portada", "imagenes", "reel", "diseno_video", "textos_alt", "caption_final",
                                    "con_voz")}
                pub["hashtags"] = [h for h in pub.get("hashtags", [])
                                   if h.lower() != ((d["publicacion"].get("portada") or {}).get("hashtag") or "").lower()]
                estado.actualizar_pendiente(pid, estado="rehecho")
                if d.get("mensaje_id"):
                    telegram.cerrar_ficha(d["mensaje_id"], "🔁 Rehecho sin voz: te mando la versión nueva para aprobar.")
                preparar(pub, d.get("candidato"), f"{pid}r{estado.ahora():%H%M}")
            except Exception as e:
                telegram.aviso(f"⚠️ No pude rehacer sin voz el borrador {pid}: {_corto(e)}")
        cola.remove(pid)
    control["rehacer_sin_voz"] = cola
    estado.guardar("control", control)
    _guardar_en_repo()


def diagnostico_telegram() -> None:
    """Por qué el bot no recibe clics: ¿hay un webhook puesto (que desvía los clics a otro lugar)?
    No lee mensajes (no compite con el turno en curso); manda el resultado a Telegram."""
    from urllib.parse import urlparse
    from . import telegram
    info = telegram._api("getWebhookInfo", {})
    url = info.get("url") or ""
    lineas = ["🩺 Diagnóstico de Telegram",
              f"Webhook: {'SÍ, a ' + (urlparse(url).hostname or '?') if url else 'no hay (correcto)'}",
              f"Clics/mensajes en cola: {info.get('pending_update_count', 0)}"]
    if info.get("last_error_message"):
        lineas.append(f"Último error del webhook: {info['last_error_message'][:200]}")
    texto = "\n".join(lineas)
    print(texto)
    telegram.aviso(texto)


def revisar() -> None:
    """Escucha Telegram durante unos minutos y atiende cada clic o respuesta en cuanto llega."""
    import time
    from . import telegram

    try:
        rehacer_sin_voz()
    except Exception as e:
        print(f"[Rehacer sin voz] {e}")

    fin = time.time() + config.MINUTOS_ESCUCHA * 60
    fallos_lectura = 0
    proxima_moderacion = 0.0
    proxima_comentarios = 0.0
    while True:
        restante = int(fin - time.time())
        if restante <= 5:
            break
        if time.time() >= proxima_moderacion:
            proxima_moderacion = time.time() + 2 * 60
            _moderar_facebook()
            try:
                publicar_historia_si_hora()
            except Exception as e:
                print(f"[Historia] {e}")
            try:
                try:
                    repartir_programados()  # un fallo aquí no debe frenar las publicaciones (AG02)
                except Exception as e:
                    print(f"[Reparto] {e}")
                publicar_programados()
            except Exception as e:
                print(f"[Programados] {e}")
        if time.time() >= proxima_comentarios:
            proxima_comentarios = time.time() + 30 * 60
            try:
                from . import comentarios
                nuevos = comentarios.moderar()
                if nuevos:
                    telegram.aviso("\n\n".join(nuevos[:10]) + ("" if len(nuevos) <= 10 else f"\n\n…y {len(nuevos) - 10} más."))
            except Exception as e:
                print(f"[Comentarios] {e}")
        try:
            acciones = telegram.leer_acciones(espera=min(30, restante))
        except Exception as e:  # un corte de red no debe tumbar el turno ni perder el estado
            print(f"[Telegram] fallo al leer, reintento: {e}")
            fallos_lectura += 1
            if fallos_lectura == 3:  # avisa una vez por turno: sin lectura, los botones no hacen nada
                try:
                    telegram.aviso("⚠️ No puedo leer tus clics de Telegram (los botones no responderán por ahora). "
                                   f"Detalle: {str(e)[:300]}")
                except Exception:
                    pass
            time.sleep(5)
            continue
        fallos_lectura = 0
        if acciones:
            _atender(acciones)


def _atender(acciones: list[dict]) -> None:
    from . import telegram
    for a in acciones:
        try:
            _atender_una(a)
        except Exception as e:
            telegram.aviso(f"❌ Algo falló al atender tu solicitud ({a.get('accion')} {a.get('id','')}): {e}")


def _atender_una(a: dict) -> None:
    from . import editor, fuentes, instagram, telegram

    if True:
        if a["accion"] == "estado":
            p = [f"{k}: {v['estado']}" for k, v in estado.pendientes().items()]
            telegram.aviso("📊 Publicados hoy: %d\n%s" % (estado.publicados_hoy(), "\n".join(p) or "Sin borradores"))
            return
        if a["accion"] == "respaldo":
            hecho = _plan_ya_hecho()
            if hecho:
                telegram.aviso(f"✋ El educativo de hoy («{hecho}») ya tiene borrador o ya salió. Para cambiarlo usa «Rehacer».")
                return
            preparar(editor.redactar_respaldo(), None)
            _guardar_en_repo()
            return

        if a["accion"] == "pdf":
            _pdf_recibido(a)
            return
        if a["accion"] in ("pdfgo", "pdfno"):
            _pdf_decision(a)
            return
        if a["accion"] == "tts":
            from . import tiktok_ficha
            tiktok_ficha.marcar_subido(a["id"])
            if a.get("mensaje_id"):
                telegram.quitar_botones(a["mensaje_id"])
            return
        if a["accion"] in ("drvsi", "drvno"):
            _drive_decision(a)
            return
        if a["accion"] == "horario":
            telegram.aviso(cambiar_horario(a))
            _guardar_en_repo()
            return
        if a["accion"] == "hsi":
            if a.get("mensaje_id"):
                telegram.quitar_botones(a["mensaje_id"])
            telegram.aviso(confirmar_horario(a["id"]))
            _guardar_en_repo()
            return
        if a["accion"] == "consumo":
            telegram.aviso(resumen_consumo(7))
            return
        if a["accion"] == "saldo":
            telegram.aviso(registrar_saldo(a.get("valor", "")))
            return
        if a["accion"] == "metricas":
            from . import metricas
            try:
                metricas.recolectar()
                telegram.aviso(metricas.reporte())
            except Exception as e:
                telegram.aviso(f"📈 {_explicar_permiso(e)}")
            return
        if a["accion"] == "tt":
            from . import tiktok_ficha
            tiktok_ficha.atender(a["id"])
            if a["id"].split("|")[1] in ("publicar", "omitir"):
                _guardar_en_repo()
            return
        if a["accion"] == "tttitulo":
            from . import tiktok_ficha
            tiktok_ficha.cambiar_titulo(a["id"], a["texto"])
            _guardar_en_repo()
            return
        if a["accion"] == "tiktok":
            from . import tiktok
            if not (config.TIKTOK_CLIENT_KEY and config.TIKTOK_CLIENT_SECRET):
                telegram.aviso("⚠️ Faltan los secretos TIKTOK_CLIENT_KEY y TIKTOK_CLIENT_SECRET en GitHub.")
            elif (a.get("codigo") or "").lower() == "prueba":
                probar_tiktok()
            elif a.get("codigo"):
                try:
                    nombre = tiktok.conectar(a["codigo"])
                    telegram.aviso(f"✅ TikTok conectado: {nombre}. Los próximos reels aprobados también se publicarán ahí"
                                   + ("." if config.TIKTOK_ACTIVO else " cuando actives TIKTOK_ACTIVO."))
                except Exception as e:
                    telegram.aviso(f"⚠️ No se pudo conectar TikTok: {_corto(e)}\nEl código dura pocos minutos; "
                                   "escribe «tiktok» para pedir un enlace nuevo.")
            else:
                telegram.aviso("🔗 Para conectar TikTok:\n1. Abre este enlace con la cuenta de Debe Saber y autoriza:\n"
                               f"{tiktok.enlace_autorizacion()}\n2. Copia el código que aparece y mándamelo así:\n"
                               "tiktok EL_CODIGO\n(El código dura pocos minutos.)")
            _guardar_en_repo()
            return
        if a["accion"] == "historia":
            for h in estado.cargar("historias", {}).values():
                if h.get("fecha") == estado.ahora().date().isoformat() and h.get("estado") in ("esperando", "aprobada"):
                    telegram.aviso("Ya hay una historia de hoy pendiente o aprobada. Usa «🔁 Otra» en su ficha si quieres cambiarla.")
                    return
            preparar_historia()
            control = estado.cargar("control", {})
            control["historia"] = estado.ahora().date().isoformat()
            estado.guardar("control", control)
            return
        if a["accion"] in ("hok", "hreh", "hdes"):
            _atender_historia(a)
            return

        pend = estado.pendientes().get(a["id"])
        if not pend:
            # Puede venir de una tarea manual que corrió en paralelo: traigo el estado más reciente y reviso de nuevo
            _guardar_en_repo()
            pend = estado.pendientes().get(a["id"])
        if not pend:
            telegram.aviso(f"No encontré el borrador {a['id']}: caducó hace más de 7 días o se perdió en un fallo del bot. "
                           "Escribe «respaldo» o reenvía el PDF para generarlo de nuevo.")
            return
        if a["accion"] == "ya" and pend["estado"] == "programado":
            _publicar_pendiente(a["id"])
            return
        if pend["estado"] == "programado" and a["accion"] in ("des", "reh"):
            pass  # aún no sale: se puede descartar o corregir antes de su hora
        elif pend["estado"] not in ("esperando", "caducado"):
            telegram.aviso(f"El borrador {a['id']} ya estaba en estado «{pend['estado']}».")
            return
        pub, mid = pend["publicacion"], pend["mensaje_id"]

        if a["accion"] == "des":
            estado.actualizar_pendiente(a["id"], estado="descartado")
            telegram.cerrar_ficha(mid, "🗑 Descartado. No se publicará.")

        elif a["accion"] == "pub":
            from datetime import datetime, timedelta
            from . import horarios
            cuando = horarios.hueco_para(pub)
            fijo = pub.get("programar_para")  # pieza externa con hora elegida: se respeta si sigue libre y a tiempo
            if fijo:
                try:
                    f = datetime.fromisoformat(fijo)
                    if f >= estado.ahora() + timedelta(minutes=5) and \
                            fijo not in {d.get("programado_para") for d in estado.pendientes().values()
                                         if d.get("estado") == "programado"}:
                        cuando = f
                except ValueError:
                    pass
            estado.actualizar_pendiente(a["id"], estado="programado", programado_para=cuando.isoformat(timespec="minutes"),
                                        aprobado_en=estado.ahora().isoformat(timespec="minutes"))
            telegram.cerrar_ficha(mid, f"📅 Aprobado. Se publica {horarios.texto(cuando)}, repartido en el día con las "
                                       "demás publicaciones.")
            telegram.preguntar(f"¿Lo quieres antes? «{pub.get('titulo_interno', a['id'])}»",
                               [("⚡ Publicar ahora", f"ya|{a['id']}")])
            _guardar_en_repo()

        elif a["accion"] == "ya":
            _publicar_pendiente(a["id"])

        elif a["accion"] == "reh" and pub.get("externa"):
            telegram.aviso("✋ Esta pieza se hizo fuera del bot, así que no la puedo rehacer aquí. Pídele los cambios a "
                           "Claude en el proyecto «Debe Saber»; el borrador sigue disponible para Publicar o Descartar.")

        elif a["accion"] == "reh":
            estado.actualizar_pendiente(a["id"], estado="rehecho")
            telegram.quitar_botones(mid)
            cand = pend.get("candidato")
            try:
                pide_mas = bool(re.search(r"expli|desarroll|contexto|origen|detalle|por ?qu[eé]|"
                                          r"profundi|ampl[ií]a|m[aá]s info", a.get("indicaciones", ""), re.I))
                if a.get("indicaciones") and pub.get("slides") and not (editor.es_de_drive(cand) and pide_mas):
                    # Con indicaciones: se ajusta el borrador sin volver a investigar (mucho más barato).
                    # Excepción (17 dic): en noticias de Drive, si Beto pide explicar más, se vuelve a leer la fuente
                    # oficial; ajustar() solo repartía las mismas viñetas en más láminas.
                    nueva = editor.ajustar(pub, a["indicaciones"])
                elif cand:
                    if cand.get("texto_archivo"):
                        texto = (config.RAIZ / cand["texto_archivo"]).read_text(encoding="utf-8")
                    elif cand.get("origen") == "DOF" and cand.get("codigo"):
                        texto = fuentes.texto_nota_dof(cand["codigo"])
                    else:
                        texto = ""
                    nueva = editor.redactar_cambio(cand, texto, a.get("indicaciones", ""))
                else:
                    # Se conserva el tema y el día del educativo (el plan fijo no se recorre al rehacer)
                    from datetime import date as _date
                    fp = pub.get("fecha_plan")
                    nueva = editor.redactar_respaldo(pub.get("tipo"), a.get("indicaciones", ""),
                                                     fecha=_date.fromisoformat(fp) if fp else None,
                                                     tema=pub.get("tema"))
                nueva["rehacer_guion"] = True
                nueva.pop("guion_video", None)
                if a.get("indicaciones"):
                    nueva["indicaciones_video"] = a["indicaciones"]
                preparar(nueva, cand, pid=f"{a['id'].split('r')[0]}r{estado.ahora().strftime('%H%M')}")
                _guardar_en_repo()  # así puedes publicar la nueva versión sin esperar
            except Exception as e:
                estado.actualizar_pendiente(a["id"], estado="esperando")
                telegram.aviso(f"⚠️ No pude rehacer {a['id']}: {e}. El borrador anterior sigue disponible.")


# ------------------------------------------------------------------ PDF enviado por Telegram
def _texto_pdf(datos: bytes) -> str:
    import io
    from pypdf import PdfReader
    lector = PdfReader(io.BytesIO(datos))
    return "\n".join((p.extract_text() or "") for p in lector.pages).strip()


def _ya_publicado() -> list[dict]:
    items = []
    for p in estado.publicados_desde(90):
        f = (p.get("fuentes") or [{}])[0]
        items.append({"estado": "publicado", "fecha": p["fecha"][:10], "titulo": p.get("titulo") or "",
                      "fuente": f"{f.get('nombre', '')} {f.get('url', '')}"})
    for pid, d in estado.pendientes().items():
        if d["estado"] in ("esperando", "caducado"):
            pub = d.get("publicacion") or {}
            f = (pub.get("fuentes") or [{}])[0]
            items.append({"estado": "pendiente", "fecha": d["creado"][:10], "titulo": pub.get("titulo_interno", ""),
                          "fuente": f"{f.get('nombre', '')} {f.get('url', '')}"})
    return items[-80:]


def _pdf_recibido(a: dict) -> None:
    from . import editor, telegram
    datos = telegram.descargar(a["file_id"])
    texto = _texto_pdf(datos)
    if len(texto) < 300:
        telegram.aviso("⚠️ No pude leer texto en ese PDF (parece escaneado o es una imagen). "
                       "Mándame una versión con texto seleccionable o la liga oficial.")
        return
    info = editor.analizar_documento(texto, a["nombre"], _ya_publicado())
    did = "pdf" + estado.ahora().strftime("%m%d%H%M%S")
    carpeta = config.DIR_ESTADO / "pdfs"
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / f"{did}.txt").write_text(texto[:120000], encoding="utf-8")
    candidato = {
        "id": did, "origen": info.get("origen") or "Documento oficial", "organismo": info.get("organismo", ""),
        "titulo": info.get("titulo_oficial") or a["nombre"], "fecha": info.get("fecha_publicacion", ""),
        "url": info.get("url_oficial") or "", "texto_archivo": f"estado/pdfs/{did}.txt",
        "relevancia": "—", "razon": "documento enviado por ti",
    }
    pend = estado.cargar("pdfs_en_espera", {})
    pend[did] = {"candidato": candidato, "indicaciones": a.get("indicaciones", ""), "info": info}
    estado.guardar("pdfs_en_espera", pend)

    dudas = []
    if info.get("ya_publicado"):
        dudas.append(f"🔁 Parece que ya lo cubrimos: «{info.get('coincide_con', '')}».")
    if not info.get("es_documento_oficial", True):
        dudas.append("⚠️ No parece un documento oficial.")
    if dudas:
        telegram.preguntar(
            f"📄 {candidato['titulo']}\n" + "\n".join(dudas) + f"\n{info.get('explicacion', '')}\n\n¿Preparo el carrusel de todas formas?",
            [("📄 Sí, prepararlo", f"pdfgo|{did}"), ("✋ No", f"pdfno|{did}")])
        _guardar_en_repo()
        return
    telegram.aviso(f"✅ No encontré publicaciones previas de «{candidato['titulo']}». Preparo el carrusel…")
    _pdf_generar(did)


def _pdf_decision(a: dict) -> None:
    pend = estado.cargar("pdfs_en_espera", {})
    if a["id"] not in pend:
        from . import telegram
        telegram.aviso("No encontré ese documento en espera (quizá ya se procesó).")
        return
    if a["accion"] == "pdfno":
        del pend[a["id"]]
        estado.guardar("pdfs_en_espera", pend)
        return
    _pdf_generar(a["id"])


def _pdf_generar(did: str) -> None:
    from . import editor
    pend = estado.cargar("pdfs_en_espera", {})
    d = pend.pop(did)
    estado.guardar("pdfs_en_espera", pend)
    cand = d["candidato"]
    texto = (config.RAIZ / cand["texto_archivo"]).read_text(encoding="utf-8")
    pub = editor.redactar_cambio(cand, texto[:60000], d.get("indicaciones", ""))
    preparar(pub, cand)
    _guardar_en_repo()


def facebook_anteriores() -> None:
    """Sube a la Página de Facebook la bienvenida y lo ya publicado en Instagram que aún no está ahí."""
    from . import facebook, telegram
    if not facebook.activo():
        raise SystemExit("Falta configurar FB_PAGE_ID y FB_PAGE_TOKEN")
    hechos = estado.cargar("facebook", {})
    ids = ["bienvenida"] + [p["id"] for p in estado.historial()["publicados"]]
    for pid in ids:
        if pid in hechos:
            continue
        ruta = config.DIR_MEDIA / pid / "publicacion.json"
        if not ruta.exists():
            print(f"[Facebook] sin imágenes guardadas para {pid}, lo salto")
            continue
        pub = json.loads(ruta.read_text(encoding="utf-8"))
        urls = [f"{config.URL_MEDIA}/{pid}/{n}" for n in pub["imagenes"]]
        try:
            fid, enlace = facebook.publicar(urls, pub["caption_final"])
        except Exception as e:
            telegram.aviso(f"⚠️ No pude subir {pid} a Facebook: {e}")
            continue
        hechos[pid] = {"id": fid, "enlace": enlace}
        estado.guardar("facebook", hechos)
        telegram.aviso(f"📘 Subido a Facebook: {pub.get('titulo_interno') or pid}\n{enlace}")
        print(f"[Facebook] {pid} → {enlace}")


def probar_facebook() -> None:
    """Comprueba el token de la Página y oculta los comentarios pendientes."""
    import requests
    from . import facebook, telegram
    yo = requests.get(f"{config.IG_API}/me", params={"fields": "id,name", "access_token": config.FB_PAGE_TOKEN}, timeout=60).json()
    es_pagina = yo.get("id") == config.FB_PAGE_ID
    try:
        n = facebook.ocultar_comentarios()
        res = f"puedo leer y ocultar comentarios (ocultados ahora: {n})"
    except Exception as e:
        res = f"NO puedo moderar comentarios: {e}"
    msg = (f"🔎 Prueba de Facebook\nToken guardado: {'de la Página ✅ (no caduca)' if es_pagina else 'de usuario ⚠️ (caduca)'}"
           f"\nModeración: {res}")
    print(msg)
    telegram.aviso(msg)


def probar_tiktok() -> None:
    """Revisa la conexión con TikTok y vuelve a intentar subir el último reel publicado en Instagram."""
    from . import telegram, tiktok
    lineas = ["🎵 Prueba de TikTok:"]
    try:
        info = tiktok._post("/post/publish/creator_info/query/")
        lineas.append(f"• Cuenta: {info.get('creator_username')} · privacidad permitida: "
                      f"{', '.join(info.get('privacy_level_options') or [])}")
        ultimo = next((p for p in reversed(estado.historial()["publicados"])
                       if (config.DIR_MEDIA / p["id"] / "reel.mp4").exists()), None)
        if not ultimo:
            lineas.append("• No encontré un reel publicado para reintentar.")
        else:
            pend = estado.pendientes().get(ultimo["id"], {}).get("publicacion", {})
            texto = tiktok.texto_para_tiktok(pend.get("caption_final") or pend.get("caption") or ultimo.get("titulo") or "Debe Saber")
            from . import tiktok_ficha
            tiktok_ficha.crear(ultimo["id"] + "-p", config.DIR_MEDIA / ultimo["id"] / "reel.mp4", texto)
            lineas.append(f"✅ Te mandé la ficha de TikTok para «{ultimo.get('titulo')}».")
    except Exception as e:
        lineas.append(f"❌ {_corto(e)}")
    telegram.aviso("\n".join(lineas))


def comentarios_videos() -> None:
    """Abre los comentarios en los reels ya publicados (los carruseles siguen cerrados)."""
    from . import comentarios, telegram
    telegram.aviso(f"💬 Comentarios abiertos en {comentarios.abrir_en_reels()} reels. Los carruseles siguen cerrados.")


def probar_metricas() -> None:
    from . import metricas, telegram
    try:
        n = metricas.recolectar()
        telegram.aviso(f"📈 Estadísticas conectadas: {n} mediciones nuevas.\n\n{metricas.reporte()}")
    except Exception as e:
        from . import metricas as _m
        telegram.aviso(f"📈 No pude leer estadísticas: {_explicar_permiso(e)}\nDetalle: {str(e)[:300]}\n"
                       f"Token de estadísticas configurado: {'sí' if config.IG_INSIGHTS_TOKEN else 'no'}")


def diagnostico_meta() -> None:
    """Solo lectura: a qué usuario, páginas y negocio pertenece el token con el que se publica."""
    from . import instagram, telegram
    l = ["🔎 Diagnóstico de Meta (token de publicación):"]
    for ruta, params in (("me", {"fields": "id,name"}),
                         ("me/accounts", {"fields": "name,id,instagram_business_account"}),
                         (config.IG_USER_ID, {"fields": "username"}),
                         ("me/businesses", {"fields": "name,id"})):
        try:
            l.append(f"• {ruta}: {json.dumps(instagram._get(ruta, params), ensure_ascii=False)[:400]}")
        except Exception as e:
            l.append(f"• {ruta}: {str(e)[:200]}")
    telegram.aviso("\n".join(l))


def probar_videos() -> None:
    """Prueba en el servidor real que la historia y el Reel se generan (sin publicar nada)."""
    import json as _j
    from pathlib import Path
    from . import historia, reel, telegram, video
    h = {"afirmacion": "Prueba: si gano menos de **$400,000** ya no declaro", "veredicto": "FALSO",
         "explicacion": "Mensaje de **prueba** del sistema.", "fuente": "Prueba"}
    res = []
    for nombre, fn in (("historia", lambda d: historia.renderizar(h, d)),
                       ("reel", lambda d: reel.renderizar({**_j.loads(Path("muestras/ejemplo_cambio.json").read_text()),
                                                           "tipo": "cambio"}, None, d))):
        destino = Path(f"/tmp/prueba_{nombre}.mp4")
        try:
            fn(destino)
            res.append(f"✅ {nombre}: {destino.stat().st_size // 1024} KB")
        except Exception as e:
            res.append(f"❌ {nombre}: {_corto(e)}")
    # plan B forzado
    original = video._con_transiciones
    video._con_transiciones = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("falla simulada"))
    try:
        historia.renderizar(h, Path("/tmp/prueba_planb.mp4"))
        res.append("✅ plan B (cortes simples): funciona")
    except Exception as e:
        res.append(f"❌ plan B: {_corto(e)}")
    finally:
        video._con_transiciones = original
    msg = "🧪 Prueba de videos en el servidor:\n" + "\n".join(res)
    print(msg)
    telegram.aviso(msg)


def probar_voz() -> None:
    """Video corto de prueba con la voz real (no publica nada): llega a Telegram para escucharlo."""
    from pathlib import Path
    from . import reel_llamativo, telegram
    guion = [
        {"texto": "¿Ese gasto *sí* se deduce?", "voz": "¿Ese gasto de tu negocio sí se puede deducir?"},
        {"texto": "Pide *factura* con tu RFC", "etiqueta": "PASO 1",
         "voz": "Primero, pide factura a tu nombre y con tu RFC."},
        {"texto": "¿Más de $2,000? *Sin efectivo*", "etiqueta": "OJO",
         "voz": "Si pasa de dos mil pesos, págalo con transferencia o tarjeta, no en efectivo."},
        {"texto": "En RESICO *no* deduces", "etiqueta": "CLAVE",
         "voz": "Y ojo: en RESICO, como persona física, no deduces gastos."},
        {"texto": "*Guárdalo* y síguenos", "voz": "Guárdalo y síguenos en debe saber."},
    ]
    destino = Path("/tmp/prueba_voz.mp4")
    try:
        reel_llamativo.renderizar(guion, "error", destino, 0, {"apertura": "lima", "entrada": "pop", "ciclo": 0},
                                  con_voz=True)
        with open(destino, "rb") as v:
            telegram._api("sendVideo", {"chat_id": config.TELEGRAM_CHAT_ID, "supports_streaming": "true",
                                        "width": 1080, "height": 1920,
                                        "caption": f"🧪 Prueba de voz (no se publica)\nMotor: {reel_llamativo.ULTIMA_VOZ}"
                                                   f" · voz «{config.OPENAI_VOZ}»"}, {"video": v})
        print(f"Prueba de voz enviada: {reel_llamativo.ULTIMA_VOZ}")
    except Exception as e:
        telegram.aviso(f"❌ Prueba de voz: {_corto(e)}")
    _guardar_en_repo()


def muestras_voz() -> None:
    """Muestras de voz para elegir (no publica nada): el guion del Reel de lanzamiento leído por varias voces de
    OpenAI con indicaciones nuevas. Llegan a Telegram como audios para escucharlos y comparar."""
    import subprocess
    from pathlib import Path
    import requests
    from . import narracion, telegram
    texto = ("¿Te pidieron factura y aún no te das de alta? Calma, tiene salida. Primero, tu alta en el SAT. "
             "Es un trámite gratuito. Después, eliges bien tu régimen. Y al final, tu primera factura. La puedes hacer "
             "con la herramienta gratuita del SAT. Todo esto viene en el Nivel 1: tres manuales, desde cero, por "
             "doscientos noventa y nueve pesos. Comenta «factura» y te mando el enlace.")
    nuevas = ("Eres una persona mexicana de unos treinta años platicando con un amigo que acaba de empezar su negocio. "
              "Acento neutro del centro de México, natural y cálido, con sonrisa en la voz. Habla como en una "
              "conversación real, no como locutor ni como anuncio: frases con pausas naturales, sin exagerar la "
              "entonación ni alargar las vocales. Ritmo un poco ágil. Pronuncia SAT como «sat» y RFC letra por letra.")
    opciones = [("A", "coral", narracion.INSTRUCCIONES, "la voz de hoy, para comparar"),
                ("B", "coral", nuevas, "misma voz, mejor dirigida"),
                ("C", "marin", nuevas, "voz femenina nueva"),
                ("D", "cedar", nuevas, "voz masculina nueva"),
                ("E", "sage", nuevas, "voz femenina tranquila"),
                ("F", "ash", nuevas, "voz masculina con energía")]
    cab = {"Authorization": f"Bearer {config.OPENAI_API_KEY}"}
    for letra, voz, instr, nota in opciones:
        try:
            r = requests.post("https://api.openai.com/v1/audio/speech", headers=cab, timeout=120,
                              json={"model": "gpt-4o-mini-tts", "voice": voz, "input": texto,
                                    "instructions": instr, "response_format": "wav"})
            r.raise_for_status()
            wav, mp3 = Path(f"/tmp/muestra_{letra}.wav"), Path(f"/tmp/Opcion_{letra}_{voz}.mp3")
            wav.write_bytes(r.content)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "128k", str(mp3)], check=True)
            with open(mp3, "rb") as a:
                telegram._api("sendAudio", {"chat_id": config.TELEGRAM_CHAT_ID, "title": f"Opción {letra} · {voz}",
                                            "caption": f"🎙️ Opción {letra} · voz «{voz}» · {nota}"}, {"audio": a})
        except Exception as e:
            telegram.aviso(f"❌ Muestra de voz {letra} ({voz}): {_corto(e)}")


def enviar_historias() -> None:
    """Manda a Telegram, como archivos sin comprimir, las historias que Beto sube a mano desde la app
    (externas/historias-<nombre>/: grupos por prefijo «grupo-NN.jpg», más un instrucciones.txt opcional).
    No publica nada."""
    import json as _json
    from . import telegram
    raiz = config.RAIZ / "externas"
    for carpeta in sorted(c for c in raiz.glob("historias-*") if c.is_dir()):
        notas = carpeta / "instrucciones.txt"
        if notas.exists():
            telegram.aviso(notas.read_text(encoding="utf-8"))
        grupos: dict[str, list[Path]] = {}
        for img in sorted(carpeta.glob("*.jpg")):
            grupos.setdefault(img.stem.split("-")[0], []).append(img)
        for nombre, imagenes in grupos.items():
            medios, archivos = [], {}
            for i, ruta in enumerate(imagenes[:10]):
                clave = f"doc{i}"
                archivos[clave] = (ruta.name, ruta.read_bytes(), "image/jpeg")
                medios.append({"type": "document", "media": f"attach://{clave}"})
            medios[-1]["caption"] = f"📲 Destacada «{nombre.capitalize()}»: {len(imagenes) - 1} historias + portada (00)."
            try:
                telegram._api("sendMediaGroup", {"chat_id": config.TELEGRAM_CHAT_ID, "media": _json.dumps(medios)},
                              archivos)
            except Exception as e:
                telegram.aviso(f"❌ Historias «{nombre}»: {_corto(e)}")


def sin_comentarios() -> None:
    """Apaga los comentarios de todas las publicaciones ya hechas en Instagram."""
    from . import instagram, telegram
    ids = instagram.publicaciones()
    fallos = []
    for mid in ids:
        try:
            instagram.desactivar_comentarios(mid)
        except Exception as e:
            fallos.append(f"{mid}: {e}")
    print(f"[Instagram] comentarios apagados en {len(ids) - len(fallos)} de {len(ids)}")
    for f in fallos:
        print(f)
    telegram.aviso(f"💬 Comentarios apagados en Instagram: {len(ids) - len(fallos)} de {len(ids)} publicaciones."
                   + (f"\nFallos: {fallos[0]}" if fallos else ""))


# ------------------------------------------------------------------ historia diaria
def _hhmm(texto: str) -> tuple[int, int]:
    h, m = texto.split(":")
    return int(h), int(m)


def preparar_historia(indicaciones: str = "") -> None:
    from . import editor, historia, telegram
    hoy = estado.ahora().date().isoformat()
    hid = "h" + estado.ahora().strftime("%Y%m%d-%H%M%S")
    from . import lote
    h = (lote.historia_de_hoy() if not indicaciones else None) or editor.redactar_vf(historia.usadas(), indicaciones)
    carpeta = config.DIR_MEDIA / hid
    carpeta.mkdir(parents=True, exist_ok=True)
    video = historia.renderizar(h, carpeta / "historia.mp4")
    mid = telegram.enviar_historia(hid, h, video, config.HORA_HISTORIA)
    hs = estado.cargar("historias", {})
    hs[hid] = {**h, "fecha": hoy, "estado": "esperando", "mensaje_id": mid}
    estado.guardar("historias", hs)
    _guardar_en_repo()


def _publicar_historia(hid: str) -> None:
    from . import instagram, telegram
    hs = estado.cargar("historias", {})
    h = hs[hid]
    try:
        instagram.publicar_historia(config.DIR_MEDIA / hid / "historia.mp4")
        h["estado"] = "publicada"
        telegram.cerrar_ficha(h["mensaje_id"], "📱 ¡Historia publicada en Instagram!")
    except Exception as e:
        h["estado"] = "fallida"
        telegram.aviso(_explicar_error_meta(hid, e).replace("Vuelve a tocar «Publicar» en la ficha: el borrador sigue disponible 7 días.",
                                                             "La historia de hoy no salió; mañana se prepara otra."))
    estado.guardar("historias", hs)


def historia_si_toca() -> None:
    """Prepara la historia por la mañana y publica la aprobada a su hora."""
    from . import telegram
    if not config.HISTORIA_ACTIVA:
        return
    ahora = estado.ahora()
    hoy = ahora.date().isoformat()
    actual = (ahora.hour, ahora.minute)
    control = estado.cargar("control", {})
    intentos = control.get("historia_intentos", {})
    n = intentos.get(hoy, 0)
    ya_programada = any(h.get("fecha") == hoy and h.get("estado") == "aprobada"
                        for h in estado.cargar("historias", {}).values())  # p. ej. una que se apartó para este día
    if (control.get("historia") != hoy and n < 3 and not ya_programada
            and actual >= _hhmm(config.HORA_PREPARAR_HISTORIA) and actual < _hhmm(config.HORA_HISTORIA)):
        control["historia_intentos"] = {hoy: n + 1}
        estado.guardar("control", control)
        try:
            preparar_historia()
            control = estado.cargar("control", {})
            control["historia"] = hoy
            estado.guardar("control", control)
        except Exception as e:
            print(f"[Historia] intento {n + 1} falló: {e}")
            if n + 1 >= 3:  # solo avisa si ya no se va a reintentar
                telegram.aviso(f"⚠️ Hoy no pude preparar la historia tras 3 intentos ({_corto(e)}). Mañana lo intento de nuevo.")
    publicar_historia_si_hora()


def publicar_historia_si_hora() -> None:
    ahora = estado.ahora()
    actual, hoy = (ahora.hour, ahora.minute), ahora.date().isoformat()
    if actual >= _hhmm(config.HORA_HISTORIA) and actual <= (22, 30):
        for hid, h in estado.cargar("historias", {}).items():
            if h.get("fecha") == hoy and h.get("estado") == "aprobada":
                _publicar_historia(hid)
                _guardar_en_repo()


def _atender_historia(a: dict) -> None:
    from . import telegram
    hs = estado.cargar("historias", {})
    h = hs.get(a["id"])
    if not h or h.get("estado") != "esperando":
        telegram.aviso("Esa historia ya no está disponible (ya se publicó, se descartó o es de otro día).")
        return
    ahora = estado.ahora()
    if a["accion"] == "hdes":
        h["estado"] = "descartada"
        estado.guardar("historias", hs)
        telegram.cerrar_ficha(h["mensaje_id"], "🗑 Historia descartada. Hoy no habrá historia.")
    elif a["accion"] == "hok":
        if h["fecha"] != ahora.date().isoformat() or (ahora.hour, ahora.minute) > (22, 30):
            h["estado"] = "vencida"
            estado.guardar("historias", hs)
            telegram.cerrar_ficha(h["mensaje_id"], "⌛ Esta historia era para otro día; no se publicó.")
            return
        h["estado"] = "aprobada"
        estado.guardar("historias", hs)
        if (ahora.hour, ahora.minute) >= _hhmm(config.HORA_HISTORIA):
            _publicar_historia(a["id"])
        else:
            telegram.cerrar_ficha(h["mensaje_id"], f"✅ Aprobada. Sale hoy a las {config.HORA_HISTORIA}.")
    elif a["accion"] == "hreh":
        h["estado"] = "rehecha"
        estado.guardar("historias", hs)
        telegram.quitar_botones(h["mensaje_id"])
        preparar_historia(a.get("indicaciones", ""))
    _guardar_en_repo()


def resumen_consumo(dias: int = 7) -> str:
    from datetime import timedelta
    c = estado.cargar("consumo", {})
    desde = (estado.ahora().date() - timedelta(days=dias - 1)).isoformat()
    tareas: dict = {}
    for dia, ts in c.items():
        if dia >= desde:
            for t, v in ts.items():
                x = tareas.setdefault(t, {"llamadas": 0, "usd": 0.0, "entrada": 0, "salida": 0, "busquedas": 0})
                for k in x:
                    x[k] += v.get(k, 0)
    if not tareas:
        return "Aún no hay consumo registrado."
    nombres = {"buscar_sitios": "Búsqueda en sitios oficiales", "evaluar": "Calificar relevancia",
               "redactar_novedad": "Redactar novedades", "redactar_respaldo": "Redactar respaldo",
               "historia": "Historia diaria", "ajustar": "Ajustes del revisor", "pdf": "Analizar PDF"}
    total = sum(v["usd"] for v in tareas.values())
    lineas = [f"💰 Consumo de IA, últimos {dias} días: {total:.2f} USD (≈ {total / dias:.2f} al día)"]
    for t, v in sorted(tareas.items(), key=lambda x: -x[1]["usd"]):
        lineas.append(f"• {nombres.get(t, t)}: {v['usd']:.2f} USD · {v['llamadas']} consultas · "
                      f"{v['entrada'] // 1000}k tokens leídos · {v['busquedas']} búsquedas")
    try:
        from . import narracion
        if narracion.consumo_mes():
            lineas.append(narracion.consumo_mes())
    except Exception:
        pass
    return "\n".join(lineas)


def _gastado_desde(marca: dict) -> float:
    """USD estimados desde que Beto registró su saldo (el consumo se guarda por día)."""
    c = estado.cargar("consumo", {})
    total = 0.0
    for dia, ts in c.items():
        if dia >= marca["dia"]:
            total += sum(v.get("usd", 0) for v in ts.values())
    return total - marca.get("base_dia", 0.0)


def _peor_dia(dias: int = 7) -> float:
    from datetime import timedelta
    c = estado.cargar("consumo", {})
    desde = (estado.ahora().date() - timedelta(days=dias)).isoformat()
    hoy = estado.ahora().date().isoformat()
    vals = [sum(v.get("usd", 0) for v in ts.values()) for dia, ts in c.items() if desde <= dia < hoy]
    return max(vals + [1.5])  # nunca menos de 1.5 USD por si la semana fue tranquila


def saldo_estimado() -> float | None:
    marca = estado.cargar("saldo_api", {})
    if not marca.get("usd") and marca.get("usd") != 0:
        return None
    return round(marca["usd"] - _gastado_desde(marca), 2)


def registrar_saldo(valor: str) -> str:
    """Beto escribe «saldo 23.50» con lo que ve en console.anthropic.com → Billing.
    La API de Claude no informa el saldo, así que el bot lo estima restando lo que gasta desde entonces."""
    valor = (valor or "").replace("$", "").replace("usd", "").replace("USD", "").replace(",", ".").strip()
    if valor:
        try:
            usd = float(valor)
        except ValueError:
            return "No entendí la cantidad. Escribe, por ejemplo: saldo 23.50"
        c = estado.cargar("consumo", {})
        hoy = estado.ahora().date().isoformat()
        base = sum(v.get("usd", 0) for v in c.get(hoy, {}).values())
        estado.guardar("saldo_api", {"usd": usd, "dia": hoy, "base_dia": round(base, 4),
                                     "registrado": estado.ahora().isoformat(timespec="minutes")})
        control = estado.cargar("control", {})
        control.pop("aviso_saldo", None)
        estado.guardar("control", control)
        return (f"✅ Saldo registrado: {usd:.2f} USD. Te aviso cuando el estimado ya no alcance para un día "
                f"de gasto fuerte (hoy ≈ {_peor_dia():.2f} USD).")
    est = saldo_estimado()
    if est is None:
        return ("Aún no tengo tu saldo. Míralo en console.anthropic.com → Billing y escríbeme, por ejemplo: saldo 23.50")
    marca = estado.cargar("saldo_api", {})
    return (f"💳 Saldo estimado de la API: {est:.2f} USD (registraste {marca['usd']:.2f} el {marca['registrado'][:10]}). "
            f"Un día de gasto fuerte cuesta ≈ {_peor_dia():.2f} USD. Es un cálculo del bot; el dato exacto está en la consola.")


def aviso_saldo_si_toca() -> None:
    """Avisa una vez al día si el saldo estimado ya no alcanza para el día siguiente. No recarga nada:
    la decisión de recargar es de Beto (acuerdo del 5 dic 2026)."""
    from . import telegram
    est = saldo_estimado()
    if est is None:
        return
    necesario = _peor_dia()
    control = estado.cargar("control", {})
    hoy = estado.ahora().date().isoformat()
    if est < necesario and control.get("aviso_saldo") != hoy:
        control["aviso_saldo"] = hoy
        estado.guardar("control", control)
        telegram.aviso(f"⚠️ Saldo de la API de Claude: quedan ≈ {est:.2f} USD y un día de gasto fuerte cuesta "
                       f"≈ {necesario:.2f} USD, así que puede no alcanzar para mañana. Si decides recargar: "
                       "console.anthropic.com → Billing, y luego escríbeme el nuevo monto, por ejemplo «saldo 30».")


def reporte_consumo_si_toca() -> None:
    """Domingo 20:00: resumen semanal del gasto en IA."""
    from . import telegram
    ahora = estado.ahora()
    control = estado.cargar("control", {})
    semana = ahora.strftime("%G-%V")
    if ahora.weekday() == 6 and ahora.hour >= 20 and control.get("reporte_consumo") != semana:
        control["reporte_consumo"] = semana
        estado.guardar("control", control)
        telegram.aviso(resumen_consumo(7))
        try:
            from . import metricas
            metricas.recolectar()
            telegram.aviso(metricas.reporte())
            cambio = metricas.ajustar_horarios()
            if cambio:
                telegram.aviso(cambio)
        except Exception as e:
            telegram.aviso(f"📈 Reporte de Instagram pendiente: {_explicar_permiso(e)}")
        try:
            from . import contexto
            if contexto.actualizar():
                print("[Contexto] CONTEXTO.md actualizado")
        except Exception as e:
            print(f"[Contexto] {e}")


def contexto_mensual_si_toca() -> None:
    """El día 1 de cada mes (después de las 9:00) manda a Telegram una copia de CONTEXTO.md."""
    ahora = estado.ahora()
    control = estado.cargar("control", {})
    mes = ahora.strftime("%Y-%m")
    if ahora.day == 1 and ahora.hour >= 9 and control.get("contexto_mes") != mes:
        control["contexto_mes"] = mes
        estado.guardar("control", control)
        try:
            from . import contexto
            contexto.actualizar()
            contexto.enviar_copia()
        except Exception as e:
            print(f"[Contexto] no pude mandar la copia: {e}")


def _explicar_permiso(e: Exception) -> str:
    t = str(e)
    if "permission" in t.lower() or "(#10)" in t or "(#200)" in t:
        return "falta el permiso de estadísticas (instagram_manage_insights) en el token de Meta."
    return _corto(e)


def metricas_si_toca() -> None:
    """Una vez al día, después de las 7:00, mide las publicaciones de más de 24 horas."""
    ahora = estado.ahora()
    control = estado.cargar("control", {})
    hoy = ahora.date().isoformat()
    if ahora.hour < 7 or control.get("metricas") == hoy:
        return
    control["metricas"] = hoy
    estado.guardar("control", control)
    try:
        from . import metricas
        print(f"[Métricas] {metricas.recolectar()} mediciones")
    except Exception as e:
        print(f"[Métricas] {e}")


def ciclo() -> None:
    """Un turno del bot (cada ~15 min). Entre 6:30 y 22:30 vigila el DOF cada 20 min y los demás sitios
    oficiales cada 3 h; prepara el respaldo si toca; luego escucha Telegram."""
    from datetime import datetime
    from . import telegram
    ahora = estado.ahora()
    control = estado.cargar("control", {})

    for pid in estado.limpiar_pendientes():
        telegram.aviso(f"⌛ El borrador {pid} lleva {config.HORAS_VIGENCIA_BORRADOR} h sin aprobarse y no se publicó. "
                      "Si aún lo quieres, toca «Publicar» en su ficha: sigue disponible 7 días.")

    def minutos_desde(clave: str) -> float:
        try:
            return (ahora - datetime.fromisoformat(control[clave])).total_seconds() / 60
        except Exception:
            return 1e9

    en_horario = (6, 30) <= (ahora.hour, ahora.minute) <= (22, 30)
    # Revisión de novedades solo a las horas fijadas (por defecto 8:00 y 16:00), una vez cada una
    hoy = ahora.date().isoformat()
    hechas = control.get("revisiones", {}).get(hoy, [])
    pendiente = [] if config.DRIVE_CARPETA else \
        [h for h in config.HORAS_REVISION if h not in hechas and (ahora.hour, ahora.minute) >= _hhmm(h)]
    if pendiente:
        control["revisiones"] = {hoy: hechas + pendiente}
        control["dof_revisado"] = control["web_revisado"] = ahora.isoformat(timespec="minutes")
        estado.guardar("control", control)
        try:
            if generar(incluir_web=True):
                _guardar_en_repo()
        except Exception as e:
            telegram.aviso(f"❌ Falló la revisión de novedades: {_corto(e)}")
    if config.USAR_LOTES:
        from . import lote
        lote.recoger()
        if ahora.hour >= 21:
            lote.encargar()
    if en_horario:
        try:
            importar_externas()
        except Exception as e:
            telegram.aviso(f"⚠️ No pude importar una pieza externa: {_corto(e)}")
        if config.DRIVE_CARPETA:
            try:
                noticias_drive()
            except Exception as e:
                print(f"[Drive] {e}")
        metricas_si_toca()
        contexto_mensual_si_toca()
        reporte_consumo_si_toca()
        aviso_saldo_si_toca()
        respaldo_si_toca()
        try:
            historia_si_toca()
        except Exception as e:
            telegram.aviso(f"⚠️ Falló la historia del día: {e}")
        _guardar_en_repo()
    revisar()


def _guardar_en_repo() -> None:
    """En GitHub Actions, sube de inmediato imágenes y estado para que Instagram pueda leerlos."""
    import os
    import subprocess
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    r = subprocess.run(["bash", "bot/guardar.sh", f"Borrador {estado.ahora().strftime('%F %H%M')}"],
                       cwd=config.RAIZ, capture_output=True, text=True)
    print(f"[git] {r.stdout.strip()} {r.stderr.strip()}")


def refrescar_token() -> None:
    from . import instagram
    print(instagram.refrescar_token())


def chat_id() -> None:
    r = requests.get(f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/getUpdates", timeout=30).json()
    ids = {u["message"]["chat"]["id"] for u in r.get("result", []) if "message" in u}
    print("Chats que le han escrito al bot:", ids or "ninguno (mándale un mensaje y repite)")


def demo() -> None:
    from . import render
    for archivo in sorted((config.RAIZ / "muestras").glob("*.json")):
        pub = json.loads(archivo.read_text(encoding="utf-8"))
        rutas = render.renderizar(pub, config.RAIZ / "muestras" / pub["id"])
        print(f"{archivo.name}: {len(rutas)} imágenes en muestras/{pub['id']}/")


if __name__ == "__main__":
    comandos = {"generar": generar, "revisar": revisar, "ciclo": ciclo, "refrescar_token": refrescar_token,
                "chat_id": chat_id, "demo": demo, "facebook_anteriores": facebook_anteriores, "sin_comentarios": sin_comentarios, "probar_facebook": probar_facebook, "probar_videos": probar_videos, "probar_tiktok": probar_tiktok,
                "comentarios_videos": comentarios_videos, "probar_metricas": probar_metricas, "probar_drive": probar_drive, "actualizar_contexto": lambda: (__import__("bot.contexto", fromlist=["x"]).actualizar(), __import__("bot.contexto", fromlist=["x"]).enviar_copia()), "muestra_voz": lambda: __import__("bot.voz", fromlist=["x"]).muestra_voz(), "respaldo_hoy": lambda: respaldo_ahora(), "historia_emprendimiento": lambda: preparar_historia(
                    "Tema para quien empieza un negocio o emprendimiento: primeros pasos ante el SAT (alta en el RFC, "
                    "régimen, e.firma, primeras facturas u obligaciones del primer mes). No uses aguinaldo."), "diagnostico_tokens": diagnostico_tokens, "fuentes_pendientes": fuentes_pendientes,
                "noticias_drive": noticias_drive, "importar_externas": importar_externas, "probar_voz": probar_voz, "diagnostico_telegram": diagnostico_telegram, "rehacer_sin_voz": rehacer_sin_voz, "muestras_voz": muestras_voz, "enviar_historias": enviar_historias,
                "diagnostico_meta": diagnostico_meta}
    if len(sys.argv) < 2 or sys.argv[1] not in comandos:
        print(__doc__)
        sys.exit(1)
    comandos[sys.argv[1]]()
