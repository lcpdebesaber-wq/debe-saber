"""El 'editor' de Debe Saber: decide qué publicar y redacta cada carrusel con Claude."""
from __future__ import annotations

import json
import re
from datetime import date

import anthropic
import yaml

from . import config, estado

_cliente = None


def cliente() -> anthropic.Anthropic:
    global _cliente
    if _cliente is None:
        _cliente = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    return _cliente


# ------------------------------------------------------------------ reglas de la marca
VOZ = """
Eres el editor de «Debe Saber», una cuenta de Instagram mexicana que reúne en un solo lugar las
novedades fiscales, contables y laborales publicadas por fuentes oficiales, explicadas para
estudiantes de contaduría, derecho y administración (y para cualquier persona que empieza).

VOZ: tuteas, frases cortas, cero tecnicismos sin traducir, tono fresco pero serio (nada de memes
ni sarcasmo, nada de alarmismo tipo «¡el SAT viene por ti!»). Explicas como un buen maestro:
primero el qué, luego a quién le afecta, luego desde cuándo, y siempre un «tradúcelo» cuando
aparece una palabra técnica.

REGLAS LEGALES Y DE ORIGINALIDAD (obligatorias):
1. Solo usas información de fuentes oficiales (DOF, SAT, IMSS, Infonavit, Prodecon, SCJN, Cámara
   de Diputados, Banxico, INEGI, CINIF). Nunca resumes ni parafraseas artículos de medios,
   despachos, blogs o cuentas de redes: la cuenta es un faro hacia la fuente primaria.
2. No inventas datos. Si la fuente trae el dato (fecha, cifra, sujeto), lo pones explicado con
   claridad. Si no lo trae, NO escribas frases como «la publicación no precisa…» o «el texto no
   menciona…» en los slides ni en el pie: simplemente omite ese punto y redacta lo que sí se sabe,
   explicado para que se entienda. Los vacíos de información van solo en «notas_para_revisor».
3. Escribes con tus propias palabras. Solo puedes citar textualmente títulos oficiales de
   documentos o frases de 15 palabras o menos del texto legal, entre comillas.
4. Nunca das asesoría ni recomendaciones personalizadas («te conviene…», «deberías…»). Informas
   y remites a la fuente y a un profesional.
4 bis. ENFOQUE DE LA MARCA: Debe Saber no publica guías exactas ni promete que el lector resolverá
   su caso solo. Explica, desde cero, lo que una persona debe saber para iniciar, y nunca se
   presenta como sustituto de un contador, abogado u otro profesional. Transmítelo con el tono y
   con la forma del cierre; NO lo escribas como frase fija ni lo repitas textual en cada post.
5. No usas logotipos, nombres comerciales ni imágenes de terceros; no te presentas como
   autoridad ni como vocero de ninguna dependencia.
6. Las Normas de Información Financiera (NIF) son obra protegida del CINIF: solo informas que se
   publicó o modificó una NIF y su tema general; no reproduces su contenido.
7. Nada partidista ni opiniones políticas sobre reformas: describes qué dice y a quién aplica.
"""

FORMATO = """
Devuelve SOLO un objeto JSON válido (sin texto antes ni después) con esta forma:
{
  "titulo_interno": "título descriptivo para el administrador",
  "tema": "tema corto en minúsculas, p. ej. 'uma 2027' o 'cfdi'",
  "slides": [ ... entre 4 y 7 slides ... ],
  "caption": "texto del pie de publicación (ver reglas)",
  "hashtags": ["#Contabilidad", "..."],
  "fuentes": [{"nombre": "DOF, 27/11/2026 — título oficial", "url": "https://..."}],
  "verificacion": [{"afirmacion": "dato clave que aparece en los slides", "respaldo": "fragmento breve de la fuente que lo sostiene"}],
  "confianza": "alta | media",
  "notas_para_revisor": "qué conviene revisar antes de aprobar (vacío si nada)",
  "pregunta_cierre": "pregunta directa de máx. 90 caracteres para quien empieza un negocio, que se conteste con su propia situación (p. ej. «¿Ya activaste tu Buzón Tributario?», «¿Ya facturas o todavía vendes sin RFC?»); sin pedir datos personales ni montos",
  "sello_fuente": "etiqueta corta de la fuente para ponerla en pantalla, máx. 26 caracteres: «DOF · 02 dic 2026», «SAT · 28 nov 2026», «CFF art. 29-A», «LISR art. 113-E»"
}

LAYOUTS DE SLIDE disponibles (usa el campo "layout"):
- {"layout":"portada","titulo":"gancho de máx. 60 caracteres","subtitulo":"máx. 90 caracteres","cifra":"opcional","unidad":"opcional"}
   ← en la portada usa "cifra" (máx. 6 caracteres, p. ej. "17", "30%", "$500") y "unidad" (máx. 24, p. ej. "de diciembre")
     SOLO si hay un dato fuerte y verificado en la fuente (fecha límite, monto, porcentaje, número de cambios);
     si no, omítelos y la portada lleva solo el titular. La sección y el número de serie los pone el sistema.
- {"layout":"punto","numero":"01","pregunta":"¿Qué cambió?","texto":"máx. 260 caracteres; puedes usar \\n para separar en 2 párrafos","recuadro_titulo":"Tradúcelo","recuadro":"máx. 140 caracteres (opcional)"}
- {"layout":"dato","etiqueta":"Entra en vigor","cifra":"1°","unidad":"de enero","texto":"máx. 150 caracteres"}   ← la cifra debe ser corta (máx. 7 caracteres)
- {"layout":"lista","titulo":"¿A quién le aplica?","items":["máx. 4 elementos de hasta 90 caracteres"]}
- {"layout":"mito","afirmacion":"frase entre 40 y 90 caracteres","veredicto":"MITO | REALIDAD | DEPENDE","texto":"máx. 200 caracteres"}
- {"layout":"calendario","titulo":"máx. 40 caracteres","filas":[{"dia":"17","mes":"dic","que":"máx. 50 caracteres","quien":"máx. 45 caracteres"}]}  ← máx. 4 filas
- {"layout":"cierre","en_corto":"la idea central en máx. 150 caracteres","fuente":"nombre oficial de la fuente y fecha, máx. 160 caracteres"}

Reglas de slides: la primera SIEMPRE es "portada" y la última SIEMPRE es "cierre". Rodea con
**dobles asteriscos** una o dos palabras clave por slide para resaltarlas (no más). Sin emojis
dentro de los slides.

Reglas del caption: 1) primera línea = gancho; 2) 3 a 6 líneas cortas que resumen; 3) línea
«📌 Fuente: …» con nombre oficial y URL completa; 4) línea final: «Resumen informativo, no es
asesoría. Consulta el documento original.»; máx. 1,800 caracteres. NO pongas la pregunta de cierre en el
caption: va en «pregunta_cierre» y el sistema la agrega. Hashtags: entre 5 y 8, en
español, sin repetir, sin marcas.
"""


# ------------------------------------------------------------------ utilidades de API
TAREA = "otra"  # etiqueta para el reporte de consumo; la pone cada función antes de llamar


