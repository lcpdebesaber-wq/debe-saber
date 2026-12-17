"""Horarios de publicación. Arrancan con valores de referencia y se ajustan solos cada domingo con el alcance real
de cada publicación (ver metricas.py). Lo aprobado en Telegram se publica en el siguiente horario libre."""
from __future__ import annotations

from datetime import datetime, timedelta

from . import estado

# Referencia inicial (hora de Ciudad de México): estudiantes y trabajadores a la hora de comida y en la noche;
# fines de semana a media mañana.
INICIAL = {"laboral": ["13:00", "19:00"], "sabado": ["11:00"], "domingo": ["12:00"]}
# Horas que el ajuste automático puede probar
CANDIDATAS = {"laboral": ["08:00", "10:00", "12:00", "13:00", "15:00", "17:00", "19:00", "20:00", "21:00"],
              "sabado": ["09:00", "10:00", "11:00", "12:00", "13:00", "17:00", "19:00", "20:00"],
              "domingo": ["09:00", "10:00", "11:00", "12:00", "13:00", "17:00", "19:00", "20:00"]}

# Reparto en el día (Beto, 17 dic 2026: «se están encimando las publicaciones… si las dejo para que propongas la hora
# no quiero que se sumen todas a la misma hora, distribuye en el día»). Antes solo había 09:00 (educativo) y 13:00, así
# que toda noticia caía a las 13:00 o se iba al día siguiente. Ahora: estas horas, más las medidas por el ajuste
# automático, separadas al menos SEPARACION entre sí. «⚡ Publicar ahora» y las horas que Beto pide no se tocan.
REPARTO = {"laboral": ["09:00", "11:00", "13:00", "15:00", "17:00", "19:00", "21:00"],
           "sabado": ["11:00", "13:00", "15:00", "17:00", "19:00"],
           "domingo": ["12:00", "14:00", "16:00", "18:00", "20:00"]}
SEPARACION = timedelta(minutes=110)  # casi dos horas entre publicaciones del mismo día


def grupo(dt: datetime) -> str:
    return "sabado" if dt.weekday() == 5 else "domingo" if dt.weekday() == 6 else "laboral"


def actuales() -> dict:
    h = estado.cargar("horarios", {})
    return {g: h.get(g) or INICIAL[g] for g in INICIAL}


def _ocupados() -> set[str]:
    return {d.get("programado_para") for d in estado.pendientes().values() if d.get("estado") == "programado"}


def _horas_dia(base: datetime) -> list[str]:
    return sorted(set(actuales()[grupo(base)]) | set(REPARTO[grupo(base)]))


def _tomados(excluir: str | None = None) -> list[datetime]:
    """Horas ya usadas: lo programado (menos `excluir`) y lo publicado en las últimas 24 h."""
    ahora = estado.ahora()
    t = []
    for k, d in estado.pendientes().items():
        if k == excluir:
            continue
        cuando = d.get("programado_para") if d.get("estado") == "programado" else \
            d.get("publicado_en") if d.get("estado") == "publicado" else None
        if cuando:
            try:
                dt = datetime.fromisoformat(cuando)
            except ValueError:
                continue
            if dt >= ahora - timedelta(hours=24):
                t.append(dt)
    return t


def _separado(cand: datetime, tomados: list[datetime]) -> bool:
    return all(abs(cand - t) >= SEPARACION for t in tomados)


def siguiente_hueco(desde: datetime | None = None, respetar_educativo: bool = False,
                    excluir: str | None = None, tomados: list[datetime] | None = None) -> datetime:
    """Primer horario del reparto (al menos 5 minutos en el futuro) separado de todo lo programado o recién publicado.
    Con respetar_educativo=True (noticias y demás) el horario apartado del educativo de cada día cuenta como tomado."""
    ahora = desde or estado.ahora()
    tomados = list(_tomados(excluir) if tomados is None else tomados)
    for dias in range(0, 15):
        dia = (ahora + timedelta(days=dias)).date()
        base = datetime.combine(dia, datetime.min.time(), tzinfo=ahora.tzinfo)
        apartado = _hora_educativo(dia) if respetar_educativo and not _educativo_resuelto(dia.isoformat()) else None
        ocupados_dia = list(tomados)
        if apartado:
            h, m = map(int, apartado.split(":"))
            ocupados_dia.append(base.replace(hour=h, minute=m))
        for hhmm in _horas_dia(base):
            h, m = map(int, hhmm.split(":"))
            cand = base.replace(hour=h, minute=m)
            if cand >= ahora + timedelta(minutes=5) and _separado(cand, ocupados_dia):
                return cand
    return ahora + timedelta(minutes=10)


