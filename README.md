# Debe Saber — bot de publicaciones

> **El contexto completo y vigente está en [CONTEXTO.md](CONTEXTO.md).** Este README describe el diseño original
> (búsqueda en el DOF); hoy las noticias llegan desde una carpeta de Drive y se aprueban en Telegram.

Cuenta de Instagram que reúne novedades fiscales, contables y laborales **de fuentes oficiales**
y las explica en carruseles para estudiantes. Funciona solo; tú solo apruebas con un clic en Telegram.

## Cómo funciona

```
7:30 a. m.  ── generar ──►  DOF (servicio oficial SIDOF) + búsqueda en sitios .gob.mx
                            │
                            ▼
                    Claude califica relevancia (1-5)
                            │
         ┌──── hay novedades ≥ 4 ────┐            ┌──── no hay ────┐
         ▼                           ▼            ▼
   redacta carrusel (máx. 3/día)            contenido de respaldo
   SOLO con el texto oficial                (calendario, en corto, mito,
                                             caso, resumen semanal)
                            │
                            ▼
         genera imágenes 1080×1350 con las plantillas de la marca
                            │
                            ▼
      Telegram: álbum + ficha de verificación + botones
      [✅ Publicar] [🔁 Rehacer] [🗑 Descartar]   (o responde con indicaciones)
                            │
  cada 10-15 min ── revisar ──►  publica en Instagram con la API oficial
```

Si no apruebas un borrador en 14 horas, **caduca y no se publica**: nada sale sin tu clic.

## Estructura

| Carpeta / archivo | Qué es |
|---|---|
| `bot/fuentes.py` | Lectura del DOF por el servicio oficial de datos abiertos |
| `bot/editor.py` | Reglas editoriales y legales, prompts y control de calidad |
| `bot/render.py` + `bot/plantillas/` | Plantillas visuales (HTML/CSS) → JPG |
| `bot/telegram.py` | Aprobación con un clic |
| `bot/instagram.py` | Publicación de carruseles y renovación del token |
| `contenido/calendario.yaml` | Obligaciones recurrentes curadas (edítalas cada enero) |
| `contenido/temas.yaml` | Banco de temas para días sin novedades |
| `estado/` | Memoria del bot (lo visto, lo pendiente, lo publicado) |
| `media/` | Imágenes generadas (Instagram las descarga desde aquí) |
| `.github/workflows/` | Horarios automáticos |

## Comandos en Telegram

- Botones **Publicar / Rehacer / Descartar** debajo de cada borrador.
- **Responder** a la ficha con texto («hazlo más corto», «agrega que aplica también a RESICO») → lo rehace con tus indicaciones.
- `estado` → resumen del día. `respaldo` → pide un post educativo extra.

## Prueba local

```bash
pip install -r requirements.txt
python -m playwright install chromium
python -m bot.main demo        # genera las imágenes de muestras/ sin usar ninguna API
```

La configuración paso a paso está en la guía «Debe Saber — Guía de configuración y política editorial».

Fuentes tipográficas: Bricolage Grotesque e Inter (SIL Open Font License, ver `bot/plantillas/fuentes/`).
