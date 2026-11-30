"""Estadísticas de Instagram (permiso instagram_manage_insights) y ajuste automático de horarios.

- Una vez al día se mide cada publicación de más de 24 horas (y se vuelve a medir a los 7 días).
- Cada domingo se manda un reporte y se ajustan los horarios por el alcance real, sin preguntar.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from . import config, estado, horarios, instagram

METRICAS = "reach,saved,shares,views,total_interactions"


def _token() -> str | None:
    """Token para estadísticas. Con el token de usuario (60 días) se obtiene una vez el de la Página, que no caduca,
    y se guarda cifrado; así las estadísticas siguen funcionando aunque el de usuario venza."""
    import base64, hashlib, json
    from cryptography.fernet import Fernet, InvalidToken
    if not config.IG_INSIGHTS_TOKEN:
        return None
    llave = Fernet(base64.urlsafe_b64encode(hashlib.sha256(("insights|" + config.IG_ACCESS_TOKEN).encode()).digest()))
    guardado = estado.cargar("insights", {})
    if guardado.get("origen") == hashlib.sha256(config.IG_INSIGHTS_TOKEN.encode()).hexdigest()[:16]:
        try:
            return llave.decrypt(guardado["token"].encode()).decode()
        except (InvalidToken, KeyError):
            pass
    token = config.IG_INSIGHTS_TOKEN
    if config.FB_PAGE_ID:
        try:
            token = instagram._get(config.FB_PAGE_ID, {"fields": "access_token"}, config.IG_INSIGHTS_TOKEN)["access_token"]
        except Exception as e:
            print(f"[Métricas] no pude obtener el token de la Página, uso el de usuario: {e}")
    estado.guardar("insights", {"origen": hashlib.sha256(config.IG_INSIGHTS_TOKEN.encode()).hexdigest()[:16],
                                "token": llave.encrypt(token.encode()).decode()})
    return token


def _valor(item: dict) -> int:
    if "total_value" in item:
        return int(item["total_value"].get("value") or 0)
    vals = item.get("values") or [{}]
    v = vals[0].get("value", 0)
    return int(v) if isinstance(v, (int, float)) else 0


def medir(media_id: str) -> dict:
    try:
        res = instagram._get(f"{media_id}/insights", {"metric": METRICAS}, _token())
    except RuntimeError as e:
        if "permission" in str(e).lower() or "(#10)" in str(e):
            raise
        res = instagram._get(f"{media_id}/insights", {"metric": "reach,saved,shares"}, _token())
    return {d["name"]: _valor(d) for d in res.get("data", [])}


def recolectar() -> int:
    """Mide publicaciones de 1 a 30 días. Devuelve cuántas midió."""
    datos = estado.cargar("metricas", {})
    ahora = estado.ahora()
    n = 0
    for p in estado.historial()["publicados"]:
        fecha = datetime.fromisoformat(p["fecha"])
        edad = ahora - fecha
        if edad < timedelta(hours=24) or edad > timedelta(days=30):
            continue
        for clave, mid in (("carrusel", p.get("ig_media_id")), ("reel", p.get("ig_reel_id"))):
            if not mid:
                continue
            reg = datos.get(mid, {})
            ultima = datetime.fromisoformat(reg["medido"]) if reg.get("medido") else None
            if ultima and (edad < timedelta(days=7) or ultima - fecha >= timedelta(days=7)):
                continue  # ya medido a las 24 h y aún no toca la medición de 7 días (o ya se hizo)
            datos[mid] = {**medir(mid), "pub": p["id"], "formato": clave, "fecha": p["fecha"],
                          "titulo": p.get("titulo"), "medido": ahora.isoformat(timespec="minutes")}
            n += 1
    estado.guardar("metricas", datos)
    try:
        cuenta = instagram._get(config.IG_USER_ID, {"fields": "followers_count"}, _token())
        seg = estado.cargar("seguidores", {})
        seg[ahora.date().isoformat()] = cuenta.get("followers_count")
        estado.guardar("seguidores", dict(sorted(seg.items())[-120:]))
    except Exception as e:
        print(f"[Métricas] seguidores: {e}")
    return n


def _por_publicacion() -> list[dict]:
    """Alcance total (carrusel + reel) por publicación, con su grupo de día y hora."""
    suma: dict[str, dict] = {}
    for reg in estado.cargar("metricas", {}).values():
        f = datetime.fromisoformat(reg["fecha"])
        s = suma.setdefault(reg["pub"], {"pub": reg["pub"], "titulo": reg.get("titulo"), "fecha": f,
                                         "grupo": horarios.grupo(f), "hora": f"{f.hour:02d}:00",
                                         "alcance": 0, "guardados": 0, "compartidos": 0})
        s["alcance"] += reg.get("reach", 0)
        s["guardados"] += reg.get("saved", 0)
        s["compartidos"] += reg.get("shares", 0)
    return list(suma.values())


def ajustar_horarios() -> str | None:
    """Elige las horas con mejor alcance; cada tres semanas prueba una hora nueva para seguir aprendiendo."""
    pubs = _por_publicacion()
    actuales = horarios.actuales()
    nuevos = dict(actuales)
    semana = estado.ahora().isocalendar()[1]
    for g, lugares in horarios.INICIAL.items():
        muestras = [p for p in pubs if p["grupo"] == g]
        if len(muestras) < 4:
            continue
        por_hora = defaultdict(list)
        for p in muestras:
            por_hora[p["hora"]].append(p["alcance"])
        conocidas = sorted((h for h, v in por_hora.items() if len(v) >= 2),
                           key=lambda h: -sum(por_hora[h]) / len(por_hora[h]))
        if not conocidas:
            continue
        elegidas = conocidas[:len(lugares)]
        sin_probar = [h for h in horarios.CANDIDATAS[g] if len(por_hora.get(h, [])) < 2 and h not in elegidas]
        if sin_probar and semana % 3 == 0:
            elegidas = (elegidas[:-1] if len(elegidas) >= len(lugares) else elegidas) + [sin_probar[0]]
        while len(elegidas) < len(lugares):
            elegidas.append(next(h for h in actuales[g] + horarios.CANDIDATAS[g] if h not in elegidas))
        nuevos[g] = sorted(elegidas)
    if nuevos == actuales:
        return None
    estado.guardar("horarios", nuevos)
    nombres = {"laboral": "Lunes a viernes", "sabado": "Sábado", "domingo": "Domingo"}
    return "🕒 Ajusté los horarios de publicación según el alcance real:\n" + "\n".join(
        f"• {nombres[g]}: {', '.join(nuevos[g])}" + ("" if nuevos[g] == actuales[g] else f" (antes {', '.join(actuales[g])})")
        for g in nuevos)


def reporte() -> str:
    pubs = [p for p in _por_publicacion() if p["fecha"] >= estado.ahora() - timedelta(days=7)]
    seg = estado.cargar("seguidores", {})
    fechas = sorted(seg)
    hace7 = next((seg[f] for f in reversed(fechas) if f <= (estado.ahora() - timedelta(days=7)).date().isoformat()), None)
    l = ["📈 Semana en Instagram"]
    if fechas:
        actual = seg[fechas[-1]]
        l.append(f"• Seguidores: {actual}" + (f" ({actual - hace7:+d} en 7 días)" if hace7 is not None else ""))
    if pubs:
        l.append(f"• Alcance total de {len(pubs)} publicaciones: {sum(p['alcance'] for p in pubs)} · "
                 f"guardados {sum(p['guardados'] for p in pubs)} · compartidos {sum(p['compartidos'] for p in pubs)}")
        for p in sorted(pubs, key=lambda p: -p["alcance"])[:3]:
            l.append(f"  ↑ {p['alcance']} · {p['titulo']} ({p['fecha'].strftime('%a %H:%M')})")
    else:
        l.append("• Aún no hay publicaciones medidas esta semana.")
    hs = horarios.actuales()
    l.append(f"• Horarios: L-V {', '.join(hs['laboral'])} · sáb {', '.join(hs['sabado'])} · dom {', '.join(hs['domingo'])}")
    return "\n".join(l)
