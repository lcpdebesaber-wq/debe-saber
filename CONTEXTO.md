# Debe Saber — Contexto completo del proyecto

> **Para quien retome el proyecto (persona o IA): lee este archivo primero.** Reúne qué es Debe Saber, cómo
> funciona el bot, qué está configurado, qué se decidió y por qué, y qué sigue pendiente.
> Última actualización manual: **28 de diciembre de 2026** (revisión semanal de AG40).
>
> **Documento vivo:** se mantiene al día de tres formas.
> 1. Claude lo actualiza en el mismo commit de cada cambio (regla en `CLAUDE.md`).
> 2. El bot reescribe cada domingo la sección «Estado actual (automático)», sin IA y sin costo.
> 3. La revisión semanal de los lunes comprueba que todo coincida con la realidad y corrige lo que no.
>
> El día 1 de cada mes el bot manda una copia por Telegram, como respaldo fuera de GitHub y para subirla al
> proyecto «Debe Saber» de Claude.
>
> ⚠️ **Este repositorio es PÚBLICO.** Aquí nunca van tokens, contraseñas, claves, correos personales ni el ID de
> la carpeta de Drive. Esos datos viven en *GitHub → Settings → Secrets and variables → Actions*.

---

## 1. Qué es

- **Debe Saber** (Instagram **@debesaber.mx**, TikTok de la misma marca) es una cuenta automatizada de
  **información fiscal y contable de fuentes oficiales** (SAT, DOF, SHCP, SCJN, IMSS, etc.).
- **Dueño:** Beto.
  Trabaja en español.
- **Público objetivo (prioridad desde el 2 dic 2026):** personas que **empiezan un negocio o emprendimiento**,
  muchas veces por necesidad y sin saber lo fiscal (vender por redes, comida desde casa, servicios a domicilio…),
  además de estudiantes de contaduría.
- **Meta:** crecer y **monetizar**. El plan está en el Claude Doc «Debe Saber — Plan propio de crecimiento y
  monetización»: lista de correo → guía de declaración anual (preventa en marzo, venta en abril de 2027) → curso →
  pagos de plataformas (TikTok pide 10 mil seguidores, videos de 1 min o más) → patrocinios.
- **Principio editorial:** solo información con respaldo oficial. Todo es «resumen informativo, no asesoría».
  Nada sale sin la aprobación de Beto en Telegram (excepción histórica corregida: ver bitácora del 1 dic).

## 2. Cómo funciona (vista general)

```
           ┌─────────────────────── GitHub Actions (repo lcpdebesaber-wq/debe-saber) ───────────────────────┐
Drive  ──► │ revisar.yml: «Bot en escucha (continuo)», rondas de ~15 min, de 6:30 a 22:30 hora de México  │
(noticias) │   • revisa la carpeta de Drive (sin IA) → pregunta en Telegram «¿La desarrollo?»               │
Telegram ◄►│   • atiende botones y respuestas de Beto                                                       │
           │   • prepara el carrusel educativo del día (12:00 entre semana, 8:30 fin de semana)             │
           │   • publica lo programado (Instagram: carrusel + Reel; TikTok: paquete para subir a mano)      │
           │   • modera comentarios (cada 30 min) y mide estadísticas (diario)                              │
           │ facebook.yml: «Tareas manuales» (input `comando`)                                              │
           └─────────────────────────────────────────────────────────────────────────────────────────────────┘
Estado: carpeta estado/ (JSON) y media/ (imágenes y videos) dentro del propio repo; el bot las guarda con bot/guardar.sh
```

### Flujo de una noticia (desde el 1–3 dic 2026)

1. Beto deja la noticia en la carpeta de Google Drive **«Noticias fiscales»** (cuenta de Google de Debe Saber).
   Formato habitual: un archivo `.md` por revisión con noticias numeradas (`## 1. Título`, texto y
   «Fuente oficial: URL»). También acepta PDF, Word y Google Docs.
2. El bot lista la carpeta (sin gastar tokens), separa las noticias y por cada una nueva pregunta en Telegram:
   **«¿La desarrollo?» → [📝 Desarrollar] [✋ No]**. Si ya se publicó algo igual, lo advierte (🔁).
3. **Desde el 17 dic:** con **Desarrollar**, la nota de Beto dice qué noticia es y qué destacar, y Claude **lee la
   fuente oficial** (en dominios oficiales, hasta 2 lecturas y 2 búsquedas, `USOS_FUENTE_DRIVE`) para explicar el
   contexto. Formato fijo de 6 o 7 láminas (`editor._redactar_drive`): qué es y quién lo emite → de dónde viene →
   qué cambia (antes/ahora) → a quién le afecta → qué haces tú o qué vigilar → cierre. Sin «En corto» automático:
   solo si Beto responde «en corto». Un chequeo sin IA (`editor.revisar_explicacion`) pide una segunda versión si
   hay menos de 4 láminas de contenido, si las láminas copian la nota o si quedan siglas sin explicar (una corrección
   sin herramientas, `_corregir_drive`); si persiste, llega con aviso. «Rehacer» con «explica más / contexto / origen…» vuelve a leer la fuente (ya no solo reacomoda).
   Plantilla opcional de la nota: `docs/plantilla-noticia-drive.md`. Lo de abajo describe las demás fuentes.
   Antes (hasta el 16 dic): Claude redactaba el carrusel **solo con el texto del archivo** (sin buscar en internet) y el
   bot genera las imágenes y el video. **Formato fijo de noticia (desde el 4 dic):** portada con el cambio y la
   fecha → qué cambió y cuándo → ¿a quién le afecta? (primero quien tiene o empieza un negocio) → **¿Qué haces tú?**
   (acción y fecha límite, según la fuente) → cierre. Si la noticia no pide ninguna acción a quien empieza un
   negocio, el borrador llega con el aviso ⚠️ «Sin acción para quien empieza un negocio» para que Beto decida
   (descartar o pedir versión «En corto»). Llega como **borrador** con [✅ Publicar] [🔁 Rehacer] [🗑 Descartar]
   (o se responde al mensaje con correcciones).
4. Al aprobar, toma el siguiente horario libre (o sale ya con **⚡ Publicar ahora**).
5. Se publica en Instagram: **carrusel + Reel**, y un **comentario con el enlace a la fuente oficial** (solo noticias).
6. Llega a Telegram el **paquete para TikTok**: el video, el texto listo para copiar y el botón **✅ Ya lo subí**.

### Piezas hechas fuera del bot (`externas/`, desde el 4 dic)

- Para carruseles o Reels hechos a mano o con Claude (fuera del bot): se crea `externas/<fecha-tema>/` con las
  láminas `01.jpg`, `02.jpg`… (JPG 1080×1350), `reel.mp4` opcional y un `pieza.json` (`tipo`, `titulo_interno`,
  `caption`, `hashtags`, `fuentes`, `textos_alt`, `notas_para_revisor` y, opcional, `programar_para` en formato
  `2026-12-05T13:00-06:00`).