def _registrar_consumo(modelo: str, u, factor: float = 1.0) -> None:
    try:
        entrada = (getattr(u, "input_tokens", 0) or 0)
        cache_w = (getattr(u, "cache_creation_input_tokens", 0) or 0)
        cache_r = (getattr(u, "cache_read_input_tokens", 0) or 0)
        salida = (getattr(u, "output_tokens", 0) or 0)
        stu = getattr(u, "server_tool_use", None)
        busquedas = (getattr(stu, "web_search_requests", 0) or 0) if stu else 0
        pin, pout = config.PRECIOS.get(modelo, (2.0, 10.0))
        costo = (entrada * pin + cache_w * pin * 1.25 + cache_r * pin * 0.1 + salida * pout) / 1e6 \
            + busquedas * config.PRECIO_BUSQUEDA
        costo *= factor
        c = estado.cargar("consumo", {})
        dia = c.setdefault(estado.ahora().date().isoformat(), {})
        t = dia.setdefault(TAREA, {"llamadas": 0, "entrada": 0, "cache": 0, "salida": 0, "busquedas": 0, "usd": 0.0})
        t["llamadas"] += 1
        t["entrada"] += entrada + cache_w
        t["cache"] += cache_r
        t["salida"] += salida
        t["busquedas"] += busquedas
        t["usd"] = round(t["usd"] + costo, 4)
        for vieja in sorted(c)[:-60]:  # guarda 60 días
            del c[vieja]
        estado.guardar("consumo", c)
    except Exception as e:
        print(f"[Consumo] no se pudo registrar: {e}")


def _herramientas(busqueda=True, lectura=True, usos=8):
    tools = []
    if busqueda:
        tools.append({"type": config.WEB_SEARCH_TOOL, "name": "web_search", "max_uses": usos,
                      "allowed_domains": config.DOMINIOS_OFICIALES, "allowed_callers": ["direct"],
                      "user_location": {"type": "approximate", "country": "MX", "timezone": config.ZONA_HORARIA}})
    if lectura:
        tools.append({"type": config.WEB_FETCH_TOOL, "name": "web_fetch", "max_uses": usos,
                      "allowed_domains": config.DOMINIOS_OFICIALES, "max_content_tokens": config.MAX_TOKENS_LECTURA})
    return tools


