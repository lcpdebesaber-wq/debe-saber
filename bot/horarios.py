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
# Beto (17 dic, 13:12): «los borradores que apruebe se deben publicar el mismo día, tú distribuyes horarios, no se
# mandan a otro día». Si ya no cabe con SEPARACION, se reparte el resto del día lo más separado posible hasta FIN_DIA.
FIN_DIA = (22, 15)
ENCIMADO = timedelta(minutes=30)  # el reacomodo automático solo separa lo que sale a menos de esto (evita vaivenes)


def grupo(dt: datetime) -> str:
    return "sabado" if dt.weekday() == 5 else "domingo" if dt.weekday() == 6 else "laboral"


def actuales() -> dict:
    h = estado.cargar("horarios", {})
    return {g: h.get(g) or INICIAL[g] for g in INICIAL}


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


def _mas_separado_hoy(dia_base: datetime, tomados: list[datetime], desde: datetime) -> datetime:
    """Hora del día (de `desde` a FIN_DIA, cada 5 min) que queda más lejos de lo ya tomado; si empata, la más temprana.
    Si ya no queda ventana, a los 10 minutos: lo aprobado sale el mismo día."""
    fin = dia_base.replace(hour=FIN_DIA[0], minute=FIN_DIA[1])
    ultimo = dia_base.replace(hour=23, minute=59)  # nunca otro día (AG02: a las 23:52 caía en el día siguiente)
    cand = desde + timedelta(minutes=(5 - desde.minute % 5) % 5)
    cand = cand.replace(second=0, microsecond=0)
    if cand > fin:
        return min(desde + timedelta(minutes=5), ultimo)
    del_dia = [t for t in tomados if t.date() == dia_base.date()]
    if not del_dia:
        return cand
    mejor, dist_mejor = cand, timedelta(-1)
    while cand <= fin:
        d = min(abs(cand - t) for t in del_dia)
        if d > dist_mejor:
            mejor, dist_mejor = cand, d
        cand += timedelta(minutes=5)
    return mejor


def hueco_en_el_dia(dia: datetime, tomados: list[datetime], respetar_educativo: bool = True,
                    despues_de: datetime | None = None) -> datetime:
    """Horario para una pieza en `dia`, SIEMPRE dentro de ese día: primero un horario del reparto separado de todo
    (después de `despues_de` si se da, luego antes); si no cabe, el punto más separado del resto del día."""
    ahora = estado.ahora()
    base = dia.replace(hour=0, minute=0, second=0, microsecond=0)
    minimo = min(ahora + timedelta(minutes=5), base.replace(hour=23, minute=59))
    ocupados = list(tomados)
    if respetar_educativo and not _educativo_resuelto(base.date().isoformat()):
        h, m = map(int, _hora_educativo(base.date()).split(":"))
        ocupados.append(base.replace(hour=h, minute=m))
    horas = [base.replace(hour=int(x[:2]), minute=int(x[3:])) for x in _horas_dia(base)]
    if despues_de:
        orden = sorted(c for c in horas if c >= despues_de) + sorted((c for c in horas if c < despues_de), reverse=True)
    else:
        orden = sorted(horas)
    for cand in orden:
        if cand >= minimo and _separado(cand, ocupados):
            return cand
    return _mas_separado_hoy(base, ocupados, max(minimo, base))


def hueco_para(pub: dict) -> datetime:
    """Horario al aprobar: hoy mismo, repartido. El educativo del día va primero a su horario apartado si sigue libre;
    las noticias y demás no usan el horario apartado de un educativo pendiente."""
    ahora = estado.ahora()
    tomados = _tomados()
    fp = pub.get("fecha_plan")
    if fp and fp == ahora.date().isoformat():
        base = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
        for hhmm in sorted(actuales()[grupo(base)]):
            h, m = map(int, hhmm.split(":"))
            cand = base.replace(hour=h, minute=m)
            if cand >= ahora + timedelta(minutes=5) and _separado(cand, tomados):
                return cand
        return hueco_en_el_dia(ahora, tomados, respetar_educativo=False)
    return hueco_en_el_dia(ahora, tomados, respetar_educativo=True)

