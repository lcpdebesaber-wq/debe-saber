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


def grupo(dt: datetime) -> str:
    return "sabado" if dt.weekday() == 5 else "domingo" if dt.weekday() == 6 else "laboral"


def actuales() -> dict:
    h = estado.cargar("horarios", {})
    return {g: h.get(g) or INICIAL[g] for g in INICIAL}


def _ocupados() -> set[str]:
    return {d.get("programado_para") for d in estado.pendientes().values() if d.get("estado") == "programado"}


def siguiente_hueco(desde: datetime | None = None, respetar_educativo: bool = False) -> datetime:
    """Próximo horario libre (al menos 5 minutos en el futuro), saltando los ya ocupados.
    Con respetar_educativo=True (noticias y demás) se salta el horario apartado del educativo de cada día."""
    ahora = desde or estado.ahora()
    ocupados = _ocupados()
    hs = actuales()
    for dias in range(0, 15):
        dia = (ahora + timedelta(days=dias)).date()
        base = datetime.combine(dia, datetime.min.time(), tzinfo=ahora.tzinfo)
        apartado = _hora_educativo(dia) if respetar_educativo and not _educativo_resuelto(dia.isoformat()) else None
        horas = sorted(hs[grupo(base)])
        if apartado and len(horas) == 1:  # día con un solo horario (fin de semana): la noticia sale a la hora siguiente
            despues = [c for c in CANDIDATAS[grupo(base)] if c > apartado]
            horas = horas + despues[:1]
        for hhmm in horas:
            if hhmm == apartado:
                continue
            h, m = map(int, hhmm.split(":"))
            cand = base.replace(hour=h, minute=m)
            if cand >= ahora + timedelta(minutes=5) and cand.isoformat(timespec="minutes") not in ocupados:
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
        ocupados = _ocupados()
        base = datetime.combine(ahora.date(), datetime.min.time(), tzinfo=ahora.tzinfo)
        for hhmm in sorted(actuales()[grupo(base)]):
            h, m = map(int, hhmm.split(":"))
            cand = base.replace(hour=h, minute=m)
            if cand >= ahora + timedelta(minutes=5) and cand.isoformat(timespec="minutes") not in ocupados:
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
