# Buzz! El Mega Concurso (PS2, España) — preguntas actualizadas y voz nueva

Mod para poner al día el *Buzz! El Mega Concurso* de PS2 (versión española, 2007):

- **876 preguntas sustituidas**: 804 desfasadas por otras actuales (música, series, deporte, cine…) y 72 muy americanas o muy locales por otras que un español sabe.
- **13 respuestas corregidas** (monumento más visitado, pichichi histórico, país más grande de África…).
- **El presentador lee las preguntas nuevas con una voz clonada** (XTTS-v2), no hace falta grabar nada.
- Comprobado en PCSX2.

## Instalar (un clic)

Necesitas **tu propio ISO** del juego (versión de España, `BUZZMEGA`), Windows y unos 5 GB libres.

1. Descarga este proyecto: botón verde **Code → Download ZIP** y descomprímelo.
2. **Arrastra tu ISO encima de `INSTALAR.bat`.**
   (O haz doble clic en `INSTALAR.bat` y pega la ruta del ISO cuando te la pida.)
3. Espera unos minutos. Junto a tu ISO aparece **`… MOD.iso`**. Tu ISO original no se toca.
4. Abre el `MOD.iso` en PCSX2. Deja solo ese ISO del Buzz en tu carpeta de juegos y arranca sin estado guardado.

Si no tienes Python, `INSTALAR.bat` te ofrece instalarlo (una sola vez, gratis).
El instalador comprueba que tu ISO es el original correcto y verifica cada paso; si algo no cuadra, no crea nada.

> **Aviso.** Este repositorio **no contiene el juego ni archivos sacados de él** (ni ISO, ni `.PAK`, ni audios originales).
> Solo trae los cambios: textos nuevos y voces nuevas. Todo lo demás sale de tu propia copia.
> Proyecto de aficionado sin ánimo de lucro, sin relación con Sony, Relentless ni ninguna otra empresa.
> No subas archivos del juego al repositorio.

## Qué hay aquí

| Ruta | Contenido |
|---|---|
| `INSTALAR.bat` | El instalador de un clic |
| `datos/parche_textos.json` | Los textos que cambian (solo cambios, con una huella para comprobar tu ISO) |
| `datos/voces_*.zip` | Los 876 clips de voz nuevos (formato `.vgp` del juego) |
| `datos/preguntas_nuevas.csv` | Las preguntas nuevas, con respuesta correcta e incorrectas |
| `datos/preguntas_a_leer.csv` | `clip;id;pregunta` (qué clip de voz corresponde a cada pregunta) |
| `herramientas/` | Scripts de Python (solo librería estándar, salvo la generación de voz) |
| `docs/` | Guías detalladas y lista de las 13 respuestas corregidas |

## Para quien quiera modificarlo o rehacerlo

| Script | Para qué sirve |
|---|---|
| `instalar_mod.py` | Lo que ejecuta `INSTALAR.bat` |
| `buzztool.py` | Exporta e importa los textos de `ESPROUND.PAK` (formato deducido por ingeniería inversa) |
| `crear_parche_textos.py` | Compara un `ESPROUND.PAK` original con uno modificado y crea `parche_textos.json` |
| `generar_voz_propia.py` | Genera los clips con tu voz (necesita tu propia app XTTS-v2) y los verifica con Whisper para evitar el fallo de «se come la primera palabra» |
| `texto_voz.py` | Prepara el texto para leerlo (títulos en inglés con pronunciación inglesa, etc.) |
| `vgpcodec.py` | Convierte audio a `.vgp` (PS-ADPCM mono, 22 050 Hz) |
| `empaquetar_mis_voces.py` | Mete tus `.vgp` en `datos/voces_*.zip` |
| `crear_espspeak.py` | Reconstruye `ESPSPEAK.PAK` con los clips nuevos |
| `parchear_iso.py` | Sustituye los dos `.PAK` dentro de un ISO, sin límite de tamaño |

Flujo manual: editar textos con `buzztool.py` → `crear_parche_textos.py` → (voces) `generar_voz_propia.py` + `empaquetar_mis_voces.py` → `INSTALAR.bat`.
Guías en `docs/`.

## Detalles técnicos

- `ESPROUND.PAK` y `ESPSPEAK.PAK` son ZIP sin comprimir. Los textos van en tablas `.hdr` + `.hst` (Huffman) con registros `.rnd` de 28 bytes. Cada pregunta ocupa 5 cadenas: pregunta + 4 respuestas, y **la primera es la correcta** (el juego baraja las respuestas al mostrarlas).
- Solo se pueden **sustituir** textos y voces existentes, no añadir ni quitar preguntas. Se cambiaron preguntas de solo texto (no las que dependen de foto, vídeo o canción).
- Las voces son clips `.vgp` mono a 22 050 Hz; `crear_espspeak.py` sustituye los 876 correspondientes dentro de `ESPSPEAK.PAK`.
- `parchear_iso.py` actualiza el árbol ISO9660 (y Joliet si existe) y verifica el resultado releyendo y comparando hashes. El bloque UDF del disco **no** se modifica: PCSX2 lee ISO9660, pero PowerISO u otros pueden seguir mostrando tamaños y fechas antiguos.
- El instalador comprueba que el `ESPROUND.PAK` de tu ISO es el original (huella SHA-256) y que el resultado coincide con el esperado antes de escribir nada.

## Cosas aprendidas

- PCSX2 muestra el mismo título para dos ISOs del mismo juego: comprueba cuál abres. Una prueba rápida es poner «NUEVO» en las etiquetas del menú.
- Un estado guardado de PCSX2 conserva el texto viejo en memoria.
- XTTS a veces se traga la primera palabra: ayuda verificar con Whisper y repetir con otra variante.
