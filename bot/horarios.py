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


def siguiente_hueco(desde: datetime | None = None) -> datetime:
    """Próximo horario libre (al menos 5 minutos en el futuro), saltando los ya ocupados."""
    ahora = desde or estado.ahora()
    ocupados = _ocupados()
    hs = actuales()
    for dias in range(0, 15):
        dia = (ahora + timedelta(days=dias)).date()
        base = datetime.combine(dia, datetime.min.time(), tzinfo=ahora.tzinfo)
        for hhmm in sorted(hs[grupo(base)]):
            h, m = map(int, hhmm.split(":"))
            cand = base.replace(hour=h, minute=m)
            if cand >= ahora + timedelta(minutes=5) and cand.isoformat(timespec="minutes") not in ocupados:
                return cand
    return ahora + timedelta(minutes=10)


def texto(dt: datetime) -> str:
    hoy = estado.ahora().date()
    dia = "hoy" if dt.date() == hoy else "mañana" if dt.date() == hoy + timedelta(days=1) else \
        ["el lunes", "el martes", "el miércoles", "el jueves", "el viernes", "el sábado", "el domingo"][dt.weekday()]
    return f"{dia} a las {dt.strftime('%H:%M')}"
