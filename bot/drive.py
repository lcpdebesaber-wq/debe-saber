"""Noticias desde la carpeta de Google Drive «Noticias fiscales» (compartida con enlace, solo lectura).

Revisar la carpeta no usa IA: solo se lista y se descargan los archivos nuevos. Cada archivo puede traer
varias noticias numeradas (## 1. Título …); cada una se redacta y se publica sola, sin aprobación.
"""
from __future__ import annotations

import hashlib
import html
import io
import re
import zipfile

import requests

from . import config, estado

UA = {"User-Agent": "Mozilla/5.0 (DebeSaberBot)"}
EXTENSIONES = (".md", ".txt", ".pdf", ".docx")


def listar() -> list[dict]:
    """Archivos de la carpeta: [{id, nombre, tipo}] (tipo = 'doc' para Google Docs, 'archivo' para lo demás)."""
    r = requests.get(f"https://drive.google.com/embeddedfolderview?id={config.DRIVE_CARPETA}",
                     headers=UA, timeout=30)
    r.raise_for_status()
    archivos = []
    for bloque in re.split(r'<div class="flip-entry"', r.text)[1:]:
        m_id = re.search(r'id="entry-([\w-]+)"', bloque)
        m_nom = re.search(r'<div class="flip-entry-title">(.*?)</div>', bloque, re.S)
        m_href = re.search(r'href="([^"]+)"', bloque)
        if not (m_id and m_nom):
            continue
        href = html.unescape(m_href.group(1)) if m_href else ""
        if "/folders/" in href:
            continue  # subcarpetas: no se revisan
        tipo = "doc" if "docs.google.com/document" in href else "archivo"
        archivos.append({"id": m_id.group(1), "nombre": html.unescape(m_nom.group(1)).strip(), "tipo": tipo})
    return archivos


def descargar_texto(a: dict) -> str:
    return _sin_notas_personales(_descargar(a))


def _sin_notas_personales(texto: str) -> str:
    """Quita las líneas internas de quién guardó el documento («Guardada en Drive por indicación de …»):
    el repositorio es público y esa línea no aporta a la noticia (auditoría H07)."""
    return "\n".join(l for l in texto.splitlines()
                     if not re.match(r"^\W*guardad[oa] en drive por indicaci[oó]n", l.strip(), re.I))


def _descargar(a: dict) -> str:
    if a["tipo"] == "doc":
        r = requests.get(f"https://docs.google.com/document/d/{a['id']}/export?format=txt", headers=UA, timeout=60)
        r.raise_for_status()
        return r.content.decode("utf-8-sig", errors="replace")
    r = requests.get("https://drive.google.com/uc", params={"export": "download", "id": a["id"]},
                     headers=UA, timeout=90)
    r.raise_for_status()
    datos, nombre = r.content, a["nombre"].lower()
    if nombre.endswith(".pdf") or datos[:4] == b"%PDF":
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(datos)).pages)
    if nombre.endswith(".docx"):
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="replace")
        xml = re.sub(r"</w:p>", "\n", xml)
        return html.unescape(re.sub(r"<[^>]+>", "", xml))
    return datos.decode("utf-8-sig", errors="replace")