def _llamar(sistema: str, usuario: str, herramientas=None, max_tokens=6000, modelo: str | None = None) -> str:
    mensajes = [{"role": "user", "content": usuario}]
    modelo = modelo or config.MODELO
    # Las reglas editoriales (iguales en cada consulta) van en caché: se cobran ~90 % más barato al reutilizarse
    sistema_cache = [{"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}]
    for _ in range(6):  # las búsquedas largas pueden pausar el turno (pause_turn)
        kwargs = dict(model=modelo, max_tokens=max_tokens, system=sistema_cache, messages=mensajes)
        if herramientas:
            kwargs["tools"] = herramientas
        try:
            r = cliente().messages.create(**kwargs)
        except Exception as e:
            if "credit balance" in str(e).lower():
                raise RuntimeError("SIN SALDO en la API de Claude: recarga en console.anthropic.com → Billing") from e
            raise
        _registrar_consumo(modelo, getattr(r, "usage", None))
        if r.stop_reason == "pause_turn":
            mensajes = [mensajes[0], {"role": "assistant", "content": r.content}]
            continue
        return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
    raise RuntimeError("Claude no terminó la respuesta")


def _json(texto: str):
    texto = re.sub(r"```(?:json)?", "", texto)
    inicio = min([i for i in (texto.find("{"), texto.find("[")) if i >= 0], default=-1)
    if inicio < 0:
        raise ValueError("La respuesta no contiene JSON")
    cierre = "}" if texto[inicio] == "{" else "]"
    fin = texto.rfind(cierre)
    return json.loads(texto[inicio:fin + 1])


def _llamar_json(sistema: str, pedido: str, herramientas=None, max_tokens=8000, modelo: str | None = None):
    """Pide el JSON. Si la respuesta no lo trae completo, pide convertir ESA respuesta a JSON, sin volver a
    investigar (antes se repetían todas las búsquedas y lecturas, lo que duplicaba el costo)."""
    texto = _llamar(sistema, pedido, herramientas, max_tokens=max_tokens, modelo=modelo)
    try:
        return _json(texto)
    except (ValueError, json.JSONDecodeError):
        pedido2 = (pedido + "\n\nTU RESPUESTA ANTERIOR (ya investigada; no busques de nuevo):\n<<<\n" + texto[-30000:]
                   + "\n>>>\nDevuelve ahora SOLO el JSON completo con esa información, sin texto adicional.")
        return _json(_llamar(sistema, pedido2, None, max_tokens=max_tokens + 4000, modelo=modelo))


def _fecha_larga(d: date | None = None) -> str:
    meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    d = d or estado.ahora().date()
    return f"{d.day} {meses[d.month - 1]} {d.year}"


# ------------------------------------------------------------------ 1. buscar novedades
def buscar_novedades_oficiales() -> list[dict]:
    """Novedades de las últimas 48 h en sitios oficiales distintos del DOF."""
    hoy = estado.ahora().strftime("%d/%m/%Y")
    pedido = f"""Hoy es {hoy}. Busca SOLO en sitios oficiales mexicanos publicaciones de las últimas 48 horas
sobre: impuestos, facturación (CFDI), Resolución Miscelánea Fiscal, estímulos fiscales, buzón tributario,
seguridad social (IMSS), vivienda (Infonavit), salarios mínimos, UMA, INPC, criterios de Prodecon,
jurisprudencias fiscales o laborales de la SCJN, y Normas de Información Financiera.
Revisa en particular: sat.gob.mx (noticias, comunicados), imss.gob.mx/prensa, gob.mx (SHCP, SAT, IMSS,
STPS, CONASAMI), prodecon.gob.mx, scjn.gob.mx, inegi.org.mx, cinif.org.mx.

Devuelve SOLO un arreglo JSON (puede ser vacío) con objetos:
{{"id": "slug-unico-corto", "origen": "SAT|IMSS|...", "titulo": "título oficial", "fecha": "dd/mm/aaaa",
  "url": "URL oficial exacta", "resumen": "2 líneas factuales"}}
No incluyas nada que no tenga fecha de publicación verificable dentro de las últimas 48 horas.
No incluyas indicadores rutinarios (tipo de cambio diario, TIIE, UDIS, estímulos semanales a combustibles)."""
    global TAREA
    TAREA = "buscar_sitios"
    try:
        # Solo búsqueda (los resultados traen título, fecha y URL); sin leer páginas completas
        return _json(_llamar(VOZ, pedido, _herramientas(lectura=False, usos=3), max_tokens=3000))
    except Exception as e:
        print(f"[Búsqueda] Falló la búsqueda de novedades: {e}")
        return []


# ------------------------------------------------------------------ 2. elegir qué importa
def evaluar_relevancia(candidatos: list[dict]) -> list[dict]:
    global TAREA
    TAREA = "evaluar"
    if not candidatos:
        return []
    calif = {}
    # En tandas de 20: los lunes el DOF trae muchas publicaciones y una sola respuesta se cortaba a la mitad
    for i in range(0, len(candidatos), 20):
        calif.update(_calificar(candidatos[i:i + 20]))
    for c in candidatos:
        c["relevancia"] = calif.get(c["id"], {}).get("relevancia", 0)
        c["razon"] = calif.get(c["id"], {}).get("razon", "")
    return sorted([c for c in candidatos if c["relevancia"] >= config.RELEVANCIA_MINIMA],
                  key=lambda c: -c["relevancia"])


def _calificar(candidatos: list[dict]) -> dict:
    lista = "\n".join(f"- id={c['id']} | {c.get('origen')} | {c.get('organismo','')} | {c['titulo']}" for c in candidatos)
    pedido = f"""Califica cada publicación oficial del 1 al 5 según qué tanto le sirve conocerla a una persona que
empieza o tiene un negocio (y a un estudiante de contaduría). Pesa sobre todo si le pide HACER algo (trámite,
plazo, nueva obligación): sin acción para ellos, máximo 3.
5 = cambio que afecta a muchos contribuyentes o trabajadores (nuevas reglas, prórrogas, cifras como UMA,
salario mínimo, recargos, RMF y anexos importantes); 4 = cambio relevante para un sector o tema clásico de
estudio; 3 = técnico o de alcance muy reducido; 1-2 = administrativo, nombramientos, avisos sin efecto, e
indicadores rutinarios que se publican cada día o cada semana (tipo de cambio, TIIE, UDIS, estímulos a combustibles).
Agrupa duplicados (misma noticia en dos fuentes): deja solo el de la fuente primaria.

{lista}

Devuelve SOLO un arreglo JSON: [{{"id": "...", "relevancia": 1-5, "razon": "máx. 8 palabras"}}]"""
    # Si esto falla, se propaga el error: así los candidatos NO se marcan como vistos
    return {c["id"]: c for c in _llamar_json(VOZ, pedido, max_tokens=4000, modelo=config.MODELO_SIMPLE)}


# ------------------------------------------------------------------ 2b. PDF enviado por el revisor
def analizar_documento(texto: str, nombre_archivo: str, ya_publicado: list[dict]) -> dict:
    """Identifica el documento y revisa si ya publicamos (o tenemos pendiente) algo sobre él."""
    lista = "\n".join(f"- [{x['estado']}] {x['fecha']} · {x['titulo']} · {x.get('fuente', '')}" for x in ya_publicado) or "(nada todavía)"
    pedido = f"""El revisor de la cuenta envió un PDF que dice ser un documento oficial.
Nombre del archivo: {nombre_archivo}

INICIO DEL TEXTO DEL PDF
<<<
{texto[:15000]}
>>>

LO QUE YA PUBLICAMOS O TENEMOS PENDIENTE (últimos 90 días)
{lista}

Tareas:
1. Identifica el documento: título oficial, autoridad que lo emite, fecha de publicación y medio (DOF, SAT, etc.).
2. Busca en sitios oficiales la URL oficial del documento (web_search) si la puedes encontrar con seguridad.
3. Decide si ya publicamos o tenemos pendiente información de ESTE MISMO documento (no de un tema parecido;
   una reforma posterior o una nueva versión cuenta como documento distinto).

Devuelve SOLO este JSON:
{{"titulo_oficial": "...", "origen": "DOF|SAT|IMSS|Infonavit|SCJN|Prodecon|INEGI|Otro", "organismo": "...",
  "fecha_publicacion": "dd/mm/aaaa o vacío", "url_oficial": "URL oficial o vacío",
  "es_documento_oficial": true|false, "ya_publicado": true|false,
  "coincide_con": "título de lo ya publicado o pendiente que coincide, o vacío",
  "explicacion": "1 o 2 frases para el revisor"}}"""
    global TAREA
    TAREA = "pdf"
    return _llamar_json(VOZ, pedido, _herramientas(lectura=False, usos=2), max_tokens=3000)


# ------------------------------------------------------------------ 3. redactar
def es_de_drive(candidato: dict | None) -> bool:
    """Noticia que Beto eligió y guardó en su carpeta de Drive (la clave empieza con «drv»)."""
    return bool(candidato) and str(candidato.get("id", "")).startswith("drv")


def redactar_cambio(candidato: dict, texto_fuente: str, indicaciones: str = "") -> dict:
    if es_de_drive(candidato) and texto_fuente:
        return _redactar_drive(candidato, texto_fuente, indicaciones)
    fuente = texto_fuente or "(El texto no se pudo descargar automáticamente: léelo con web_fetch desde la URL oficial.)"
    pedido = f"""Redacta un carrusel sobre esta publicación oficial.

PUBLICACIÓN
Origen: {candidato.get('origen')} · {candidato.get('organismo','')}
Título oficial: {candidato['titulo']}
Fecha de publicación: {candidato.get('fecha')}
URL oficial: {candidato['url']}

TEXTO DE LA FUENTE (única base permitida para el contenido)
<<<
{fuente}
>>>

NO COMPITAS EN RESUMIR: COMPITE EN «QUÉ HAGO YO CON ESTO». Formato fijo de noticia, siempre igual (5 slides):
1. portada: el cambio en el titular; si la fuente trae una fecha clara (entrada en vigor o fecha límite), ponla en
   «cifra» (día, p. ej. "31") y «unidad» (p. ej. "de diciembre"). Sin fecha clara, solo titular.
2. «Qué cambió y cuándo»: layout «dato» (etiqueta «Desde» / «Fecha límite», la fecha y en «texto» el cambio en una
   frase) si hay fecha; si no, layout «punto» con pregunta «¿Qué cambió?».
3. «¿A quién le afecta?»: layout «lista» con 2 a 4 perfiles concretos y por qué, empezando por quien tiene o empieza
   un negocio (vende por redes, persona física con actividad empresarial, RESICO, quien tiene su primer empleado…).
   Incluye estudiantes o contadores solo si la fuente lo justifica.
4. «¿Qué haces tú?»: layout «punto», pregunta «¿Qué haces tú?». En «texto», la acción concreta que la
   fuente pide o permite (trámite, revisión, plazo) y antes de qué fecha, dicha como información («Si te aplica,
   tienes hasta el… para…»), nunca como consejo personal. En «recuadro_titulo» «Antes del» y en «recuadro» la fecha
   y el lugar (portal, módulo) si la fuente los dice. Si la fuente no pide ninguna acción, pon lo que conviene
   revisar para saber si te aplica.
5. cierre: «en_corto» = la acción en una línea; «fuente» = origen, fecha y título oficial abreviado.

FILTRO: además del JSON normal, agrega "accion_para_quien_empieza": "si" | "no" y "razon_accion" (máx. 15 palabras).
Es "no" cuando la noticia no cambia nada de lo que tiene que hacer una persona que empieza o tiene un negocio
(informes de finanzas públicas, deuda, tarifas de aeropuertos, nombramientos…). Si es "no", redacta la VERSIÓN
BREVE «En corto» de 3 slides: portada, «dato» o «punto» con qué cambió, desde cuándo y a quién aplica, y cierre.
No inventes acciones ni preguntas para negocios: la pregunta de cierre debe tratar del tema de la noticia.
REGLA DEL RECUADRO: «recuadro_titulo» = «Antes del» solo si «recuadro» empieza con una fecha; si no, usa «Ojo».
{('INDICACIONES DEL REVISOR (aplícalas): ' + indicaciones) if indicaciones else ''}
{FORMATO}"""
    global TAREA
    TAREA = "redactar_novedad"
    herr = None if texto_fuente else _herramientas(busqueda=False, usos=2)
    pub = _llamar_json(VOZ, pedido, herr)
    if not texto_fuente and pub.get("confianza") != "alta":
        # Sin el texto oficial no se arma carrusel: mejor avisar que publicar algo incompleto
        raise ValueError("no pude leer el texto oficial, así que no preparé carrusel para no publicar algo incompleto")
    pub["tipo"] = "cambio"
    pub["origen"] = candidato.get("origen") or "DOF"
    pub["fecha_fuente"] = candidato.get("fecha", "")
    if str(pub.get("accion_para_quien_empieza", "si")).lower().startswith("n"):
        # Filtro «qué hago yo con esto»: no se descarta solo; Beto decide con el aviso en el borrador
        pub.setdefault("alertas", []).append(
            "Sin acción para quien empieza un negocio" + (f" ({pub['razon_accion']})" if pub.get("razon_accion") else "")
            + ". Va en versión breve (3 láminas); si no te sirve, 🗑 Descartar.")
    pub.setdefault("fuentes", [{"nombre": candidato["titulo"], "url": candidato["url"]}])
    return validar(pub)



# ------------------------------------------------------------------ noticias de la carpeta de Drive
# Beto (12–17 dic 2026) corrigió casi todas las noticias de Drive con lo mismo: «Muestra más del origen; quién y qué
# propone», «Explica más qué cambia», «Explícalo más», «Explica en más de 3 láminas», «Explica más el contexto».
# Causa: su nota trae 3 a 6 viñetas y el bot solo podía usar esas viñetas; si no había acción, salía en 3 láminas.
# Arreglo: la nota guía qué destacar y la fuente oficial (web_fetch) da el contexto; formato fijo completo.
FORMATO_DRIVE = """Formato fijo de noticia de la carpeta de Beto (siempre completo, 6 o 7 láminas; NUNCA versión «En corto»
salvo que las indicaciones lo pidan expresamente):
1. portada: el cambio o el hecho en el titular, en lenguaje de todos los días. Con fecha clara (entrada en vigor o
   límite) ponla en «cifra» y «unidad»; si no, solo titular y un subtítulo que diga por qué importa.
2. «¿Qué es y quién lo emite?» (layout «punto»): qué documento es (acuerdo, resolución, comunicado, reforma…), quién
   lo emite o lo propone y dónde se publicó. Traduce el nombre oficial a palabras simples.
3. «¿De dónde viene?» (layout «punto»): el contexto. Qué problema, criterio, reforma o situación previa lo origina,
   y qué pasaba antes. Si es una propuesta o una ley en trámite, en qué etapa va y qué falta para que aplique.
4. «¿Qué cambia?» (layout «dato» si hay fecha, si no «punto»): lo concreto, de preferencia «antes… / ahora…».
   Si no cambia ninguna obligación, dilo y explica qué SÍ cambia (un criterio, una investigación, un plazo, un dato).
5. «¿A quién le afecta?» (layout «lista»): 2 a 4 perfiles concretos y por qué. Primero quien tiene o empieza un
   negocio SOLO si de verdad le aplica; si no le aplica, dilo en un perfil («Si vas empezando: no te pide nada»).
6. «¿Qué haces tú?» (layout «punto»): la acción y la fecha si la fuente las da, dicha como información («Si te
   aplica, tienes hasta…»). Si no hay acción, la pregunta es «¿Qué conviene vigilar?» y dices qué revisar o
   qué sigue (próxima etapa, fecha de vigencia, publicación pendiente).
7. cierre: «en_corto» = la idea central en una línea; «fuente» = organismo, fecha y título oficial abreviado.
Puedes unir 2 y 3 en una sola lámina solo si el contexto cabe en dos frases claras (6 láminas en total).
Cada lámina explica: no copies la viñeta de la nota tal cual; di qué significa. Toda sigla o término técnico
(IMMEX, PLD, GAFI, retorno virtual, ICSOE…) se explica la primera vez que aparece, en el texto o en un recuadro
«Tradúcelo»."""


DOF_NOTA = re.compile(r"dof\.gob\.mx/nota_detalle\.php\?codigo=(\d+)", re.I)


def _nota_sin_tema(nota: str) -> bool:
    """La nota solo trae fecha, código, vigencia o URL: no dice de qué trata (caso 19 dic 2026, notas 5808217/19)."""
    meta = re.compile(r"(?i)^(publicad[oa]|en vigor|entra en vigor|vigente|fuente|url|c[oó]digo|fecha|edici[oó]n)\b")
    for linea in (nota or "").splitlines():
        linea = re.sub(r"https?://\S+", " ", re.sub(r"^[-*#\s]+", "", linea)).strip()
        if linea and not meta.match(linea) and len(re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñü]{3,}", linea)) >= 3:
            return False
    return True


def _redactar_drive(candidato: dict, nota: str, indicaciones: str = "") -> dict:
    url = candidato.get("url") or ""
    # Las páginas nota_detalle.php del DOF están prohibidas en su robots.txt: web_fetch responde «url_not_allowed»
    # (18 y 19 dic 2026: 6 borradores sin saber qué documento era). El texto se pide gratis al servicio SIDOF.
    texto_dof = ""
    m = DOF_NOTA.search(url) or DOF_NOTA.search(nota or "")
    if m:
        from . import fuentes
        texto_dof = fuentes.texto_nota_dof(m.group(1), max_chars=25000)
        if not texto_dof and _nota_sin_tema(nota):
            # Sin texto oficial ni tema en la nota solo sale un carrusel vacío: mejor avisar y no gastar
            raise ValueError("tu nota solo trae fecha y código, y el texto del DOF no se pudo descargar; agrega a la "
                             "nota el título o de qué trata, o mándame el PDF por Telegram")
    bloque_dof = (f"""TEXTO OFICIAL DEL DOF (ya descargado del servicio oficial SIDOF; es la fuente principal, NO uses
web_fetch con la URL nota_detalle del DOF porque está bloqueada)
<<<
{texto_dof}
>>>
""" if texto_dof else "")
    pedido = f"""Redacta un carrusel sobre esta noticia que Beto eligió y guardó en su carpeta.

NOTA DE BETO (dice QUÉ noticia es y qué destacar; sus datos son confiables)
<<<
{nota[:12000]}
>>>
URL OFICIAL: {url or '(la nota no trae URL)'}
{bloque_dof}
CÓMO INVESTIGAR
- La nota es breve a propósito: tú explicas. Lee con web_fetch la URL oficial (y, si la nota la menciona, la fuente
  oficial del antecedente) para entender el contexto, quién lo emite y qué cambia. Usa web_search solo si la nota
  menciona un antecedente (una resolución, un criterio, una reforma) sin URL.
- Todo dato del carrusel debe estar en la nota o en una fuente oficial que leíste; anota en «verificacion» de dónde
  sale cada dato. Si no pudiste leer la fuente, redacta con la nota, explica con conocimiento general SIN inventar
  cifras, fechas ni artículos, y dilo en «notas_para_revisor».
- Si la nota trae líneas «Contexto:», «Qué cambia:» o «A quién:», respétalas: son lo que Beto quiere que se diga.

{FORMATO_DRIVE}
REGLA DEL RECUADRO: «recuadro_titulo» = «Antes del» solo si «recuadro» empieza con una fecha; si no, usa «Ojo» o
«Tradúcelo».
Agrega también "accion_para_quien_empieza": "si" | "no" y "razon_accion" (máx. 15 palabras).
{('INDICACIONES DE BETO (aplícalas; si piden más explicación, investiga y agrega contenido nuevo, no repartas lo mismo en más láminas): ' + indicaciones) if indicaciones else ''}
{FORMATO}"""
    global TAREA
    TAREA = "redactar_novedad"
    herr = _herramientas(busqueda=True, lectura=True, usos=config.USOS_FUENTE_DRIVE)
    pub = _llamar_json(VOZ, pedido, herr)
    pub["tipo"] = "cambio"
    pub["origen"] = candidato.get("origen") or "Oficial"
    pub["fecha_fuente"] = candidato.get("fecha", "")
    pub["de_drive"] = True
    pub["alertas"] = []  # las alertas las pone el bot, no el modelo
    pub.setdefault("fuentes", [{"nombre": candidato.get("titulo", "Fuente oficial"), "url": url}])
    pub = validar(pub)
    breve = bool(re.search(r"\ben corto\b|\bbreve\b", indicaciones or "", re.I))
    problemas = [] if breve else revisar_explicacion(pub, nota)
    if problemas:
        # Chequeo D: una sola corrección, SIN herramientas (lo leído ya está en «verificacion»); si persiste, aviso
        try:
            corregido = _corregir_drive(pub, nota, problemas)
            problemas = revisar_explicacion(corregido, nota)
            pub = corregido
        except Exception as e:
            print(f"[Drive] la corrección falló: {e}")
    if problemas:
        pub.setdefault("alertas", []).append("Revisión automática: " + " ".join(problemas))
    if str(pub.get("accion_para_quien_empieza", "si")).lower().startswith("n") and not breve:
        pub.setdefault("alertas", []).append(
            "Sin acción para quien empieza un negocio"
            + (f" ({str(pub['razon_accion']).rstrip('. ')})" if pub.get("razon_accion") else "")
            + ". Sale completa porque la elegiste en Drive; si la quieres breve, responde «en corto».")
    return pub


def _corregir_drive(pub: dict, nota: str, problemas: list[str]) -> dict:
    """Segunda vuelta barata: corrige lo que marcó revisar_explicacion sin volver a investigar."""
    base = {k: v for k, v in pub.items() if k not in ("imagenes", "portada", "caption_final", "id", "reel", "alertas")}
    pedido = f"""Este borrador sobre una noticia de la carpeta de Beto tiene estos problemas:
{chr(10).join('- ' + p for p in problemas)}

NOTA DE BETO:
<<<
{nota[:6000]}
>>>
BORRADOR (sus «verificacion» traen lo que se leyó en la fuente oficial):
<<<
{json.dumps(base, ensure_ascii=False)}
>>>
Corrígelo siguiendo este formato:
{FORMATO_DRIVE}
Usa solo datos de la nota, del borrador o de sus citas de verificación; para explicar términos y contexto general
puedes usar conocimiento general, sin inventar cifras, fechas ni artículos. Conserva fuentes y verificacion.
Devuelve SOLO el JSON completo del borrador con el mismo formato."""
    nuevo = _llamar_json(VOZ, pedido, None, max_tokens=8000)
    for k in ("tipo", "origen", "fecha_fuente", "de_drive", "fuentes", "accion_para_quien_empieza", "razon_accion"):
        if k in pub:
            nuevo.setdefault(k, pub[k])
    nuevo["alertas"] = []
    return validar(nuevo)


SIGLA = re.compile(r"(?<![\w/-])[A-ZÁÉÍÓÚÑ]{2,}(?![\w/-])")  # «17/2026-LAG» o «IEBC-004» son claves, no siglas
ROMANO = re.compile(r"^[IVXLCDM]+$")
PALABRAS_MAYUS = {"NO", "SI", "SÍ", "YA", "OJO", "HOY", "ANTES", "AHORA", "DESDE", "HASTA", "SOLO", "TODO", "NADA",
                  "NUEVO", "NUEVA", "MITO", "REALIDAD", "DEPENDE", "VERDADERO", "FALSO", "IMPORTANTE", "AVISO", "FECHA"}
SIGLAS_COMUNES = {"SAT", "IMSS", "RFC", "IVA", "ISR", "DOF", "CFDI", "SHCP", "RESICO", "INFONAVIT", "PTU", "STPS",
                  "LISR", "CFF", "RMF", "MX", "PDF", "SCJN", "UMA", "NSS", "CURP", "PYME", "PYMES", "OK"}

RELLENO = {"aplica", "aplican", "aplicar", "quien", "quienes", "desde", "hasta", "haces", "hacer", "afecta", "cambio",
           "cambia", "cuando", "donde", "tambien", "estos", "estas", "ellos", "mismo", "segun", "puede",
           "pueden", "tiene", "tienen", "sobre", "entre", "porque", "trata", "habla", "refiere", "informo", "nueva",
           "nuevo", "nuevas", "nuevos", "ninguna", "ninguno", "importa", "conviene", "revisar", "negocio", "empieza"}


def _texto_lamina(s: dict) -> str:
    partes = [s.get(k) for k in ("titulo", "subtitulo", "pregunta", "texto", "recuadro", "en_corto")]
    partes += [str(i) for i in (s.get("items") or [])]
    return re.sub(r"\*\*", "", " ".join(str(p) for p in partes if p))


def revisar_explicacion(pub: dict, nota: str) -> list[str]:
    """Chequeo D, sin IA: detecta láminas que solo copian una viñeta de la nota, carruseles cortos y siglas sin
    explicar. Devuelve la lista de problemas en frases que el modelo pueda corregir (vacía si todo bien)."""
    from difflib import SequenceMatcher
    problemas = []
    slides = pub.get("slides", [])
    medias = [s for s in slides if s.get("layout") not in ("portada", "cierre")]
    if len(medias) < 4:
        n = len(medias)
        problemas.append(f"El carrusel tiene {n} lámina{'' if n == 1 else 's'} de contenido; deben ser al menos 4 (qué es, de "
                         "dónde viene, qué cambia, a quién le afecta, qué haces tú).")
    vinetas = [re.sub(r"^[-*\s]+", "", l).strip() for l in nota.splitlines()]
    vinetas = [v for v in vinetas if len(v) > 30 and not v.lower().startswith(("fuente", "http", "#"))]
    copias = 0
    for s in medias:
        for frase in re.split(r"(?<=[.!?])\s+|\n", _texto_lamina(s)):
            if len(frase) > 30 and any(SequenceMatcher(None, frase.lower(), v.lower()).ratio() > 0.85 for v in vinetas):
                copias += 1
                break
    if medias and copias >= max(2, (len(medias) + 1) // 2):
        problemas.append(f"{copias} láminas repiten casi igual una viñeta de la nota; explica qué significa cada dato "
                         "en lugar de copiarlo.")
    # Que aporte contexto: palabras de contenido nuevas (que no están en la nota). La versión de la SCJN que Beto
    # objetó (17 dic) traía ~10; las que aprobó tras pedir más explicación, 25 o más.
    import unicodedata

    def _n(w):
        return "".join(c for c in unicodedata.normalize("NFD", w.lower()) if unicodedata.category(c) != "Mn")
    de_la_nota = {_n(w) for w in re.findall(r"\w{5,}", nota)}
    nuevas = {_n(w) for s in medias for w in re.findall(r"\w{5,}", _texto_lamina(s))} - de_la_nota - RELLENO
    if medias and len(nuevas) < 15:
        problemas.append("El carrusel casi no agrega información a la nota: explica el contexto (de dónde viene, quién "
                         "lo emite, qué pasaba antes) con lo que leíste en la fuente oficial.")
    todo = " ".join(_texto_lamina(s) for s in slides)
    sin_explicar = []
    for sig in dict.fromkeys(SIGLA.findall(todo)):
        if sig in SIGLAS_COMUNES or sig in PALABRAS_MAYUS or ROMANO.match(sig) or len(sig) > 12:
            continue
        explicada = re.search(rf"{re.escape(sig)}\s*\(|\([^)]*{re.escape(sig)}[^)]*\)|{re.escape(sig)}\s*[:—–-]\s", todo)
        if not explicada:
            sin_explicar.append(sig)
    if sin_explicar:
        problemas.append("Explica estas siglas la primera vez que aparecen: " + ", ".join(sin_explicar[:5]) + ".")
    return problemas


TIPOS_RESPALDO = {  # prioridad: emprendimiento (caso = «para quien va empezando»)
    0: "caso",        # lunes: para quien va empezando
    1: "en_corto",    # martes
    2: "paso",        # miércoles: cómo funciona un trámite
    3: "error",       # jueves: error común
    4: "caso",        # viernes: para quien va empezando (sin «Mito o realidad» desde 2 dic 2026)
    5: "checklist",   # sábado: lista para revisar
    6: "en_corto",    # domingo
}


def _cargar_yaml(nombre):
    with open(config.DIR_CONTENIDO / nombre, encoding="utf-8") as f:
        return yaml.safe_load(f)


def plan_del_dia(fecha: date) -> dict | None:
    """Tema fijo del carrusel educativo para esa fecha (contenido/plan_educativo.yaml), o None si no hay plan."""
    try:
        plan = _cargar_yaml("plan_educativo.yaml") or {}
    except FileNotFoundError:
        return None
    dia = plan.get(fecha.isoformat()) or plan.get(fecha)
    if isinstance(dia, dict) and dia.get("tipo") and dia.get("tema"):
        return {"tipo": str(dia["tipo"]), "tema": str(dia["tema"])}
    return None


def tipo_del_dia(fecha: date) -> str:
    plan = plan_del_dia(fecha)
    return plan["tipo"] if plan else TIPOS_RESPALDO[fecha.weekday()]


def redactar_respaldo(tipo: str | None = None, indicaciones: str = "", fecha: date | None = None,
                      solo_pedido: bool = False, tema: str | None = None):
    """Contenido para días sin novedades: siempre con respaldo en fuente oficial verificable.
    Con solo_pedido=True devuelve (pedido, tipo, tema) para mandarlo por lote, sin llamar a la API.
    Si la fecha está en plan_educativo.yaml, usa su tipo y tema (salvo que se pida otro tema, p. ej. al rehacer)."""
    hoy = fecha or estado.ahora().date()
    plan = plan_del_dia(hoy)
    if plan and not tema and (tipo is None or tipo == plan["tipo"]):
        tipo, tema = plan["tipo"], plan["tema"]
    tipo = tipo or TIPOS_RESPALDO[hoy.weekday()]
    tema_fijo = tema
    usados = set(estado.historial()["temas_usados"]) | {
        d["publicacion"].get("tema") for d in estado.pendientes().values() if d.get("publicacion")}
    temas = _cargar_yaml("temas.yaml")
    extra = ""

    if tipo == "calendario":
        cal = _cargar_yaml("calendario.yaml")
        extra = f"""Haz un post «Calendario» con las obligaciones que vencen en los próximos 14 días a partir de
hoy ({hoy.strftime('%d/%m/%Y')}). Usa EXCLUSIVAMENTE esta lista curada (no agregues otras):
{yaml.safe_dump(cal, allow_unicode=True)}
Si el día 17 cae en sábado, domingo o día inhábil, la fecha se recorre al siguiente día hábil: menciónalo
como regla general sin inventar días festivos. Si en 14 días no vence nada, explica «qué viene en el mes»."""
        tema = f"calendario {hoy.isocalendar().week}-{hoy.year}"
    elif tipo == "semana":
        semana = estado.publicados_desde(7)
        resumen = "\n".join(f"- {p['fecha'][:10]} · {p.get('titulo')} · {p.get('fuentes')}" for p in semana if p["tipo"] == "cambio")
        rutinas = "\n".join(f"- {r['fecha']} · {r['titulo']} · {r['url']}" for r in estado.rutinarias_semana())
        bloque_rut = (f"\nIndicadores rutinarios publicados en el DOF esta semana (tipo de cambio, TIIE, UDIS, estímulos a "
                      f"combustibles). Si sirven, dedica UN slide «Indicadores de la semana» con el dato más reciente de cada "
                      f"uno (usa web_fetch en sus URL para leer la cifra; si no puedes leerla, solo menciona que se publicó):\n{rutinas}") if rutinas else ""
        if resumen:
            extra = f"Haz «La semana en un post»: repaso de los cambios publicados esta semana:\n{resumen}{bloque_rut}\nUsa layout lista y cierre; fuente = las fuentes oficiales citadas."
        elif rutinas:
            extra = f"Haz «La semana en un post»: esta semana no hubo cambios normativos relevantes; resume los indicadores.{bloque_rut}\nUsa layout dato o lista y cierre."
        else:
            extra = "Esta semana no hubo cambios relevantes. Haz «Lo que viene»: un adelanto de fechas y procesos próximos (usa calendario.yaml como guía y verifica en fuentes oficiales)."
        tema = f"semana {hoy.isocalendar().week}-{hoy.year}"
    else:
        banco = {"mito": temas["mitos"], "en_corto": temas["conceptos"], "paso": temas["pasos"],
                 "error": temas["errores"], "checklist": temas["checklists"]}.get(tipo, temas["casos"])
        libres = [t for t in banco if t not in usados] or banco
        tema = tema_fijo or libres[0]
        guia = {
            "en_corto": "Explica el concepto como para alguien de primer semestre: qué es, para qué sirve, un ejemplo cotidiano con cifras redondas, y en qué ley o regla está.",
            "mito": "Formato «Mito o realidad»: portada con la creencia, slide layout «mito» con el veredicto, 1-2 slides que expliquen, cierre.",
            "paso": "Formato «Cómo funciona» para quien va empezando: portada con el trámite («Cómo funciona…»; nunca «paso a paso»), luego un slide por paso (layout punto, numerados 01, 02…; 4 a 6 pasos) con lo que debes saber de cada paso: en qué consiste, qué necesitas tener a la mano y en qué fijarte; cierre con el resultado que obtienes. Es una orientación para entender el trámite, no un instructivo exacto: si el trámite cambia según el caso, dilo con naturalidad. Usa los nombres reales de las opciones del portal solo si los verificas en la fuente oficial; si no, descríbelas de forma general.",
            "error": "Formato «Error común» para quien va empezando: portada con el error dicho como lo hace la gente («Facturar con…»), slide de por qué pasa, slide de qué consecuencia tiene (multa, rechazo, recargos: solo lo que esté en la ley, con artículo), slide de cómo evitarlo o corregirlo hoy, cierre. Tono directo y sin regaños, de tú.",
            "checklist": "Formato «Checklist» para quien va empezando: portada «Checklist: …», un slide layout lista con 5 a 7 puntos cortos y accionables (máx. 60 caracteres cada uno), 1 slide que explique el punto más importante, cierre invitando a guardar la publicación.",
            "caso": "Formato «En 30 segundos» (nunca «Resuelve en 30 segundos»), pensado para quien va empezando: muchos jóvenes y personas empiezan a vender o a trabajar por su cuenta por necesidad, sin saber lo fiscal. Háblale directo y sin regaños, de tú. Portada: la pregunta tal como la diría esa persona. Luego 2-3 slides cortos: qué le toca en términos generales (y por qué), lo primero que debe saber para empezar y el error más común que debe evitar. No prometas resolver su caso: la publicación orienta; el caso particular lo ve un profesional, y eso se nota en el tono, sin repetirlo como frase fija. Nada de tecnicismos sin explicar. Si hay cálculo, cifras redondas y aclara que es ilustrativo.",
        }[tipo]
        extra = f"Tema: «{tema}». {guia}"

    pedido = f"""Hoy no hay novedades oficiales relevantes, así que publicamos contenido educativo.
{extra}

Verifica cada dato legal con web_search/web_fetch en fuentes oficiales (ley vigente en diputados.gob.mx,
sat.gob.mx, imss.gob.mx…) y cita en «fuentes» el ordenamiento y artículo con su URL oficial.
Si no puedes verificar un dato, no lo incluyas. Etiqueta de portada sugerida:
calendario→«Calendario», en_corto→«En corto», mito→«Mito o realidad», caso→«En 30 segundos»,
paso→«Cómo funciona», error→«Error común», checklist→«Checklist»,
semana→«La semana». Fecha de portada: «{_fecha_larga(hoy)}».
{('INDICACIONES DEL REVISOR (aplícalas): ' + indicaciones) if indicaciones else ''}
{FORMATO}"""
    if solo_pedido:
        return pedido, tipo, tema
    global TAREA
    TAREA = "redactar_respaldo"
    pub = _llamar_json(VOZ, pedido, _herramientas(usos=2))
    return completar_respaldo(pub, tipo, tema, hoy)


def completar_respaldo(pub: dict, tipo: str, tema: str, fecha: date | str | None = None) -> dict:
    pub["tipo"] = tipo
    pub["tema"] = tema
    if fecha:  # día al que pertenece el educativo: ese día tiene su horario apartado (horarios.py)
        pub["fecha_plan"] = fecha.isoformat() if hasattr(fecha, "isoformat") else str(fecha)
    return validar(pub)


# ------------------------------------------------------------------ 4. control de calidad
LIMITES = {"titulo": 80, "subtitulo": 110, "pregunta": 60, "texto": 300, "recuadro": 160,
           "afirmacion": 110, "en_corto": 170, "fuente": 190, "cifra": 8, "unidad": 30}
LIMITES_PORTADA = {"cifra": 6, "unidad": 26}


def _con_pregunta(caption: str, pregunta: str) -> str:
    """Pregunta directa al final del post (antes del aviso «Resumen informativo»), para generar comentarios y
    saber qué tema repetir. Si ya está, no la duplica."""
    pregunta = re.sub(r"\s+", " ", str(pregunta or "")).strip().strip("«»\"")
    if not pregunta or "💬" in caption:
        return caption
    pregunta = pregunta[:110]
    linea = f"💬 {pregunta} Cuéntanos en los comentarios."
    lineas = caption.splitlines()
    for i, l in enumerate(lineas):
        if l.strip().lower().startswith("resumen informativo"):
            return "\n".join(lineas[:i] + [linea, ""] + lineas[i:]).strip()
    return f"{caption}\n\n{linea}".strip()


def validar(pub: dict) -> dict:
    slides = [s for s in pub.get("slides", []) if isinstance(s, dict) and s.get("layout")]
    if len(slides) < 3:
        raise ValueError("Carrusel con menos de 3 slides")
    if slides[0]["layout"] != "portada":
        raise ValueError("La primera slide debe ser portada")
    if slides[-1]["layout"] != "cierre":
        fuente = (pub.get("fuentes") or [{}])[0].get("nombre", "Fuente oficial")
        slides.append({"layout": "cierre", "en_corto": pub.get("titulo_interno", ""), "fuente": fuente})
    slides = slides[:10]  # Instagram admite hasta 10 imágenes por carrusel
    for s in slides:
        for campo, maximo in LIMITES.items():
            if isinstance(s.get(campo), str) and len(s[campo]) > maximo:
                s[campo] = s[campo][: maximo - 1].rsplit(" ", 1)[0] + "…"
        if s["layout"] == "portada":
            for campo, maximo in LIMITES_PORTADA.items():
                if s.get(campo) and len(str(s[campo])) > maximo:
                    s.pop(campo)  # una cifra recortada no se entiende: mejor portada solo con titular
        if s["layout"] == "lista":
            s["items"] = (s.get("items") or [])[:4]
        if s["layout"] == "calendario":
            s["filas"] = (s.get("filas") or [])[:4]
        if s["layout"] == "mito" and s.get("veredicto") not in ("MITO", "REALIDAD", "DEPENDE"):
            s["veredicto"] = "DEPENDE"
    pub["slides"] = slides
    if not pub.get("fuentes"):
        raise ValueError("Toda publicación necesita al menos una fuente oficial")
    # Las fuentes deben ser de dominios oficiales
    for f in pub["fuentes"]:
        url = f.get("url", "")
        if url and not any(d in url for d in config.DOMINIOS_OFICIALES):
            pub.setdefault("alertas", []).append(f"Fuente no oficial: {url}")
    tags = []
    for t in pub.get("hashtags", []):
        t = "#" + re.sub(r"[^\wáéíóúñÁÉÍÓÚÑ]", "", str(t))
        if len(t) > 2 and t.lower() not in [x.lower() for x in tags]:
            tags.append(t)
    pub["hashtags"] = (tags + ["#DebeSaber"])[:9] if "#DebeSaber" not in tags else tags[:9]
    caption = _con_pregunta(pub.get("caption", "").strip(), pub.get("pregunta_cierre", ""))
    pub["caption"] = caption
    pub["caption_final"] = f"{caption}\n\n{' '.join(pub['hashtags'])}"[:2200]
    return pub


# ------------------------------------------------------------------ historia diaria «¿Verdadero o falso?»
def redactar_vf(usadas: list[str], indicaciones: str = "", fecha: date | None = None, solo_pedido: bool = False):
    """Una afirmación que mucha gente cree (o duda), verificada contra el texto oficial vigente.
    Con solo_pedido=True devuelve el pedido para mandarlo por lote."""
    hoy = (fecha or estado.ahora().date()).strftime("%d/%m/%Y")
    previas = "\n".join(f"- {u}" for u in usadas[-60:]) or "(ninguna)"
    pedido = f"""Hoy es {hoy}. Prepara la historia diaria «¿Verdadero o falso?» de la cuenta.

Elige UNA afirmación corta sobre impuestos, facturación, SAT, IMSS, Infonavit, nómina o contabilidad básica
que estudiantes o personas que empiezan a cumplir suelen creer o dudar (mitos comunes, cifras, plazos, obligaciones).
Alterna: unas veces la respuesta es VERDADERO y otras FALSO. PRIORIDAD: temas para quien empieza un negocio o
emprendimiento (alta en el RFC, régimen, e.firma, primeras facturas, declaraciones, obligaciones del primer mes,
vender por redes, primer empleado). Prefiere también temas útiles en estas fechas.

NO repitas ni parafrasees estas afirmaciones ya usadas:
{previas}

OBLIGATORIO: antes de responder, abre con web_fetch el texto oficial vigente (ley en diputados.gob.mx, RMF en
sat.gob.mx o dof.gob.mx, etc.) y confirma la respuesta. Si no puedes confirmarla con el texto, elige otra afirmación.
{('Indicaciones del revisor: ' + indicaciones) if indicaciones else ''}

Devuelve SOLO este JSON:
{{"afirmacion": "máx. 110 caracteres, en primera persona o coloquial; marca con **asteriscos** 1 a 3 palabras clave",
  "veredicto": "VERDADERO" | "FALSO",
  "explicacion": "máx. 230 caracteres, clara para un estudiante; marca con **asteriscos** la idea clave; sin consejos personalizados",
  "fuente": "ley o regla y artículo, máx. 60 caracteres (p. ej. «Ley del ISR, art. 150»)",
  "url": "URL oficial que abriste",
  "cita": "fragmento textual corto (máx. 25 palabras) del texto oficial que lo respalda",
  "notas_para_revisor": "dudas, vigencia o matices que el revisor debe comprobar"}}"""
    if solo_pedido:
        return pedido
    global TAREA
    TAREA = "historia"
    h = _llamar_json(VOZ, pedido, _herramientas(busqueda=True, lectura=True, usos=2), max_tokens=3000)
    return validar_vf(h)


def validar_vf(h: dict) -> dict:
    if h.get("veredicto") not in ("VERDADERO", "FALSO"):
        raise ValueError("La historia no trae veredicto VERDADERO o FALSO")
    for campo, maximo in (("afirmacion", 130), ("explicacion", 260), ("fuente", 80)):
        if len(str(h.get(campo, ""))) > maximo:
            raise ValueError(f"El campo {campo} es demasiado largo para la historia")
    return h


# ------------------------------------------------------------------ ajustes del revisor sin volver a investigar
def ajustar(pub: dict, indicaciones: str) -> dict:
    """Aplica las indicaciones del revisor sobre el borrador existente, sin búsquedas ni lecturas nuevas.
    Si la indicación pide datos que el borrador no tiene, el modelo lo dice en notas_para_revisor."""
    global TAREA
    TAREA = "ajustar"
    base = {k: v for k, v in pub.items() if k not in ("imagenes", "portada", "caption_final", "id", "reel")}
    pedido = f"""Este es un borrador ya verificado contra su fuente oficial:
<<<
{json.dumps(base, ensure_ascii=False)}
>>>
Aplica SOLO estas indicaciones del revisor: {indicaciones}
Reglas: no agregues datos que no estén en el borrador o en sus citas de verificación; si la indicación requiere un dato
nuevo, déjalo fuera y explícalo en notas_para_revisor. Conserva fuentes y datos_a_verificar.
Devuelve SOLO el JSON completo del borrador con el mismo formato."""
    nuevo = _llamar_json(VOZ, pedido, None, max_tokens=8000)
    for k in ("tipo", "origen", "fecha_fuente", "tema", "fecha_plan"):
        if k in pub:
            nuevo[k] = pub[k]
    return validar(nuevo)


def guion_video(pub: dict, indicaciones: str = "") -> list[dict]:
    """Guion corto para el video llamativo (Reel/TikTok): 7–9 pantallas de 4 s. Usa el modelo barato y solo
    datos que ya están en el carrusel. Si falla, lanza el error y preparar() usa el reel clásico de láminas
    (T-2026-054: el antiguo guion de respaldo solo copiaba las preguntas de las láminas y dejaba ** visibles)."""
    import json as _j
    contenido = _j.dumps([{k: v for k, v in s.items() if k != "layout"} for s in pub.get("slides", [])],
                         ensure_ascii=False)[:6000]
    con_voz = bool(pub.get("con_voz"))
    campo_voz = (', "voz": "…"' if con_voz else "")
    regla_voz = ("""- "voz": lo que dice la voz en off en esa pantalla. Frase natural y hablada, de 6 a 20 palabras, que diga lo mismo
  que el texto en pantalla. Cantidades como se dicen («dos mil pesos»). Sin asteriscos ni emojis.
""" if con_voz else "")
    extra = f"\nINDICACIONES DE BETO PARA EL VIDEO (aplícalas): {indicaciones}\n" if indicaciones else ""
    pedido = f"""Convierte este carrusel en el guion de un video vertical para TikTok/Reels de 7 a 9 pantallas.
Cada pantalla dura 4 segundos: el texto debe leerse cómodo en ese tiempo.

Reglas:
- Pantalla 1 = GANCHO: máximo 7 palabras, una pregunta o alerta que haga que alguien que va empezando un negocio
  se detenga (p. ej. «¿Vendes y NO estás en el SAT?»). Nada de logos ni títulos formales.
- Pantallas intermedias: UNA idea cada una, máximo 12 palabras, con el DATO (qué cambia, desde cuándo, a quién le
  aplica, qué se hace). Nunca una pantalla que sea solo una pregunta o un título de sección («¿A quién le afecta?»).
  Puedes poner "etiqueta" corta (máx. 10 caracteres, mayúsculas): PASO 1, PASO 2, OJO, DATO, LISTO, CLAVE…
- Última pantalla: cierre que invite a guardar o seguir (p. ej. «Guárdalo y síguenos»), sin prometer otra parte.
- Marca con UN asterisco a cada lado (*así*) 1 o 2 palabras clave por pantalla. Nunca dobles asteriscos.
- Usa SOLO datos que estén en el carrusel; no inventes cifras, plazos ni requisitos. Sin emojis ni URLs largas.
{regla_voz}{extra}
Carrusel:
{contenido}

Responde SOLO con el arreglo JSON, sin texto antes ni después: [{{"texto": "…", "etiqueta": ""{campo_voz}}}, …]"""
    global TAREA
    TAREA = "guion_video"
    g = _llamar_json(VOZ, pedido, max_tokens=4000, modelo=config.MODELO_SIMPLE)
    if isinstance(g, dict):  # a veces el modelo envuelve el arreglo: {"pantallas": [...]}
        g = next((v for v in g.values() if isinstance(v, list)), [])
    g = [{"texto": re.sub(r"\*{2,}", "*", str(x["texto"])).strip(), "etiqueta": str(x.get("etiqueta") or "")[:12].upper(),
          "voz": str(x.get("voz") or "").replace("*", "").strip()}
         for x in g if isinstance(x, dict) and str(x.get("texto", "")).strip()]
    if not 5 <= len(g) <= 12:
        raise ValueError(f"guion con {len(g)} pantallas")
    return g