- En la siguiente ronda en horario (o con el comando `importar_externas`), el bot la copia a `media/`, la manda a
  Telegram como **borrador normal** con [✅ Publicar] [🔁 Rehacer] [🗑 Descartar] y la registra para no repetirla
  (`estado/control.json` → `externas`). **Nada sale sin que Beto toque «Publicar».**
- Al aprobar, respeta `programar_para` si sigue libre y en el futuro; si no, toma el siguiente horario libre.
  Se publica igual que lo demás: carrusel + Reel en Instagram y paquete de TikTok por Telegram.
- **Desde el 7 dic:** si `pieza.json` trae `slides` (mismo formato que el editor) y no trae `01.jpg`, el bot la dibuja con su propio diseño, arma el Reel llamativo (sin voz, salvo `"con_voz": true`) a partir de `guion_video` (lista de `texto`, `etiqueta`, `voz`) y la manda a Telegram como borrador normal (sección según `tipo`).
- «Rehacer» no aplica a estas piezas (no las generó el bot): los cambios se piden a Claude.
- Mandar fotos o videos sueltos al chat del bot **no** sirve para aprobarlos: el bot responde «no sé a qué
  borrador corresponde». Por eso existe esta carpeta.

### Carrusel educativo diario (sale SIEMPRE, haya o no noticias; desde el 2 dic)

Llega a las **12:00** entre semana y a las **8:30** en fin de semana, como borrador para aprobar.

| Lun | Mar | Mié | Jue | Vie | Sáb | Dom |
|---|---|---|---|---|---|---|
| Para quien va empezando (`caso`) | En corto (`en_corto`) | Cómo funciona (`paso`) | Error común (`error`) | Para quien va empezando (`caso`) | Checklist (`checklist`) | En corto (`en_corto`) |

- **Plan fijo por fecha (desde el 6 dic):** `contenido/plan_educativo.yaml` dice qué formato y qué tema sale cada
  día. Ese tema sale **ese día**, aunque lleguen noticias, y «Rehacer» conserva el tema. Plan vigente: 6 al 13 dic.
- Sin fecha en el plan, regla anterior: el formato según el día (tabla de arriba) y el tema en orden de las listas
  de `contenido/temas.yaml` (`casos`, `conceptos`, `pasos`, `errores`, `checklists`); la IA toma el primero sin usar.
- De noche (desde las 21:00) se encarga por lotes (Message Batches API, 50 % más barato) un respaldo de reserva
  del tipo que toca al día siguiente.
- **Eliminados (2 dic):** historias de «Verdadero o falso» y carrusel «Mito o realidad». También dejaron de
  publicarse el resumen semanal de los sábados y el calendario de los lunes.

### Horarios de publicación

- Base: entre semana **13:00 y 19:00**, sábado **11:00**, domingo **12:00** (`bot/horarios.py`). Los vigentes los
  fija el ajuste automático en `estado/horarios.json` (desde el 6 dic: entre semana **09:00 y 13:00**).
- **Horario apartado para el educativo (desde el 6 dic):** el primer horario de cada día es del carrusel educativo
  de ese día. Las noticias aprobadas usan los demás horarios; en fin de semana, la hora siguiente de la lista de
  candidatas (sábado 12:00, domingo 13:00). Si el educativo se aprueba cuando ya pasaron los horarios del día, sale
  ese mismo día a los 10 minutos. «⚡ Publicar ahora» no cambia.
- **Reparto en el día (desde el 17 dic):** Beto: «se están encimando las publicaciones… si las dejo para que propongas
  la hora no quiero que se sumen todas a la misma hora, distribuye en el día». Al aprobar, la pieza toma el primer
  horario libre de `horarios.REPARTO` (entre semana 9, 11, 13, 15, 17, 19 y 21 h; sábado 11 a 19 h; domingo 12 a 20 h,
  cada dos horas) más los medidos por el ajuste automático, **separado al menos 110 minutos** de lo programado y de
  lo publicado en las últimas 24 h (`publicado_en`). Cada ronda, `repartir_programados` separa lo que haya quedado
  encimado (ver abajo, «Siempre el mismo día») y avisa en Telegram qué movió. No se mueven: «⚡ Publicar ahora», las horas que
  Beto pide por mensaje (`hora_fija`), las piezas externas con hora elegida ni los educativos.
- **Siempre el mismo día (desde el 17 dic, 13:12):** Beto: «los borradores que apruebe se deben publicar el mismo
  día, tú distribuyes horarios, no se mandan a otro día». Si ya no hay horario del reparto separado 110 min, la pieza
  toma la hora del resto del día (hasta las 22:15) que queda más lejos de las demás; aprobada después de las 22:15,
  sale a los 10 minutos. El reacomodo automático solo separa choques reales (menos de 30 min) dentro del mismo día,
  y trae a hoy lo que con la regla anterior quedó para un día posterior al de su aprobación (`aprobado_en`, o
  `creado` en las anteriores). Solo una hora pedida por Beto puede ser de otro día («muévelo a las 9 mañana»).
- **Ajuste automático:** cada domingo a las 20:00 se recalculan los horarios según el alcance medido (por hora, con
  mínimo 2 muestras) y una semana de cada tres se prueba una hora nueva. Beto pidió que se ajuste **sin preguntarle**.

## 3. Formato visual

- **Marca:** «debe | saber». Colores: tinta `#15191E`, lima `#B8E62E`, lima profundo `#6E9E12`, salvia `#5F7A6A`,
  salvia claro `#A3B2A8`, hueso `#F3F5F2`, blanco. Tipografías: Bricolage Grotesque (títulos) e Inter (texto).
  Las fuentes están en `bot/plantillas/fuentes/`.
- **Carrusel 1080×1350** (`bot/render.py`, `bot/plantillas/slide.html.j2`, `estilos.css`):
  - La portada tiene un color por sección: noticia oscuro, en corto blanco, caso salvia claro, paso salvia, error
    lima, checklist blanco.
  - Las hojas interiores varían por sección y se alternan **por día** (`render.TEMAS` y `tema_de`), para que no se
    vean siempre iguales.
  - El resaltado (`**texto**`) se ve en todos los fondos. Se corrigió el 1 y 2 dic: antes salía verde sobre verde.