def separar_noticias(texto: str, solo_encabezados: bool = False) -> list[dict]:
    """Divide el archivo en noticias. Reconoce encabezados «## 1. Título», «1. Título» o «1) Título»;
    si no hay numeración pero hay 2 o más encabezados «## Título», corta en ellos.
    Con solo_encabezados (PDF y Word) solo cuentan los encabezados con «#»: así las fracciones numeradas
    de un documento del DOF («1. Correo electrónico, en su caso.») no se vuelven noticias sueltas.
    Si no hay cortes, todo el archivo es una sola noticia."""
    lineas = texto.replace("\r", "").split("\n")
    patron = re.compile(r"^\s*#{1,4}\s*(\d{1,2})[.)]\s+(\S.{5,})$" if solo_encabezados
                        else r"^\s*(?:#{1,4}\s*)?(\d{1,2})[.)]\s+(\S.{5,})$")
    cortes = [i for i, l in enumerate(lineas) if patron.match(l)]
    if not cortes:
        sin_numero = re.compile(r"^##\s+(\S.{5,})$")
        if sum(1 for l in lineas if sin_numero.match(l)) >= 2:
            patron, cortes = sin_numero, [i for i, l in enumerate(lineas) if sin_numero.match(l)]
    if not cortes:
        titulo = next((l.lstrip("# ").strip() for l in lineas if l.strip()), "Noticia")
        return [_noticia(titulo, texto)]
    noticias = []
    for n, i in enumerate(cortes):
        fin = cortes[n + 1] if n + 1 < len(cortes) else len(lineas)
        titulo = patron.match(lineas[i]).groups()[-1].strip().strip("*")
        cuerpo = "\n".join(lineas[i + 1:fin]).strip()
        if len(cuerpo) >= 80:
            noticias.append(_noticia(titulo, cuerpo))
    return noticias


def _noticia(titulo: str, cuerpo: str) -> dict:
    urls = re.findall(r"https?://[^\s)>\]]+", cuerpo)
    origen = titulo.split(":", 1)[0].strip() if ":" in titulo[:25] else ""
    clave = hashlib.sha1(re.sub(r"\W+", "", titulo.lower()).encode()).hexdigest()[:12]
    return {"clave": clave, "titulo": titulo, "texto": cuerpo, "url": urls[-1] if urls else "", "origen": origen}


def ya_publicada(n: dict) -> bool:
    """¿Ya salió algo igual? (por URL o por título parecido a lo publicado en las últimas 3 semanas)."""
    from datetime import timedelta
    from difflib import SequenceMatcher
    if estado.ya_visto({"id": "drv" + n["clave"], "url": n["url"], "titulo": n["titulo"]}):
        return True
    t = estado._titulo_clave(n["titulo"])
    limite = (estado.ahora() - timedelta(days=21)).isoformat()
    for p in estado.historial()["publicados"]:
        if p.get("fecha", "") >= limite and SequenceMatcher(None, t, estado._titulo_clave(p.get("titulo", ""))).ratio() >= 0.6:
            return True
    return False


def nuevas() -> list[tuple[dict, dict]]:
    """Noticias que aún no se han procesado: [(archivo, noticia)]. Un archivo se vuelve a leer durante 2 días
    (por si le agregas noticias o alguna falló); después ya no se descarga."""
    from datetime import datetime, timedelta
    vistos = estado.cargar("drive", {"archivos": {}, "noticias": []})
    hechas = set(vistos["noticias"])
    limite = estado.ahora() - timedelta(days=2)
    salida = []
    for a in listar():
        if not a["nombre"].lower().endswith(EXTENSIONES) and a["tipo"] != "doc":
            continue
        reg = vistos["archivos"].get(a["id"])
        if reg and datetime.fromisoformat(reg["visto"]) < limite:
            continue
        try:
            texto = descargar_texto(a)
        except Exception as e:
            print(f"[Drive] no pude descargar {a['nombre']}: {e}")
            continue
        binario = a["tipo"] == "archivo" and a["nombre"].lower().endswith((".pdf", ".docx"))
        for n in separar_noticias(texto, solo_encabezados=binario):
            if n["clave"] not in hechas:
                salida.append((a, n))
        if not reg:
            vistos["archivos"][a["id"]] = {"nombre": a["nombre"], "visto": estado.ahora().isoformat(timespec="minutes")}
    estado.guardar("drive", vistos)
    return salida


def marcar_hecha(n: dict) -> None:
    vistos = estado.cargar("drive", {"archivos": {}, "noticias": []})
    if n["clave"] not in vistos["noticias"]:
        vistos["noticias"] = (vistos["noticias"] + [n["clave"]])[-2000:]
    estado.guardar("drive", vistos)
