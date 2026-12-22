"""Mención discreta de un manual al final de noticias y educativos (T-2026-058 del repositorio privado).

Solo cuando el tema central de la publicación coincide con un manual; si no coincide, no se agrega nada.
Sin precios (regla de Beto, 7 dic). No usa IA ni tiene costo."""
from __future__ import annotations

import re
import unicodedata

DOMINIO = "debesaber.com.mx"
MARCA = "📗 "

# Orden: de lo más específico a lo más general. Se compara sin acentos y en minúsculas.
TEMAS = [
    (r"carta invitacion|requerimiento|\bmultas? (del sat|fiscal\w*|por no declarar)|creditos? fiscal|embargo|buzon tributario",
     "Si te llegó algo del SAT, el manual «Responde al SAT sin miedo» te ayuda a entenderlo."),
    (r"\bfactur|\bcfdi\b|complementos? de pago",
     "El manual «Factura sin miedo» te explica este tema desde cero."),
    (r"\bresico\b|regimen simplificado de confianza|regimen(es)? fiscal|cambi\w* de regimen|(elegir\w*|que|cual) (tu |el |es tu )?regimen",
     "El manual «Elige bien tu régimen» te ayuda a comparar opciones."),
    (r"declaracion(es)? (anual|mensual|provisional|informativa)|pagos? provisional|declarar (tus|mis) impuestos|\bdiot\b",
     "El manual «Tus declaraciones» te explica este tema desde cero."),
    (r"\brfc\b|e\.?\s?firma\b|constancia de situacion fiscal|alta en el sat|(dado|doy|darte|das) de alta|contrasena del sat",
     "Si apenas empiezas con el SAT, el manual «Tu alta en el SAT» te lo explica desde cero."),
]


def _plano(texto) -> str:
    t = unicodedata.normalize("NFD", str(texto or "").replace("*", "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def linea_manual(pub: dict) -> str:
    """La frase del manual que corresponde al tema central, o cadena vacía. Mira solo el título interno, el tema y
    la portada: una mención de paso en el cuerpo no basta."""
    portada = next((s for s in pub.get("slides", []) if s.get("layout") == "portada"), {})
    texto = _plano(" · ".join(str(x or "") for x in (pub.get("titulo_interno"), pub.get("tema"),
                                                     portada.get("titulo"), portada.get("subtitulo"))))
    texto = re.sub(r"\([^)]*\)", " ", texto)  # lo que va entre paréntesis suele ser una referencia, no el tema
    for patron, frase in TEMAS:
        if re.search(patron, texto):
            return f"{MARCA}{frase} Está en {DOMINIO}."
    return ""


def tiene_mencion(caption: str) -> bool:
    return DOMINIO in (caption or "")


def con_manual(caption: str, pub: dict) -> str:
    """Agrega la frase antes de la pregunta de cierre y del aviso «Resumen informativo». No la duplica."""
    if pub.get("sin_manual") or tiene_mencion(caption):
        return caption
    linea = linea_manual(pub)
    if not linea:
        return caption
    lineas = caption.splitlines()
    for i, l in enumerate(lineas):
        if l.strip().startswith("💬") or l.strip().lower().startswith("resumen informativo"):
            return "\n".join(lineas[:i] + [linea, ""] + lineas[i:]).strip()
    return f"{caption}\n\n{linea}".strip()