- **Video (Reel = TikTok), formato «llamativo» desde el 3 dic** (`bot/reel_llamativo.py`):
  - **Gancho** en el primer cuadro (frase corta con golpe de entrada y sacudida en la palabra clave).
  - **Cada pantalla dura 4 s** (desde el 4 dic; antes 2 s) y lleva una sola idea (máx. 12 palabras). El texto
    entra palabra por palabra.
  - **Diseño rotativo con control** (`bot/diseno_video.py`, registro en `estado/disenos_video.json`): cada video
    combina un color de apertura (oscuro, lima, blanco, salvia, salvia claro), una entrada de palabras (pop,
    deslizar, subir) y un ciclo de colores. Se elige lo menos usado: la apertura no se repite en los últimos 3
    videos, ni la entrada ni el ciclo del anterior. Así no todos empiezan con la pantalla oscura. Al rehacer un
    borrador se conserva su diseño. El mensaje del Reel en Telegram dice qué diseño lleva.
  - El gancho siempre se ve desde el primer cuadro (es la portada en TikTok).
  - Todo va en la **zona segura** de TikTok. Cierre que invita a guardar y seguir.
  - El guion lo escribe `editor.guion_video()` con el modelo barato, usando solo datos del carrusel.
  - Si falla, se usa el reel clásico (`bot/reel.py`), también a **4 s por lámina** y con la apertura del control.
  - **Sin voz por regla (desde el 7 dic, Beto: «quiero que dejes de ponerle voz a los videos, reels etc solo cuaando yo
    te lo pida se hara»):** todos los videos (Reel = TikTok) salen **solo con música y texto, 4 s por pantalla**. La voz
    solo se pone cuando Beto la pide para una pieza concreta: en la pieza, `"con_voz": true` (en `pieza.json` o en la
    publicación). `reel_llamativo.renderizar(..., con_voz=False)` es el valor por omisión. El Reel de lanzamiento del
    7 dic («¿Te pidieron factura?», 19:00) se quedó con voz porque ya estaba hecho; la regla aplica de ahí en adelante.
  - **Voz en off cuando se pide (`bot/narracion.py`):** de **OpenAI TTS**
    (modelo `gpt-4o-mini-tts`, voz `marin` desde el 7 dic (antes `coral`), indicaciones de tono conversado, 12 % más rápida y respiro de 0.25 s entre frases, español de México; si el modelo se retira usa `tts-1`). El guion trae un
    campo `voz` por pantalla (frase hablada con los mismos datos) y **cada pantalla dura lo que dura su frase** + 0.45 s
    (mínimo 2 s): la sincronía es exacta, sin transcribir. La música queda de fondo muy baja.
  - Respaldo: si OpenAI falla (con la clave puesta), Piper; si también falla, el video sale con música como antes.
    **Sin el secreto `OPENAI_API_KEY` los videos salen sin voz** (no con Piper). Clave puesta y probada el 5 dic
    (comando `probar_voz`: 5 pistas, 25 s, OpenAI).
  - Costo aproximado: ~1.5 ¢ USD por minuto de voz, ~1 USD al mes. El conteo de caracteres va en `estado/voz.json`
    y sale en el reporte de consumo de los domingos.
  - Variables opcionales: `VOZ_VIDEOS` (`openai`, `piper` o `no`), `OPENAI_VOZ`, `OPENAI_TTS_MODELO`.
- **Pregunta de cierre (desde el 4 dic):** cada post lleva al final de la leyenda una pregunta directa para quien
  empieza un negocio («💬 ¿Ya activaste tu Buzón Tributario? Cuéntanos en los comentarios.»), también en el texto de
  TikTok. Por eso los carruseles educativos ya **no se cierran a comentarios** (siguen moderados). Si un comentario
  parece pedir asesoría personal, el aviso de Telegram trae una respuesta sugerida para copiar (no se responde sola).
- **Sello de la fuente en pantalla (aprobado el 4 dic, ACTIVO):** etiqueta «FUENTE DOF · 03 dic 2026» arriba de cada
  lámina, junto al contador, y abajo de la zona de texto en cada pantalla del video. Se apaga con la variable
  `SELLO_FUENTE=no`. Muestra de referencia: `muestras/ejemplo_sello.json` (noticia STPS ya publicada; no reenviar).
- **Leyendas:** texto con fuentes. En TikTok el texto es corto, con hashtags propios y sin enlaces («Fuente oficial
  en el perfil de Instagram»).

## 4. Plataformas y cuentas

| Plataforma | Estado | Notas |
|---|---|---|
| **Instagram** @debesaber.mx | Activo | Publica con la **API de Meta** usando el **token de la Página** (no caduca), derivado de `IG_INSIGHTS_TOKEN`. Si falla por permisos, renueva y luego usa `IG_ACCESS_TOKEN` (que hoy está inválido; no hace falta). |
| **Facebook** (Página «Información en corto») | **En pausa** (`FACEBOOK_ACTIVO=no`) | No activar sin que Beto lo pida. |
| **TikTok** | Cuenta **pública**, subida **manual** (`TIKTOK_MODO=manual`) | La app está en auditoría. Mientras tanto el bot manda el video y el texto por Telegram y Beto lo sube desde el teléfono con un sonido en tendencia. Cuando aprueben: cambiar las claves de producción, volver a autorizar, `TIKTOK_MODO=api` y `TIKTOK_PRIVACIDAD=PUBLIC_TO_EVERYONE`. Las historias no van a TikTok. |
| **Telegram** | Bot @debesaber_revision_bot | Es el centro de aprobación. **No** conectar ese token a ningún otro servicio: le robaría los mensajes al bot. |
| **Google Drive** | Carpeta «Noticias fiscales» compartida «cualquiera con el enlace: lector» | El ID está en la variable `DRIVE_CARPETA`. No poner aquí el enlace. |
| **Meta Business** | Portafolio «Debe Saber»; Instagram vinculado a la Página el 30 nov | App de Meta «Debe Saber», en modo desarrollo. |

### Meta: cosas que aprendimos (¡importante!)

- Meta **bloquea la cuenta de desarrollador por «actividad inusual»** si se hacen muchas pruebas o cambios
  seguidos. Pasó el 30 nov y el 2 dic. Síntoma: «API access blocked» en todas las claves.
- Solución: Beto entra a developers.facebook.com → **Confirmar cuenta** (códigos y CAPTCHA, solo él). A los
  ~10 min vuelve a funcionar. Diagnóstico rápido: comando `diagnostico_tokens`.
- **Regla:** evitar pruebas y cambios de configuración en Meta salvo que sea necesario.

## 5. Configuración (nombres, sin valores)