def texto(dt: datetime) -> str:
    hoy = estado.ahora().date()
    dia = "hoy" if dt.date() == hoy else "mañana" if dt.date() == hoy + timedelta(days=1) else \
        ["el lunes", "el martes", "el miércoles", "el jueves", "el viernes", "el sábado", "el domingo"][dt.weekday()]
    return f"{dia} a las {dt.strftime('%H:%M')}"



def _fecha(txt: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(txt) if txt else None
    except ValueError:
        return None



def redistribuir() -> list[tuple[str, str, datetime]]:
    """Cada ronda: (1) lo programado para un día posterior al de su aprobación (regla anterior al 17 dic) se trae a hoy;
    (2) lo encimado (menos de SEPARACION) se separa dentro de su mismo día, nunca a otro. No mueve lo que Beto fijó
    (hora pedida por mensaje, pieza externa con hora elegida), los educativos ni lo que ya estaba bien separado.
    Devuelve [(pid, título, nueva hora)]."""
    ahora = estado.ahora()
    pend = estado.pendientes()
    tomados, movibles = [], []
    for k, d in pend.items():
        if d.get("estado") == "publicado":
            dt = _fecha(d.get("publicado_en"))
            if dt and dt >= ahora - timedelta(hours=24):
                tomados.append(dt)
            continue
        if d.get("estado") != "programado":
            continue
        dt = _fecha(d.get("programado_para"))
        if not dt:
            continue
        pub = d.get("publicacion") or {}
        fijo = d.get("hora_fija") or pub.get("fecha_plan") or pub.get("programar_para") or dt < ahora + timedelta(minutes=5)
        if fijo:
            tomados.append(dt)
            continue
        aprobado = _fecha(d.get("aprobado_en")) or _fecha(d.get("creado")) or ahora
        tarde = dt.date() > max(aprobado.date(), ahora.date())  # quedó para después del día en que se aprobó
        movibles.append((dt, k, tarde))
    cambios = []

    actuales_k = {k: dt for dt, k, _ in movibles}  # hora vigente de cada pieza movible

    def distancia(x, k):
        otros = tomados + [t for j, t in actuales_k.items() if j != k]
        del_dia = [t for t in otros if t.date() == x.date()]
        return min((abs(x - t) for t in del_dia), default=timedelta(days=1))

    def mover(k, nuevo, actual):
        # Solo se mueve si de verdad cambia y queda mejor separada de TODAS las demás (AG02: evitaba vaivenes,
        # intercambios de hora entre piezas y avisos cada ronda)
        if nuevo == actual or (nuevo.date() == actual.date() and distancia(nuevo, k) <= distancia(actual, k)):
            tomados.append(actual)
            return
        actuales_k[k] = nuevo
        tomados.append(nuevo)
        estado.actualizar_pendiente(k, programado_para=nuevo.isoformat(timespec="minutes"))
        cambios.append((k, (pend[k].get("publicacion") or {}).get("titulo_interno") or k, nuevo))

    a_tiempo = [(dt, k) for dt, k, tarde in movibles if not tarde]
    def lejos(dt, otros):
        return all(abs(dt - t) >= ENCIMADO for t in otros)

    # Paso 1: las que no chocan con nada se quedan donde están
    encimadas = []
    for dt, k in sorted(a_tiempo):
        otros = tomados + [x for x, j in a_tiempo if j != k]
        if lejos(dt, otros):
            tomados.append(dt)
        else:
            encimadas.append((dt, k))
    # Paso 2: la primera de cada grupo encimado conserva su hora; las demás se reparten en su mismo día
    for dt, k in encimadas:
        if lejos(dt, tomados):
            tomados.append(dt)
        else:
            mover(k, hueco_en_el_dia(dt, tomados, despues_de=dt), dt)
    # Paso 3: las que quedaron para otro día se traen a hoy, repartidas
    for dt, k, tarde in sorted(movibles):
        if tarde:
            mover(k, hueco_en_el_dia(ahora, tomados), dt)
    return cambios
