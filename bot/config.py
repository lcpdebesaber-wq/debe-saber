"""Configuración central. Los valores secretos llegan como variables de entorno (GitHub Secrets)."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# --- Marca ---
MARCA = "Debe Saber"
USUARIO_IG = os.environ.get("USUARIO_IG") or "@debesaber.mx"

# --- Voz de los videos (Reel = TikTok), desde el 4 dic 2026 ---
# VOZ_VIDEOS: openai (principal, con Piper de respaldo) · piper · no (solo música)
VOZ_VIDEOS = (os.environ.get("VOZ_VIDEOS") or "openai").strip().lower()
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "").strip()
OPENAI_TTS_MODELO = os.environ.get("OPENAI_TTS_MODELO") or "gpt-4o-mini-tts"
OPENAI_VOZ = os.environ.get("OPENAI_VOZ") or "marin"  # elegida por Beto el 7 dic (muestra C)

# --- Claude (redacción) ---
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
MODELO = os.environ.get("MODELO_CLAUDE") or "claude-sonnet-5-5"
# Modelo económico para tareas simples (calificar relevancia, ajustes de redacción sin investigar)
MODELO_SIMPLE = os.environ.get("MODELO_SIMPLE") or "claude-haiku-5-5"
# Precios USD por millón de tokens (para el reporte de consumo; ajústalos si cambian)
PRECIOS = {"claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (1.0, 5.0)}
PRECIO_BUSQUEDA = 0.01  # USD por búsqueda web
# Límite de texto por página leída con web_fetch (tokens)
MAX_TOKENS_LECTURA = int(os.environ.get("MAX_TOKENS_LECTURA") or 7000)
# Noticias de Drive: lecturas/búsquedas oficiales permitidas para dar contexto (dic 2026: ~0.05–0.10 USD extra por noticia)
USOS_FUENTE_DRIVE = int(os.environ.get("USOS_FUENTE_DRIVE") or 3)
# Consultas por lote (50 % más baratas) para la historia y el post educativo del día siguiente
USAR_LOTES = (os.environ.get("USAR_LOTES") or "si").lower() not in ("no", "0", "false")
# Horas de revisión de novedades (DOF y sitios oficiales), hora de México
# Noticias desde la carpeta de Google Drive (id de la carpeta, compartida con enlace). Si está configurada,
# ya no se buscan novedades en el DOF ni en sitios oficiales: solo se publica lo que llega a la carpeta.
DRIVE_CARPETA = os.environ.get("DRIVE_CARPETA", "").strip()
MINUTOS_ENTRE_NOTICIAS = int(os.environ.get("MINUTOS_ENTRE_NOTICIAS") or "30")
HORAS_REVISION = [h.strip() for h in (os.environ.get("HORAS_REVISION") or "08:00,16:00").split(",") if h.strip()]
WEB_SEARCH_TOOL = os.environ.get("WEB_SEARCH_TOOL") or "web_search_20260318"
WEB_FETCH_TOOL = os.environ.get("WEB_FETCH_TOOL") or "web_fetch_20260318"

# Solo fuentes oficiales: la página es un faro que remite a la fuente primaria.
DOMINIOS_OFICIALES = [
    "dof.gob.mx",
    "www.dof.gob.mx",
    "sidof.segob.gob.mx",
    "sat.gob.mx",
    "gob.mx",
    "imss.gob.mx",
    "infonavit.org.mx",
    "prodecon.gob.mx",
    "scjn.gob.mx",
    "diputados.gob.mx",
    "banxico.org.mx",
    "inegi.org.mx",
    "cinif.org.mx",
]

# Dependencias del DOF que nos interesan (coincidencia por texto, sin acentos, en mayúsculas)
DEPENDENCIAS_DOF = [
    "HACIENDA Y CREDITO PUBLICO",
    "SERVICIO DE ADMINISTRACION TRIBUTARIA",
    "INSTITUTO MEXICANO DEL SEGURO SOCIAL",
    "INSTITUTO DEL FONDO NACIONAL DE LA VIVIENDA",
    "TRABAJO Y PREVISION SOCIAL",
    "COMISION NACIONAL DE LOS SALARIOS MINIMOS",
    "PROCURADURIA DE LA DEFENSA DEL CONTRIBUYENTE",
    "BANCO DE MEXICO",
    "INSTITUTO NACIONAL DE ESTADISTICA",
    "SUPREMA CORTE",
    "TRIBUNAL FEDERAL DE JUSTICIA ADMINISTRATIVA",
    "ECONOMIA",
]
PALABRAS_CLAVE_DOF = [
    "FISCAL", "TRIBUT", "IMPUESTO", "ISR", "IVA", "IEPS", "MISCELANEA", "CFDI",
    "ESTIMULO", "CONTRIBUY", "SEGURO SOCIAL", "CUOTAS", "SALARIO", "UMA",
    "UNIDAD DE MEDIDA Y ACTUALIZACION", "INPC", "RECARGOS", "DECRETO", "ADUAN",
    "COMERCIO EXTERIOR", "INFONAVIT", "PTU", "REPSE", "LEY DE INGRESOS",
]

# Publicaciones rutinarias del DOF (tipo de cambio, TIIE, UDIS…): no se publican.
RUTINARIAS_DOF = [
    "TIPO DE CAMBIO",
    "TASAS DE INTERES INTERBANCARIAS", "TASA DE INTERES INTERBANCARIA", "TIIE",
    "UNIDAD DE INVERSION",
    "ESTIMULOS FISCALES A LA GASOLINA", "ESTIMULO FISCAL A LA GASOLINA",
    "ESTIMULOS FISCALES APLICABLES A LA ENAJENACION DE GASOLINAS",
    "CUOTAS COMPLEMENTARIAS", "CUOTAS DISMINUIDAS",
    "COSTO DE CAPTACION", "COSTO PORCENTUAL PROMEDIO",
]

# --- DOF (servicio oficial SIDOF) ---
SIDOF_BASES = [
    "https://sidof.segob.gob.mx/dof/sidof",
    "https://sidofqa.segob.gob.mx/dof/sidof",
]

# --- Publicación ---
MAX_PUBLICACIONES_DIA = int(os.environ.get("MAX_PUBLICACIONES_DIA") or "3")
RELEVANCIA_MINIMA = int(os.environ.get("RELEVANCIA_MINIMA") or "4")  # escala 1-5
HORAS_VIGENCIA_BORRADOR = 14  # si no apruebas en este tiempo, el borrador caduca
MINUTOS_ESCUCHA = int(os.environ.get("MINUTOS_ESCUCHA") or "8")  # cuánto escucha Telegram cada revisión

# --- Telegram (aprobación con un clic) ---
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

# --- Instagram (API de Instagram con inicio de sesión unificado de Meta) ---
# El token de usuario del sistema que genera el panel de Meta (empieza con «EA…») no caduca
# y se usa con graph.facebook.com. Si algún día usas un token de inicio de sesión de Instagram
# (empieza con «IG…»), cambia la variable IG_API a https://graph.instagram.com/v26.0
IG_USER_ID = os.environ.get("IG_USER_ID", "").strip()
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
# Token aparte (de Página, no caduca) con el permiso instagram_manage_insights, solo para estadísticas
IG_INSIGHTS_TOKEN = os.environ.get("IG_INSIGHTS_TOKEN", "").strip()
IG_API = os.environ.get("IG_API") or "https://graph.facebook.com/v26.0"
# Página de Facebook (opcional): si FB_PAGE_ID está vacío, solo se publica en Instagram
FB_PAGE_ID = os.environ.get("FB_PAGE_ID", "").strip()
FB_PAGE_TOKEN = os.environ.get("FB_PAGE_TOKEN", "").strip()
# Interruptor: FACEBOOK_ACTIVO=no pausa todo lo de Facebook (publicar, Reels y moderar) sin borrar la configuración
FACEBOOK_ACTIVO = (os.environ.get("FACEBOOK_ACTIVO") or "si").lower() not in ("no", "0", "false", "pausa")
# Vigilancia de novedades: DOF cada N minutos (sin costo de IA); otros sitios oficiales cada N horas (usa IA)
MINUTOS_DOF = int(os.environ.get("MINUTOS_DOF") or 20)
HORAS_WEB = float(os.environ.get("HORAS_WEB") or 3)
# Historia diaria «¿Verdadero o falso?»: se prepara por la mañana y sale a esta hora (si la apruebas)
HISTORIA_ACTIVA = (os.environ.get("HISTORIA_ACTIVA") or "no").lower() not in ("no", "0", "false")
HORA_HISTORIA = os.environ.get("HORA_HISTORIA") or "19:00"
HORA_PREPARAR_HISTORIA = os.environ.get("HORA_PREPARAR_HISTORIA") or "08:00"
# Reels: se generan con cada borrador y se publican junto con el carrusel
# TikTok (Content Posting API). Mientras la app no esté auditada, TikTok solo permite publicar en privado.
TIKTOK_CLIENT_KEY = os.environ.get("TIKTOK_CLIENT_KEY", "").strip()
TIKTOK_CLIENT_SECRET = os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()
TIKTOK_ACTIVO = (os.environ.get("TIKTOK_ACTIVO") or "si").lower() not in ("no", "0", "false", "pausa")
TIKTOK_PRIVACIDAD = os.environ.get("TIKTOK_PRIVACIDAD") or "SELF_ONLY"
# manual: el bot te manda el video y el texto para que lo subas tú (cuenta pública, mientras no aprueban la auditoría).
# api: lo sube el bot con la ficha de privacidad (requiere la auditoría para publicar en público).
TIKTOK_MODO = (os.environ.get("TIKTOK_MODO") or "manual").lower()
TIKTOK_REDIRECT = os.environ.get("TIKTOK_REDIRECT") or "https://lcpdebesaber-wq.github.io/debe-saber/tiktok.html"
REELS = (os.environ.get("REELS") or "si").lower() not in ("no", "0", "false")
# Sello de la fuente oficial en cada lámina y pantalla de video («DOF · 03 dic 2026»). Aprobado por Beto el 4 dic 2026;
# se puede apagar con la variable SELLO_FUENTE=no.
SELLO_FUENTE = (os.environ.get("SELLO_FUENTE") or "si").lower() in ("si", "sí", "1", "true")
REEL_EN_FEED = (os.environ.get("REEL_EN_FEED") or "no").lower() in ("si", "sí", "1", "true")

# --- Imágenes públicas: Instagram descarga las fotos desde una URL pública ---
# Por defecto, los JPG se guardan en el propio repositorio (público) y se sirven desde GitHub.
GITHUB_REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "usuario/debe-saber")
RAMA = os.environ.get("RAMA_MEDIA", "main")
URL_MEDIA = os.environ.get(
    "URL_MEDIA", f"https://raw.githubusercontent.com/{GITHUB_REPOSITORY}/{RAMA}/media"
)

# --- Rutas ---
DIR_ESTADO = RAIZ / "estado"
DIR_MEDIA = RAIZ / "media"
DIR_CONTENIDO = RAIZ / "contenido"
ZONA_HORARIA = "America/Mexico_City"
