"""Consultas por lote (Message Batches API, 50 % más baratas).

Cada noche se encarga la historia de mañana y, si la reserva está vacía, un post educativo. Los resultados se
guardan; si al día siguiente hay novedades y el post educativo no se usa, queda en reserva para otro día.
Si el lote falla o no llega a tiempo, el bot hace la consulta normal: la operación nunca se detiene."""
from __future__ import annotations

from datetime import timedelta

from . import config, editor, estado

TIPOS_LOTE = ("en_corto", "caso", "paso", "error", "checklist")  # el calendario y el resumen semanal dependen del día: se hacen en vivo


def _params(pedido: str, herramientas, max_tokens: int) -> dict:
    p = {"model": config.MODELO, "max_tokens": max_tokens,
         "system": [{"type": "text", "text": editor.VOZ}],
         "messages": [{"role": "user", "content": pedido}]}
    if herramientas:
        p["tools"] = herramientas
    return p


def encargar() -> None:
    """Se llama por la noche (21:00 o después). Encarga lo de mañana una sola vez."""
    from . import historia
    control = estado.cargar("control", {})
    manana = estado.ahora().date() + timedelta(days=1)
    if control.get("lote", {}).get("fecha") == manana.isoformat():
        return
    peticiones, meta = [], {}
    if config.HISTORIA_ACTIVA:
        pedido = editor.redactar_vf(historia.usadas(), fecha=manana, solo_pedido=True)
        peticiones.append({"custom_id": "historia", "params": _params(
            pedido, editor._herramientas(busqueda=True, lectura=True, usos=2), 3000)})
    reserva = estado.cargar("reserva_respaldo", [])
    plan = editor.plan_del_dia(manana)
    tipo_manana = editor.tipo_del_dia(manana)
    # Con plan fijo: se encarga el tema de mañana si la reserva no lo tiene ya. Sin plan: regla anterior.
    falta = (not any(p.get("tema") == plan["tema"] for p in reserva)) if plan else not reserva
    if falta and tipo_manana in TIPOS_LOTE + ("mito",):
        pedido, tipo, tema = editor.redactar_respaldo(tipo_manana if plan else
                                                      (tipo_manana if tipo_manana in TIPOS_LOTE else "en_corto"),
                                                      fecha=manana, solo_pedido=True)
        peticiones.append({"custom_id": "respaldo", "params": _params(pedido, editor._herramientas(usos=2), 8000)})
        meta["respaldo"] = {"tipo": tipo, "tema": tema, "fecha": manana.isoformat()}
    control["lote"] = {"fecha": manana.isoformat(), "estado": "sin_pedidos"}
    if peticiones:
        try:
            b = editor.cliente().messages.batches.create(requests=peticiones)
            control["lote"] = {"fecha": manana.isoformat(), "id": b.id, "estado": "enviado", "meta": meta}
            print(f"[Lote] encargado {b.id} con {len(peticiones)} pedidos para {manana}")
        except Exception as e:
            control["lote"] = {"fecha": manana.isoformat(), "estado": "fallido", "error": str(e)[:200]}
            print(f"[Lote] no se pudo encargar: {e}")
    estado.guardar("control", control)


def recoger() -> None:
    """En cada turno: si el lote ya terminó, guarda sus resultados."""
    control = estado.cargar("control", {})
    lote = control.get("lote", {})
    if lote.get("estado") != "enviado":
        return
    try:
        b = editor.cliente().messages.batches.retrieve(lote["id"])
        if b.processing_status != "ended":
            return
        resultados = estado.cargar("lote_resultados", {})
        destino = {}  # qué pasó con cada pedido pagado (eficiencia: medir lotes descartados)
        for r in editor.cliente().messages.batches.results(lote["id"]):
            if r.result.type != "succeeded":
                print(f"[Lote] {r.custom_id}: {r.result.type}")
                destino[r.custom_id] = r.result.type
                continue
            msg = r.result.message
            editor.TAREA = f"{r.custom_id}_lote"
            editor._registrar_consumo(config.MODELO, msg.usage, factor=0.5)
            if msg.stop_reason == "pause_turn":
                destino[r.custom_id] = "descartado_pausa"
                continue  # quedó a medias: se hará en vivo
            texto = "".join(getattr(b2, "text", "") for b2 in msg.content if getattr(b2, "type", "") == "text")
            try:
                obj = editor._json(texto)
                if r.custom_id == "historia":
                    resultados[lote["fecha"]] = {**resultados.get(lote["fecha"], {}), "historia": editor.validar_vf(obj)}
                elif r.custom_id == "respaldo":
                    m = lote["meta"]["respaldo"]
                    pub = editor.completar_respaldo(obj, m["tipo"], m["tema"], m.get("fecha"))
                    reserva = estado.cargar("reserva_respaldo", [])
                    reserva.append(pub)
                    estado.guardar("reserva_respaldo", reserva[-5:])
                destino[r.custom_id] = "guardado"
            except Exception as e:
                print(f"[Lote] {r.custom_id} no sirvió: {e}")
                destino[r.custom_id] = f"descartado: {str(e)[:80]}"
        for viejo in sorted(resultados)[:-7]:
            del resultados[viejo]
        estado.guardar("lote_resultados", resultados)
        lote["estado"] = "recogido"
    except Exception as e:
        print(f"[Lote] no se pudo recoger: {e}")
        return
    control["lote"] = lote
    estado.guardar("control", control)
    try:  # constancia aparte: si falla, el lote ya quedó recogido y no se vuelve a procesar
        hist = estado.cargar("lotes", {})
        hist = hist if isinstance(hist, dict) else {}
        hist[lote["fecha"]] = destino
        estado.guardar("lotes", {k: hist[k] for k in sorted(hist)[-60:]})
    except Exception as e:
        print(f"[Lote] no se pudo guardar la constancia: {e}")


def historia_de_hoy() -> dict | None:
    r = estado.cargar("lote_resultados", {}).get(estado.ahora().date().isoformat(), {})
    h = r.pop("historia", None) if r else None
    if h:
        todo = estado.cargar("lote_resultados", {})
        todo[estado.ahora().date().isoformat()] = r
        estado.guardar("lote_resultados", todo)
    return h


def respaldo_de_reserva(tipo: str | None = None, tema: str | None = None) -> dict | None:
    """Saca de la reserva un respaldo del tipo que toca hoy (los de otro tipo se quedan guardados).
    Con plan fijo (tema dado) solo sirve el de ese tema."""
    reserva = estado.cargar("reserva_respaldo", [])
    usados = set(estado.historial()["temas_usados"])
    reserva = [p for p in reserva if p.get("tema") not in usados]
    for i, pub in enumerate(reserva):
        if (tema is None or pub.get("tema") == tema) and (tipo is None or pub.get("tipo") == tipo):
            pub["fecha_plan"] = estado.ahora().date().isoformat()  # se publica hoy: es el educativo de hoy
            reserva.pop(i)
            estado.guardar("reserva_respaldo", reserva)
            return pub
    estado.guardar("reserva_respaldo", reserva)
    return None
