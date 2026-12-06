"""Recolección de novedades desde fuentes oficiales.

1) DOF: se consulta el servicio oficial de datos abiertos (SIDOF) por fecha. No se rastrean las
   páginas nota_detalle.php del DOF porque su robots.txt lo prohíbe; el texto se pide al servicio.
2) Otras dependencias (SAT, IMSS, Infonavit, Prodecon, SCJN…): Claude busca con su herramienta
   de búsqueda restringida a dominios oficiales (ver editor.buscar_novedades_oficiales).
"""
from __future__ import annotations

import html
import re
import unicodedata
from datetime import date, timedelta

import requests

from . import config

UA = {"User-Agent": "DebeSaberBot/1.0 (resumen informativo; contacto en el perfil de Instagram)"}


def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto or "")
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return t.upper()


def _get_json(ruta: str, timeout: int = 40):
    ultimo_error = None
    for base in config.SIDOF_BASES:
        try:
            r = requests.get(f"{base}{ruta}", headers=UA, timeout=timeout)
            if r.status_code == 200 and r.text.strip():
                return r.json()
            ultimo_error = f"HTTP {r.status_code}"
        except Exception as e:  # red caída, JSON inválido, etc.
            ultimo_error = str(e)
    print(f"[DOF] No se pudo consultar {ruta}: {ultimo_error}")
    return None


def _es_relevante(nota: dict) -> bool:
    org = _norm(" ".join(str(nota.get(k, "")) for k in ("nombreCodOrgaUno", "nombreCodOrgaDos", "codOrgaDos")))
    titulo = _norm(nota.get("titulo", ""))
    if any(dep in org for dep in config.DEPENDENCIAS_DOF):
        # De estas dependencias descartamos ruido típico (licitaciones, convocatorias, edictos)
        return not any(r in titulo for r in ("LICITACION", "CONVOCATORIA", "EDICTO", "AVISO DE DESLINDE"))
    return any(k in titulo for k in config.PALABRAS_CLAVE_DOF)


def notas_dof(dia: date) -> list[dict]:
    datos = _get_json(f"/notas/{dia.strftime('%d-%m-%Y')}")
    if not datos:
        return []
    notas = []
    for clave in ("NotasMatutinas", "NotasVespertinas", "NotasExtraordinarias"):
        notas += datos.get(clave) or []
    salida = []
    for n in notas:
        if not n.get("titulo") or not _es_relevante(n):
            continue
        cod = str(n.get("codNota"))
        titulo_n = _norm(n["titulo"])
        salida.append({
            "rutinaria": any(r in titulo_n for r in config.RUTINARIAS_DOF),
            "id": f"dof-{cod}",
            "origen": "DOF",
            "codigo": cod,
            "titulo": n["titulo"].strip(),
            "organismo": (n.get("nombreCodOrgaDos") or n.get("codOrgaDos") or n.get("nombreCodOrgaUno") or "").strip(),
            "fecha": dia.strftime("%d/%m/%Y"),
            "url": f"https://www.dof.gob.mx/nota_detalle.php?codigo={cod}&fecha={dia.strftime('%d/%m/%Y')}",
        })
    return salida


def notas_dof_recientes() -> list[dict]:
    """Ayer (por la edición vespertina/extraordinaria) y hoy."""
    hoy = date.today()
    vistos, salida = set(), []
    for d in (hoy - timedelta(days=1), hoy):
        for n in notas_dof(d):
            if n["id"] not in vistos:
                vistos.add(n["id"])
                salida.append(n)
    return salida


def archivar_dof(notas: list[dict], dias: int = 120) -> None:
    """Guarda en estado/dof_fiscal.json las notas fiscales del DOF (datos públicos, sin IA ni costo).
    Las lee el vigía de vigencia de los manuales (AG12) para no revisar el DOF día por día.
    La primera vez recupera los 40 días anteriores. Conserva los últimos `dias` días."""
    from . import estado
    arch = estado.cargar("dof_fiscal", {})
    if not arch:
        hoy = date.today()
        for k in range(40, 1, -1):
            for n in notas_dof(hoy - timedelta(days=k)):
                arch[n["id"]] = n
    for n in notas:
        arch[n["id"]] = n
    limite = date.today() - timedelta(days=dias)
    def fecha(n):
        d, m, a = n["fecha"].split("/")
        return date(int(a), int(m), int(d))
    arch = {k: v for k, v in arch.items() if fecha(v) >= limite}
    estado.guardar("dof_fiscal", dict(sorted(arch.items(), key=lambda kv: fecha(kv[1]))))


def _texto_plano(valor: str) -> str:
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", valor)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = html.unescape(t)
    return re.sub(r"\s+", " ", t).strip()


def texto_nota_dof(codigo: str, max_chars: int = 60000) -> str:
    """Texto íntegro de la nota según el servicio SIDOF (o cadena vacía si no está disponible)."""
    datos = _get_json(f"/notas/nota/{codigo}", timeout=120)
    if not datos:
        return ""
    contenido = (datos.get("Nota") or {}).get("cadenaContenido") if isinstance(datos, dict) else None
    if isinstance(contenido, str) and contenido.strip():
        return _texto_plano(contenido)[:max_chars]
    # Respaldo: si el servicio cambia de forma, tomamos el texto más largo disponible.
    candidatos = []

    def recorrer(x):
        if isinstance(x, dict):
            for v in x.values():
                recorrer(v)
        elif isinstance(x, list):
            for v in x:
                recorrer(v)
        elif isinstance(x, str) and len(x) > 200:
            candidatos.append(x)

    recorrer(datos)
    if not candidatos:
        return ""
    return _texto_plano(max(candidatos, key=len))[:max_chars]