def _hora_educativo(dia) -> str:
    """Horario apartado cada día para el carrusel educativo: el primero del día."""
    base = datetime.combine(dia, datetime.min.time())
    return sorted(actuales()[grupo(base)])[0]


def _educativo_resuelto(dia_iso: str) -> bool:
    """True si el educativo de ese día ya salió o ya tiene horario: su espacio deja de estar apartado."""
    for d in estado.pendientes().values():
        pub = d.get("publicacion") or {}
        if pub.get("fecha_plan") == dia_iso and d.get("estado") in ("programado", "publicado"):
            return True
    return False


def hueco_para(pub: dict) -> datetime:
    """Horario al aprobar. El educativo del día va primero a su horario apartado (o al siguiente libre del mismo
    día); las noticias y demás piezas nunca usan el horario apartado de un día cuyo educativo sigue pendiente."""
    ahora = estado.ahora()
    fp = pub.get("fecha_plan")
    if fp and fp == ahora.date().isoformat():
        tomados = _tomados()
        base = datetime.combine(ahora.date(), datetime.min.time(), tzinfo=ahora.tzinfo)
        for hhmm in sorted(actuales()[grupo(base)]) + _horas_dia(base):
            h, m = map(int, hhmm.split(":"))
            cand = base.replace(hour=h, minute=m)
            if cand >= ahora + timedelta(minutes=5) and _separado(cand, tomados):
                return cand
        # ya pasaron los horarios de hoy: sale hoy mismo, para no recorrer el plan al día siguiente
        return ahora + timedelta(minutes=10)
    if fp:  # educativo de otro día (aprobado tarde): siguiente libre, sin quitarle su horario al de hoy
        return siguiente_hueco(respetar_educativo=True)
    return siguiente_hueco(respetar_educativo=True)


def texto(dt: datetime) -> str:
    hoy = estado.ahora().date()
    dia = "hoy" if dt.date() == hoy else "mañana" if dt.date() == hoy + timedelta(days=1) else \
        ["el lunes", "el martes", "el miércoles", "el jueves", "el viernes", "el sábado", "el domingo"][dt.weekday()]
    return f"{dia} a las {dt.strftime('%H:%M')}"


def redistribuir() -> list[tuple[str, str, datetime]]:
    """Separa lo programado que quedó encimado (menos de SEPARACION entre sí). No mueve lo que Beto fijó (hora pedida
    por mensaje, pieza externa con hora elegida) ni los educativos. Devuelve [(pid, título, nueva hora)]."""
    ahora = estado.ahora()
    pend = estado.pendientes()
    fijos, movibles = [], []
    for k, d in pend.items():
        if d.get("estado") != "programado" or not d.get("programado_para"):
            continue
        pub = d.get("publicacion") or {}
        dt = datetime.fromisoformat(d["programado_para"])
        fijo = d.get("hora_fija") or pub.get("fecha_plan") or pub.get("programar_para") or dt < ahora + timedelta(minutes=5)
        (fijos if fijo else movibles).append((dt, k))
    tomados = [dt for dt, _ in fijos]
    for k, d in pend.items():
        if d.get("estado") == "publicado" and d.get("publicado_en"):
            dt = datetime.fromisoformat(d["publicado_en"])
            if dt >= ahora - timedelta(hours=24):
                tomados.append(dt)
    cambios = []
    for dt, k in sorted(movibles):
        if _separado(dt, tomados):
            tomados.append(dt)
            continue
        inicio_dia = dt.replace(hour=0, minute=0)  # se reparte dentro de su propio día, sin adelantarla a hoy
        nuevo = siguiente_hueco(desde=max(ahora, inicio_dia), respetar_educativo=True, tomados=tomados)
        tomados.append(nuevo)
        estado.actualizar_pendiente(k, programado_para=nuevo.isoformat(timespec="minutes"))
        cambios.append((k, (pend[k].get("publicacion") or {}).get("titulo_interno") or k, nuevo))
    return cambios