**Secretos** (GitHub → Secrets): `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` (voz de los videos), `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`, `IG_ACCESS_TOKEN`,
`IG_INSIGHTS_TOKEN`, `FB_PAGE_TOKEN`, `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, y los que requiera `token.yml`.

**Variables** (GitHub → Variables): `DRIVE_CARPETA`, `FACEBOOK_ACTIVO=no`, `FB_PAGE_ID`, `USUARIO_IG=@debesaber.mx`
(y opcionales: `VOZ_VIDEOS`, `OPENAI_VOZ`, `OPENAI_TTS_MODELO`, `TIKTOK_ACTIVO`, `TIKTOK_MODO`, `TIKTOK_PRIVACIDAD`, `HISTORIA_ACTIVA`, `REELS`, `USAR_LOTES`…).

**Valores por defecto relevantes** (`bot/config.py`):
- Modelos: redacción `claude-sonnet-5-5`, tareas simples `claude-haiku-5-5`.
- Lotes nocturnos activos. Reels activos.
- Historias **desactivadas** (`HISTORIA_ACTIVA=no`). TikTok en modo `manual`.
- 30 min entre noticias.
- `MAX_TOKENS_LECTURA=7000` (bajado el 1 dic para ahorrar).
- `SELLO_FUENTE=si` (sello de la fuente en pantalla, activo desde el 4 dic).

**Workflows** (`.github/workflows/`):
- `revisar.yml`: el bot continuo. Se reprograma solo; tiene además un cron cada 30 min como respaldo.
- `facebook.yml`: **Tareas manuales**, con el input `comando`.
- `generar.yml`: generar borradores a mano.
- `token.yml`: renovar el token de Instagram.

La instalación (ffmpeg y Playwright) reintenta 3 veces.

**Comandos de «Tareas manuales»:**
- Pruebas: `probar_metricas`, `probar_drive`, `probar_tiktok`, `probar_videos`, `probar_facebook`.
- Diagnóstico: `diagnostico_tokens` (validez y permisos de las claves de Meta, sin mostrarlas), `diagnostico_meta`.
- Generar contenido:
  - `respaldo_hoy`: prepara ya el educativo del día.
  - `noticias_drive`.
  - `probar_voz`: manda a Telegram un video corto de prueba con la voz real (no publica; ~1 centavo).
  - `importar_externas`: manda ya a Telegram las piezas nuevas de `externas/`.
  - `historia_emprendimiento`.
  - `muestra_voz`.
- Otros:
  - `fuentes_pendientes`: agrega el comentario con la fuente a noticias recientes que no lo tengan.
  - `actualizar_contexto`: reescribe ya la sección «Estado actual (automático)» y manda la copia por Telegram.
  - `comentarios_videos`, `facebook_anteriores`, `sin_comentarios`, `refrescar_token`, `chat_id`, `demo`.

Se lanzan desde GitHub (Actions → Tareas manuales → Run workflow) o con
`gh api -X POST repos/lcpdebesaber-wq/debe-saber/actions/workflows/facebook.yml/dispatches -f ref=main -f "inputs[comando]=…"`.

## 6. Mapa del código

| Archivo | Qué hace |
|---|---|
| `bot/main.py` | Orquestación: ciclo, preparar/publicar, Drive, piezas externas, respaldo diario, acciones de Telegram, comandos |
| `externas/` | Piezas terminadas fuera del bot, pendientes de importar como borrador |
| `bot/editor.py` | Prompts y llamadas a Claude: redactar noticia y respaldo, guion de video, calificar, consumo |
| `bot/drive.py` | Leer la carpeta pública de Drive, separar noticias, deduplicar |
| `bot/render.py` + `bot/plantillas/` | Imágenes del carrusel (HTML → Playwright), paletas por sección y día |
| `bot/reel_llamativo.py` | Video vertical nuevo (gancho, 4 s por pantalla) |
| `bot/diseno_video.py` | Control de diseños de video: elige apertura, entrada y ciclo sin repetir (`estado/disenos_video.json`) |
| `bot/reel.py`, `bot/video.py` | Video clásico (respaldo) y composición con ffmpeg |
| `bot/instagram.py` | API de Meta: publicar, comentar, token de Página con respaldo |
| `bot/metricas.py` | Estadísticas (alcance, guardados, compartidos, seguidores) y ajuste de horarios |
| `bot/comentarios.py` | Moderación de spam en Reels y carruseles con comentarios abiertos |
| `bot/telegram.py` | Mensajes, botones, bitácora (`estado/bitacora.json`) |
| `bot/tiktok.py`, `bot/tiktok_ficha.py` | API de TikTok (modo api) y paquete manual |
| `bot/lote.py` | Encargos nocturnos por lotes (50 % más barato) |
| `bot/horarios.py` | Horarios y huecos libres |
| `bot/narracion.py` | Voz en off de los videos: OpenAI TTS por pantalla, respaldo Piper, mezcla con la música |
| `bot/voz.py` | Voz con Piper (respaldo de la narración) |
| `contenido/temas.yaml` | Listas de temas por formato (el orden = la prioridad) |
| `estado/*.json` | Memoria del bot: pendientes, historial, métricas, bitácora, Drive, consumo… |
| `docs/` | Sitio público en GitHub Pages: términos, privacidad, página de autorización de TikTok |

## 7. Costos (API de Claude)

- **Consumo medido:** 1 a 2 USD al día antes de los recortes del 1 dic.
- **En qué se gasta más:**
  - el respaldo educativo, sobre todo por leer leyes;
  - la búsqueda en sitios oficiales (desapareció con Drive);
  - la redacción de noticias.
- **Lo que no cuesta tokens:**
  - revisar Drive;
  - el guion del video: menos de un centavo, con el modelo barato.
- **Reporte:** llega a Telegram cada domingo a las 20:00, junto con las estadísticas.
- **Saldo (acuerdo del 5 dic):** sin recarga automática ni límite nuevo; Beto decide cada recarga. La API no informa el saldo, así que Beto lo registra con «saldo 25» en Telegram y el bot lo estima restando lo que gasta (`main.registrar_saldo`). Si el estimado queda por debajo del día más caro de la última semana (mínimo 1.5 USD), avisa una vez al día que puede no alcanzar para mañana (`main.aviso_saldo_si_toca`). «saldo» solo da el estimado.
- **Regla acordada (3 dic):** antes de hacer algo que genere un costo alto, Claude avisa con el costo estimado y
  espera confirmación.

## 8. Estadísticas de partida

- **30 nov 2026:**
  - 40 seguidores en Instagram.
  - Mejor post: Acuerdo 177/2026 de la SHCP (pago digital), con alcance de 85.
  - Guardados y compartidos: 0. Es la métrica que más hay que empujar; los formatos Paso a paso y Checklist van
    dirigidos a eso.
- **TikTok:** la vista promedio era de menos de 2 segundos con el video clásico. Esto motivó el formato llamativo
  del 3 dic. **Medir una semana y comparar.**

## 9. Bitácora de decisiones y acuerdos

| Fecha | Decisión / acuerdo |
|---|---|
| 15 dic | **Afores (T-2026-054), aprobado en el chat.** Beto (13:33): «hazlo en afore. aprueba». Primera pantalla del video: «¿Promocionas una *Afore*?»; reel vuelto a generar sin voz y borrador r1258 programado (16 dic, 13:00). La ficha de Telegram no se cierra sola. |
| 15 dic | **Nombres de sección (DEC-2026-117 del repositorio privado).** Con el enfoque de DEC-2026-105, «Paso a paso» pasa a «Cómo funciona» (#DebeSaberCómoFunciona) y «Resuelve en 30 s» a «En 30 segundos»: orientan, no prometen resolver ni guiar al detalle. Las publicaciones anteriores no se corrigen. |
| 15 dic | **Videos de solo preguntas (T-2026-054, PR #10).** El guion del video se cortaba (límite de 1500) y el bot usaba un respaldo que solo copiaba los títulos de las láminas («¿A quién le afecta?») con `**`; 12 de 30 borradores del 8 al 15 dic, 5 publicados. Además «Rehacer» heredaba el guion viejo, así que las indicaciones de Beto nunca llegaban al video. Arreglo aprobado por Beto («Arréglalo»): límite 4000, sin campo de voz salvo `con_voz`, sin respaldo de preguntas (si falla, reel clásico de láminas y aviso en la ficha), «Rehacer» reescribe el guion con las indicaciones, y las noticias sin acción para quien empieza salen en versión breve de 3 láminas con pregunta de cierre sobre el tema; recuadro «Antes del» solo con fecha. |
| 14 dic | **Revisión semanal (AG40), semana del 7 al 14 dic.** 934 runs: ningún fallo del bot salvo 1 `startup_failure` el 7 dic 19:28 (caída de GitHub Actions); ~15 rondas canceladas al día por concurrencia, normal. Los clics de Telegram volvieron (Beto aprobó y rehízo a diario desde el 7 dic). Fallo de código: **asteriscos en los videos** (Beto lo pidió 4 veces el 8 y 10 dic): el guion trae `**dobles**` y el video solo entiende `*simples*`; corrección en el **PR #9**, fusionado por Beto el 15 dic (también quita asteriscos sueltos de las láminas y la línea «Noticia elegida por … para guardar» de los textos del Drive). Privacidad: sin tokens ni ID de la carpeta de Drive; el correo de `docs/` es el de la marca; correos de `estado/pdfs/` son institucionales. No se pudo leer el repositorio privado de manuales (la tarea programada no tiene acceso), así que AG40 trabajó sin su prompt oficial. |
| 13 dic | **Enfoque de la marca (Beto; DEC-2026-105 del repositorio privado).** Debe Saber no publica guías exactas: explica desde cero lo que alguien debe saber para iniciar y nunca sustituye a un contador u otro profesional. Se transmite con el tono y el cierre, sin decirlo textual en cada post. En `bot/editor.py`: regla 4 bis en la voz; «Paso a paso» pasa a orientar (qué es cada paso, qué tener a la mano, en qué fijarse), no a instruir lo exacto del portal; «Resuelve en 30 s» deja de prometer el primer paso concreto y orienta. Los nombres de las secciones quedan igual hasta que Beto decida. |
| 7 dic | **Revisión semanal (AG40), semana del 30 nov al 7 dic.** Sin runs fallidos desde el 2 dic (79 rondas del bot, todas bien). El 7 dic a las 07:53 el bot se quedó **SIN SALDO** en la API de Claude (3 borradores de Drive no se redactaron); a las 09:35 ya funcionaba. El aviso de saldo no saltó porque **nunca se ha registrado un saldo** («saldo N» en Telegram). Fallo de código: los PDF del DOF se partían en fracciones numeradas como si fueran noticias («Correo electrónico, en su caso.»): corrección propuesta en el **PR #7** (solo `bot/drive.py`, sin costo). El PR #6 (historias de lanzamiento) sigue abierto. Privacidad: sin tokens ni ID de la carpeta de Drive; correos de `estado/` son institucionales del DOF y el de `docs/` es el de la marca. No se pudo leer el repositorio privado de manuales (la tarea programada no tiene acceso), así que no se revisaron los pendientes del RFC contra las fichas. |
| 6 dic | **Plan fijo del carrusel educativo (pedido de Beto: «que se mantenga y se desarrolle por día sin importar que yo agregue más noticias»).** Nuevo `contenido/plan_educativo.yaml` (6 al 13 dic); el lote nocturno encarga el tema del plan; «Rehacer» ya no cambia el tema (antes tomaba el siguiente de la lista, como pasó con el Checklist del 5 dic); el primer horario de cada día queda apartado para el educativo y las noticias usan los otros. Probado con simulación sin costo. Revisado por otro agente (AG02): aprobado con 3 correcciones, aplicadas (el educativo aprobado tarde no le quita el horario al del día; la reserva toma la fecha del día en que se usa; el comando «respaldo» no paga un duplicado si el tema del plan ya salió). Beto decidió que **después del 13 dic el bot vuelva a elegir solo** con la regla anterior. |
| 5 dic | **Medición del consumo (propuestas de AG04, aprobadas por Beto):** el guion de video registra su gasto como `guion_video` y cada lote del post educativo deja constancia de qué pasó con cada pedido pagado (`estado/lotes.json`, últimas 60 noches con lote). En enero se decide si el lote sigue conviniendo: hoy cuesta unos 0.76 USD por pieza usada. |
| 5 dic | **Lista del DOF para los manuales (eficiencia E5, autorizada por Beto):** cada ronda guarda las notas fiscales del DOF en `estado/dof_fiscal.json` (datos abiertos, sin IA ni costo; últimos 120 días; la primera vez recupera 40 días). La usará el vigía de vigencia de los manuales en lugar de revisar el DOF día por día, si supera su prueba. |
| 5 dic | **Privacidad (auditoría H07):** el bot ya no guarda la línea interna «Guardada en Drive por indicación de…» de los documentos del Drive (`drive._sin_notas_personales`); se limpió de los archivos de estado. §11 aclara que la revisión semanal no sube código a `main`. |
| 5 dic | **Revisión semanal (AG40), semana del 28 nov al 5 dic.** Sin runs fallidos desde el 2 dic (los 6 fallos de la semana fueron transitorios: red al instalar, Pages y una tarea manual de historias sin clave de la API, ya resuelta). Sin fallos claros de código, así que no hubo pull request. **Cambios de `bot/editor.py` en la semana (auditoría H21, para que AG01 los registre):** 11 commits del 28 nov al 4 dic (historia V/F, ahorro de IA, lotes nocturnos, evaluación en tandas, prioridad a emprendimiento, quitar V/F y Mito, formatos Paso a paso/Error común/Checklist, video llamativo, 4 s y diseño rotativo, noticias «qué haces tú» con sello de fuente, voz OpenAI): +264/−42 líneas. Dos publicaciones sobre el RFC contradicen fichas del repositorio privado de manuales (ver pendientes). Revisión de privacidad: sin tokens, claves ni ID de la carpeta de Drive; el correo de contacto de la marca en `docs/` es intencional; el nombre de pila del dueño aparece en notas internas de dos textos del Drive (`estado/pdfs/`) y en las notas para el revisor de un borrador. Se quitó de pendientes «activar la recarga automática y un límite mensual»: Beto decidió el 5 dic no activarlos (ver §7, Saldo). |
| 5 dic | **Historial de `estado/pdfs/`**: no se purga. Beto confirmó que lo que sube al Drive es público y nunca de clientes; la purga es irreversible y no reduciría ningún riesgo. Los textos nuevos se siguen borrando solos. |
| 5 dic | **Aviso de saldo de la API**: Beto deja el tope como está y pide que se le avise cuando el saldo no alcance para el día siguiente, para decidir él si recarga. Comando «saldo» en Telegram y aviso diario automático; nada se recarga solo. |
| 5 dic | **Textos de documentos del Drive y de Telegram (`estado/pdfs/`)**: Beto eligió la opción A. El bot los borra solo cuando ya ningún borrador vivo los necesita (esperando, programado, caducado, rehecho o publicando) ni hay documento en espera, 24 horas después de detectarlo (`estado.limpiar_textos_pdf`, registro `estado/textos_pdf_sin_uso.json`). Simulado sobre una copia: de 17 textos se conserva 1 (el de un borrador vivo). El historial de Git no se ha purgado (decisión pendiente). |
| 5 dic | **Auditoría de la red de agentes de Debe Saber** (en el repositorio privado de manuales): este bot queda registrado como AG41 (editor con API) y su revisión semanal como AG40. Desde hoy AG40 **propone las correcciones de código por pull request** para que Beto las apruebe; solo sube directo este CONTEXTO.md. Se quitó de aquí la línea con datos personales del dueño. Pendientes de Beto: tope mensual de gasto (Claude + OpenAI) y qué hacer con los textos de `estado/pdfs/` (extractos del Drive) que hoy quedan públicos. El canal de noticias y aprobaciones por Telegram **no cambia**. |
| ≤ 29 nov | Bot de Instagram con aprobación por Telegram. Facebook en pausa. TikTok integrado y auditoría enviada (30 nov 10:00). Música original. Batch API. |
| 30 nov | Comentarios y estadísticas de Meta activados. Publicar también sábado y domingo. Horarios que se ajustan solos sin preguntar. Lunes y sábado: «Para quien va empezando»; viernes: mito. Se quitó el resumen semanal y el calendario de los lunes. |
| 30 nov | Bitácora del bot en el repo. Revisión semanal automática de Claude cada lunes a las 10:37 (tarea programada). GitHub conectado con permiso de escritura. |
| 1 dic | Se descartó que «se acabaron los tokens» fuera falta de saldo: era una respuesta cortada. Se califica en tandas de 20 y se recortaron lecturas. |
| 1 dic | **Noticias desde Google Drive**; ya no se busca en internet. Primero se publicaban solas. Beto pidió que **pregunte** y luego que **espere su aprobación**: flujo final «Desarrollar → borrador → aprobar». |
| 1 dic | Las noticias llevan un comentario con el enlace a la fuente oficial. Los educativos no. |
| 1 dic | Corrección: palabras resaltadas invisibles en el recuadro «En corto». Se puede descartar o rehacer un borrador ya programado. |
| 2 dic | Carrusel educativo **todos los días**, aunque haya noticias. **Paletas de color variadas** por sección y día. |
| 2 dic | TikTok en **modo manual** (cuenta pública). Los videos privados anteriores los hizo públicos Beto. |
| 2 dic | Meta bloqueó la cuenta. Beto confirmó la cuenta y se resolvió. Se agregó el respaldo de tokens. |
| 2 dic | **Prioridad: emprendimiento.** Se eliminaron las historias V/F y el carrusel Mito. Formatos nuevos: Paso a paso (mié), Error común (jue), Checklist (sáb). |
| 2 dic | Se suspendió el decreto del Reglamento Interior del IMSS (no se publicó). |
| 3 dic | Los videos usan los colores de su carrusel. Más tarde, **formato llamativo de video** (2 s por pantalla) para Reel y TikTok, aplicado a todos los videos. |
| 3 dic | Regla de **aviso de costo alto** antes de proceder. Se creó este archivo de contexto. |
| 4 dic | Videos de TikTok y Reels a **4 s por pantalla/imagen** (antes 2 s). **Diseño rotativo con control** para que no todos inicien con la misma pantalla oscura ni se vean iguales. |
| 4 dic | **Estrategia «qué hago yo con esto»** (evaluada con Beto): formato fijo de noticia en 3 partes (qué cambió y cuándo, a quién le afecta, qué haces tú antes de la fecha), filtro de noticias sin acción para emprendedores (aviso, no descarte automático), pregunta directa al cierre de cada post y comentarios abiertos en todos los carruseles, respuesta sugerida para quien pide asesoría. Sello de la fuente en pantalla: muestra aprobada y activado el mismo día. **Pospuesto:** dividir público por plataforma (Instagram dueños/contadores, TikTok estudiantes): se revisa cuando haya datos de retención; por ahora un solo público (quien empieza un negocio) y solo cambia la leyenda en TikTok. Métrica principal: guardados, compartidos y comentarios, evaluados por bloques de 2-3 semanas. |
| 4 dic | **Piezas externas:** el bot acepta carruseles y Reels hechos fuera (carpeta `externas/`), los manda como borrador con botones y respeta una hora sugerida. Primera pieza: «Error común: gastos deducibles y RESICO» (carrusel de 7 láminas + Reel con la voz de Beto), sugerida para el **sábado 5 dic a las 13:00** (la hora con más alcance medido; las 11:00 quedan para el Checklist del día). |
| 4 dic | **Voz en todos los videos** (Reel y TikTok) con **OpenAI TTS**, elegida por Beto (~1 USD al mes; ElevenLabs con voz clonada costaba 22 USD). Una pista por pantalla y la pantalla dura lo que su frase: sincronía exacta. La pieza «gastos deducibles» llevó la voz que Beto hizo con muse. |
| 3 dic | CONTEXTO.md pasa a **documento vivo**. Se creó el proyecto «Debe Saber» en Claude, con este archivo y MARCA.md como fuentes. El repo **sigue público**: Instagram lee las imágenes y videos desde URLs públicas del repo, y GitHub Pages aloja términos, privacidad y la autorización de TikTok. Por eso aquí no va nada sensible. |
| 6 dic | Venta en redes (DEC-2026-064): la palabra clave «FACTURA» en comentarios pide el enlace a los manuales. El filtro ya no oculta esos comentarios por pedir contacto («mándame DM», «escríbeme»); enlaces, teléfonos, estafas e insultos se siguen ocultando. El aviso de Telegram marca 🛒 para mandarle el enlace a mano. |
| 8 dic | **Mensajes sueltos de Beto sí se atienden** (Beto: «modifica el proceso para que atiendas las solicitudes de las publicaciones que generas cuando guardo documentos en drive»). Un mensaje de texto que no es «Responder» ni comando se aplica como indicaciones (`reh`, ajuste barato con `editor.ajustar`) al borrador en espera más reciente de las últimas 48 h (`_borrador_reciente`), y el bot dice a cuál. Si no hay ninguno, el texto queda en la bitácora y se manda la ayuda. |
| 7 dic | **Clics de Telegram sin llegar** (desde las 10:30 el bot no recibe ningún clic; además hubo una falla de GitHub Actions, resuelta a las 14:09). El turno ahora avisa a Beto si no puede leer Telegram (3 fallos seguidos) y hay comando manual `diagnostico_telegram` (revisa si hay webhook puesto y cuántos clics esperan, sin leerlos). Pendiente: encontrar la causa. (14 dic: los clics llegan de nuevo desde la tarde del 7 dic.) |
| 7 dic | **Videos sin voz por omisión** (regla de Beto, de aquí en adelante): Reels y TikTok solo con música y texto; voz únicamente si Beto la pide para una pieza (`"con_voz": true`). El borrador en espera `20261207-120258` («Vendo por catálogo») se rehízo sin voz con la cola de un solo uso `rehacer_sin_voz` (`estado/control.json`; también comando manual), sin llamar a la IA. El Reel de venta del lanzamiento de hoy se quedó como estaba. |
| 7 dic | Piezas externas con `slides` + `guion_video`: el bot las dibuja y les hace el Reel con voz (para la pieza de lanzamiento de los manuales, «¿Te pidieron factura?», programada a las 19:00 con aprobación de Beto). |
| 7 dic | Voz de los videos: Beto eligió la muestra C (voz `marin` de OpenAI con indicaciones nuevas, tono conversado). Comando `muestras_voz` para comparar voces. |
| 7 dic | Comando `enviar_historias`: manda a Telegram, como archivos, las historias de `externas/historias-*/` (por grupo según el prefijo del nombre) con su `instrucciones.txt`, para que Beto las suba desde la app. Lanzamiento de los manuales adelantado a las 18:00. Regla de Beto: sin precios en publicaciones; a quien se interese se le manda el enlace de la tienda. |
| 17 dic | **Calidad de las noticias de Drive** (Beto: «cuando subo una noticia a drive en ocasiones no es claro lo que se pone o se dice»; sus correcciones del 14 al 17 dic pedían origen, contexto y más láminas). Causas: notas de 3 a 6 viñetas sin permiso de leer la fuente, recorte a 3 láminas sin acción y «Rehacer» que solo reacomodaba. Arreglo aprobado por Beto («intégralos»): lectura de la fuente oficial (~0.05–0.10 USD más por noticia), formato fijo con contexto, chequeo automático, plantilla de nota y **cambio de hora por mensaje** («Publícalo a las 9 am hoy», «El de las 13:00 que sea a las 9», «muévelo a las 6:30 pm mañana»; `telegram.interpretar_horario` y `main.cambiar_horario`). Solo se toma como cambio de hora un mensaje que sea únicamente esa orden (una corrección con «a las…» sigue siendo corrección). A una publicación programada le cambia la hora; a un borrador sin aprobar no lo aprueba: pregunta con el botón «✅ Sí» (`confirmar_horario`). Revisó AG02 (T-2026-056). |
| 17 dic | **Reparto de publicaciones en el día** (Beto: «se están encimando las publicaciones»): antes solo había 09:00 (educativo) y 13:00 entre semana, así que toda noticia caía a las 13:00 o se iba al día siguiente. Ahora se reparten cada dos horas con separación mínima de 110 min; lo encimado se separa solo y se avisa. Ver §2, «Horarios de publicación». |
| 17 dic | **Lo aprobado sale el mismo día** (Beto, 13:12): nada se manda a otro día; si el día está lleno se reparte lo más separado posible hasta las 22:15. Lo que había quedado para mañana se trae a hoy. |
| 22 dic | **Manual gratis, aprobado en el chat.** Beto: «prográmalo para hoy en la noche en la mejor hora de tráfico». Borrador 20261222-101130x programado hoy a las 20:30. La ficha de Telegram no se cierra sola. |
| 22 dic | **Mención de un manual al final de la leyenda (T-2026-058 del repositorio privado).** `bot/cierres.py` agrega una frase sin precios, solo cuando el tema central (título, tema o portada) coincide con un manual: cartas y multas del SAT, facturas, régimen, declaraciones o alta. Va antes de la pregunta de cierre y también en el texto de TikTok. Sin IA ni costo. Si Beto pide quitarla en un borrador, no se vuelve a poner. Pieza externa `20261222-manual-gratis-facturas`: caso de Julián para volver a ofrecer el manual gratis. |
| 21 dic | **Revisión semanal (AG40), semana del 14 al 21 dic.** ~1000 runs: 3 fallos, todos transitorios (15 dic: red al instalar; 18 dic 20:02: GitHub sin conexión al guardar, la ronda siguiente guardó bien); ~170 cancelados por concurrencia, normal. El **18 dic a las 06:39 el bot se quedó otra vez SIN SALDO** en la API de Claude (un «Rehacer» falló; a las 06:45 ya funcionaba): el aviso no saltó porque el saldo sigue sin registrarse. Fallo de código: las noticias de Drive con enlace del DOF (`nota_detalle.php`) no se pueden leer con `web_fetch` (robots.txt, `url_not_allowed`); 6 borradores del 18 y 19 dic no sabían qué documento era, Beto los corrigió («No dice de quién o qué autoridad hablas», «No explicas nada del contenido») y descartó 2 cuya nota solo traía fecha y código. Corrección en el **PR #15** (texto desde el servicio SIDOF, sin costo extra de búsqueda, y aviso sin gastar si la nota no dice el tema). Consumo de `redactar_novedad`: ~0.13–0.14 USD por llamada, debajo del umbral de 0.20, así que `USOS_FUENTE_DRIVE` se queda en 2. Privacidad: sin tokens ni ID de la carpeta de Drive; correos de la marca e institucionales. Sigue sin acceso al repositorio privado de manuales: AG40 trabajó sin su prompt oficial. |
| 28 dic | **Revisión semanal (AG40), semana del 21 al 28 dic.** ~830 runs del bot: **ningún fallo** (175 cancelados por concurrencia, normal). Sin quedarse sin saldo esta semana. Beto aprobó todo sin correcciones de texto; solo descartó 1 caso el 25 dic, sin comentario. Único cambio de código: PR #16 (mención del manual), fusionado el 22 dic. Sin fallos claros de código, así que no hubo pull request. Gasto API 21–27 dic: ~5.27 USD (respaldo_lote 2.04, redactar_novedad 1.87 en 11 llamadas ≈ 0.17 USD c/u, debajo del umbral de 0.20, aunque el 22 y 24 dic pasaron de 0.20; `USOS_FUENTE_DRIVE` sigue en 2). TikTok: Beto marcó «Ya lo subí» en 4 paquetes de 14 publicaciones. Privacidad: sin tokens ni ID de la carpeta de Drive; solo el correo de la marca e institucionales. Sigue sin acceso al repositorio privado de manuales: AG40 trabajó sin su prompt oficial. |

## 10. Pendientes y decisiones abiertas

**Esperando a Beto** (fecha en que quedó pendiente):

| Desde | Pendiente |
|---|---|
| 21 dic | Revisar y aprobar el **PR #15** (sigue abierto al 28 dic) (noticias de Drive del DOF: texto desde SIDOF y aviso si la nota no dice de qué trata). Sugerencia: en las notas del DOF que guardes en Drive, pon siempre una línea con el título o el tema. |
| 14 dic | Dar acceso de la tarea programada de AG40 al repositorio privado `debe-saber-manuales` (sigue sin acceso al 28 dic; se arregla en un chat nuevo de claude.ai pidiendo agregar ambos repositorios y reemplazar la tarea). |
| 7 dic | Revisar y aprobar los **PR #7** (Drive: no partir los PDF del DOF en fracciones) y **#8** (descartar el borrador de lanzamiento ya publicado). Registrar el saldo de la API con «saldo N» en Telegram para que funcione el aviso de saldo bajo (sigue sin registrarse al 21 dic; el 18 dic volvió a quedarse sin saldo sin aviso). |
| 5 dic | Dos publicaciones sobre el RFC contradicen fichas en curso del repositorio privado: «¿Qué es el RFC?» (29 nov) dice que las personas físicas sin actividad «pueden» inscribirse, y la ficha dice que todo mayor de edad está obligado (sin multa si no tiene actividad); «Paso a paso: alta en el RFC por internet» (2 dic) presenta un alta 100 % en línea con CURP (guía del SAT de 2021), y la ficha dice que hoy se hace con cita: Oficina Virtual sin actividad o solo con sueldo, oficina presencial con actividad propia. Decidir si se publica una aclaración o se dejan como están. |
| 5 dic | GitHub avisa que `actions/checkout@v4` y `actions/setup-python@v5` usan Node.js 20 (obsoleto, hoy se fuerzan a Node 24 sin fallar). Actualizarlos sería un cambio de código por pull request; no es urgente. |
| 30 nov | Decisiones del plan de monetización: cara o voz, tipo de cuenta de TikTok, primer producto (guía de declaración anual 2027), lista de correo |

**Esperando a terceros o a datos:**

| Desde | Pendiente |
|---|---|
| 5 dic | **Enero 2027:** con 4 semanas de `estado/lotes.json`, decidir si el lote del post educativo sigue conviniendo: si su costo por pieza usada iguala o supera al de una pieza hecha en vivo, o se descarta más del 37 % de las veces, proponer a Beto apagarlo o probar la caché (T-2026-021). |
| 30 nov | Aprobación de la auditoría de TikTok, para pasar a publicación automática (ver §4) |
| 4 dic | Medir 2-3 semanas el formato «qué haces tú» y la pregunta de cierre: guardados, compartidos y comentarios por post; decidir entonces si se divide el público por plataforma |
| 3 dic | Medir una semana el formato llamativo (retención y vista promedio en TikTok) y ajustar. Desde el 4 dic los videos son de 4 s por pantalla: comparar contra los de 2 s |

**Para más adelante:** conectores de monetización (servicio de correo, Google Drive para la guía, plugin de Marketing).

## 11. Cómo trabajar en el proyecto (para Claude)

- **Repositorio local:** clonar `lcpdebesaber-wq/debe-saber`.
- **Quién sube qué (auditoría H05, DEC-2026-004):** la revisión semanal automática (AG40) solo sube a `main` este
  `CONTEXTO.md`; cualquier cambio de código lo deja en una rama `ag40/AAAA-MM-DD` con pull request para que Beto lo
  apruebe. Solo el coordinador, en una conversación con Beto y con su autorización, sube código directo a `main`.
  Para subir: `git pull --rebase origin main` y luego `git -c push.negotiate=true push origin HEAD:main`.
- El bot guarda estado en el repo cada pocos minutos. **Para editar `estado/*.json` a mano**, hazlo justo después de
  que termine una ronda del bot. Si no, la ronda en curso puede pisar el cambio: los toques de Beto que procesa esa
  ronda ganan.
- **Las tareas manuales** corren en paralelo al bot. La ronda en curso no ve su estado hasta su siguiente guardado.
  El bot ya vuelve a cargar el estado si no encuentra un borrador.
- **Antes de cambiar el diseño**, genera muestras y míralas. Hay que revisar sobre todo los resaltados en cada fondo.
- **Leer la bitácora:** `estado/bitacora.json` tiene lo que el bot manda a Telegram y lo que Beto responde.
- **No tocar sin pedirlo:** Facebook, la privacidad de TikTok, las aprobaciones de Beto, los tokens.
  Evitar pruebas innecesarias en Meta.
- **Beto quiere:** respuestas en español, prácticas, y que se le avise antes de gastos altos.
- **Prueba de que el contexto basta:** en una conversación nueva, pregunta «¿qué publica el bot el jueves y qué
  hago si Meta bloquea la cuenta?». Si la respuesta sale bien solo con este archivo, cumple; si no, complétalo.

## Estado actual (automático)

<!-- AUTO:INICIO -->
_Actualizado por el bot el 01/01/2027 09:04. No edites esta sección a mano: se reescribe cada domingo._

- **Seguidores en Instagram:** 72 (al 2026-12-10), +0 en la semana
- **Publicado en los últimos 7 días:** 19 · **subidos a TikTok:** 1
  - 2026-12-29 · Para quien va empezando · En 30 segundos: diseño o fotografía por cuenta propia, qué régimen le toca (LISR
  - 2026-12-29 · Noticia · RGCE 2027: salen los Anexos 13 (multas) y 22 (pedimento) en el DOF del 29/12/202
  - 2026-12-29 · En corto · Educativo: qué es el RESICO (personas físicas) — LISR arts. 113-E a 113-J
  - 2026-12-29 · Noticia · Resico 2027: sube el tope de ingresos, IVA simplificado y pago trimestral de ISR
  - 2026-12-29 · Noticia · Resolución Miscelánea Fiscal para 2027 y anexos 3, 4, 5, 6, 7, 8, 15 y 25 — DOF 
  - 2026-12-30 · Noticia · DOF 30/12/2026 – Anexo de la RMF 2027 (vigencia 1 ene–31 dic 2027)
  - 2026-12-30 · Noticia · Fintech: reportes de 24 horas por la Lista de Personas Bloqueadas llevarán clave
  - 2026-12-30 · Noticia · DOF 30/12/2026 – Servicio Nacional de Empleo 2027: intermediación laboral, feria
  - 2026-12-30 · Cómo funciona · Cómo funciona: generar o renovar tu contraseña del SAT (orientación para quien e
  - 2026-12-30 · Noticia · STPS Boletín 145/26 — Balance laboral de cierre 2026 (sin obligación nueva)
  - 2026-12-31 · Noticia · Jóvenes Construyendo el Futuro: nuevas Reglas de Operación 2027 (DOF 31/12/2026)
  - 2026-12-31 · Error común · Error común: dejar vencer tu e.firma (vigencia, renovación en línea y en oficina
- **Horarios vigentes:** L-V 09:00, 13:00 · sáb 11:00 · dom 12:00
- **Gasto en la API de Claude (7 días):** ~7.62 USD
- **En cola:** 0 borrador(es) esperando aprobación · 0 programado(s)
<!-- AUTO:FIN -->
