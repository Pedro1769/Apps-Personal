# Pedro IA Studio

Aplicación de terminal para componer vídeos verticales 9:16 u horizontales 16:9 a partir de escenas. Usa clips de vídeo, fotos locales o, de forma experimental, imágenes generadas por Stable Diffusion. Genera narración en español con una voz instalada o admite una grabación propia. Mezcla una pista musical local, crea subtítulos y exporta H.264/AAC en MP4 más un SRT. Durante la exportación funciona con dependencias y archivos locales, sin claves, cuentas ni API de pago.

## Preparar macOS Big Sur

1. Usa Python 3.9 o posterior. Hay instaladores universal2 de Python 3.12 para Intel. [Python.org](https://www.python.org/downloads/macos/)
2. Instala FFmpeg con **libx264**, **AAC** y **libass**. MacPorts ofrece un instalador para Big Sur y un port para FFmpeg. Comprueba los componentes de tu instalación con los comandos de abajo. [MacPorts para Big Sur](https://www.macports.org/install.php) · [Port de FFmpeg](https://ports.macports.org/port/ffmpeg/)
3. Instala una voz española en las preferencias de Accesibilidad si el listado de voces está vacío. La aplicación intenta seleccionar primero una voz latinoamericana si hay una disponible. También puedes proporcionar un audio por escena. [Guía de Accesibilidad de macOS](https://support.apple.com/es-co/guide/mac-help/welcome/mac)

```bash
python3 --version
ffmpeg -hide_banner -encoders | grep -E 'libx264|[[:space:]]aac[[:space:]]'
ffmpeg -hide_banner -filters | grep subtitles
python3 studio.py voces
```

El MacBook Pro Mid 2012 está fuera de la lista oficial de Apple para Big Sur. El perfil de entrada es 540 × 960 a 24 fps, con dos hilos para codificación y filtros. El perfil 720 × 1280 se activa con `--calidad 720`. El rendimiento y la compatibilidad efectiva en ese Mac siguen pendientes de una prueba en el equipo. [Especificaciones de Apple](https://support.apple.com/es-lamr/111980)

## Generar el primer vídeo

Coloca dos fotos en `medios/amanecer.jpg` y `medios/camino.jpg` y una pista musical en `medios/musica.mp3`. Para trabajar sin música, elimina la clave `musica` del proyecto. Las rutas del JSON se interpretan desde la carpeta donde guardaste ese archivo.

```bash
cp proyecto.ejemplo.json proyecto.local.json
python3 studio.py render proyecto.local.json --salida salida-prueba
```

La carpeta de salida debe ser nueva. Contendrá `video.mp4` y `subtitulos.srt`. Cada escena arranca directamente con su imagen, aplica un zoom suave y dura lo que mide su audio, más aproximadamente 0,25 s de pausa. Los subtítulos se dividen en bloques de hasta dos líneas y distribuyen el tiempo de cada escena según la longitud de cada bloque. La sincronización es por escena, con estimación dentro de cada escena.

- Para elegir voz de macOS ejecuta `python3 studio.py voces` y añade `--voz "Nombre de la voz"` al comando de exportación.
- Para sintetizar con eSpeak NG local instala el binario y añade `--motor espeak-ng`. El idioma predeterminado es `es-419`. [Port de eSpeak NG](https://ports.macports.org/port/espeak-ng/) · [Idiomas de eSpeak NG](https://github.com/espeak-ng/espeak-ng/blob/master/docs/languages.md)
- Para usar una grabación agrega `"audio": "medios/mi-voz.wav"` a la escena. El campo opcional `subtitulo` permite corregir el texto mostrado.
- El volumen de la música se ajusta con `volumen_musica` de 0 a 1. La pista se repite hasta que termina el vídeo.
- Para crear una pista de subtítulos seleccionable usa `--subtitulos-separables`. El modo predeterminado incrusta los subtítulos en la imagen.

## Combinar clips e imágenes

Guarda un clip, por ejemplo `medios/puerta.mp4`, y usa `video` en la escena que lo necesite. Un mismo guion puede mezclar clips, fotos y escenas con `prompt`.

```json
{
  "escenas": [
    {
      "video": "medios/puerta.mp4",
      "ajuste_video": "congelar",
      "narracion": "Pedro volvió a tocar la puerta."
    },
    {
      "imagen": "medios/camino.jpg",
      "movimiento": "alejar",
      "narracion": "Cuando por fin abrieron, lo vieron allí."
    }
  ]
}
```

El clip empieza desde el inicio y se recorta al tiempo de la narración. Si dura menos que la escena, `congelar` conserva el último fotograma y `bucle` repite el clip. El audio del clip se descarta para que se escuchen la narración y la música del proyecto. Puedes importar un audio ya mezclado con ambiente mediante el campo `audio`. En escenas con imagen, `movimiento` admite `acercar`, `alejar` y `fijo`. Los clips se importan desde disco. La generación local a partir de un prompt sigue disponible para imágenes.

Para un vídeo horizontal HD, añade `--formato horizontal --calidad 720` al comando de exportación. La resolución de ese perfil es 1280 × 720. Los episodios se componen escena por escena y no tienen un límite fijado por el formato Short. El tiempo de exportación y el espacio necesario dependen de la duración, los clips y la resolución.

### Cambiar de plano mientras sigue la voz

Una escena puede compartir su narración y subtítulos entre varios planos. En este ejemplo, el detalle empieza a los 1,2 s y la reacción a los 2,6 s de la misma escena.

```json
{
  "escenas": [
    {
      "narracion": "Pedro volvió a tocar la puerta. Adentro, todos se quedaron en silencio.",
      "planos": [
        {"video": "medios/puerta.mp4", "hasta": 1.2},
        {"video": "medios/golpe.mp4", "hasta": 2.6},
        {"imagen": "medios/reaccion.jpg", "movimiento": "acercar"}
      ]
    }
  ]
}
```

Cada `hasta` es un tiempo acumulado desde el comienzo de esa escena. Los cortes deben ir en orden y ocurrir antes de que termine la escena. Se ajustan al fotograma más cercano a 24 fps. El último plano abarca el tiempo restante. Las escenas con un solo medio pueden seguir usando directamente `imagen`, `video` o `prompt`.

### Generar clips localmente desde Pedro IA Studio (experimental)

`generar-clip-local` envía una imagen y una instrucción de movimiento al motor abierto `sd-cli` de stable-diffusion.cpp. El motor se ejecuta como una dependencia de Pedro IA Studio, de forma parecida a FFmpeg. El comando usa CPU, lee los pesos desde disco y crea un MP4 listo para usar en el campo `video` de una escena.

```bash
python3 studio.py generar-clip-local medios/rode.png \
  --prompt "The young woman turns away from the door and hurries into the room." \
  --modelo-video modelos/wan-vace-1.3b.gguf \
  --codificador-texto modelos/umt5-xxl.gguf \
  --vae modelos/wan-2.1-vae.safetensors \
  --salida medios/rode-corre.mp4
```

Requiere un `sd-cli` compatible con Wan VACE, FFmpeg, ffprobe y tres archivos de pesos locales. Los nombres de ejemplo se pueden sustituir por las rutas reales. Puedes reducir `--ancho`, `--alto`, `--fotogramas` y `--pasos` para comprobar que el motor arranca antes de invertir tiempo en una toma. `--ahorrar-ram` activa el mapeo de archivos y permite que el codificador lea pesos desde disco. `--hilos` ajusta el uso de CPU y `--guia` ajusta la intensidad del seguimiento del prompt. El perfil predeterminado es 272 × 480, 33 fotogramas a 16 fps, 20 pasos, guía 6 y dos hilos. La compatibilidad con el Intel y Big Sur del MacBook de 2012 sigue pendiente. [Referencia del motor para Wan VACE](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/models/wan.md) · [Formato de pesos complementarios](https://huggingface.co/off-grid-ai/Video-Companions-GGUF)

Prueba técnica del 8 de diciembre de 2026 en Linux x86-64: `sd-cli` `682da3a`, Wan VACE 1.3B Q4_K_M y UMT5-XXL Q2_K. Con `--ancho 96 --alto 160 --fotogramas 5 --pasos 1 --hilos 6 --guia 1 --ahorrar-ram`, Pedro IA Studio produjo un MP4 H.264 de 0,3125 s con cinco fotogramas distintos. La prueba comprueba que funciona la cadena local de inferencia y exportación. Quedan pendientes la calidad a resoluciones de producción y el rendimiento en el MacBook. Los ensayos con el codificador Q4 se interrumpieron en CPU después de avisos de memoria.

### Conexión opcional con un servidor ComfyUI propio

El comando `generar-clip` envía un flujo de trabajo a ComfyUI y guarda su MP4 en una ruta que puedes usar como `video` en una escena. El Mac puede montar los clips mientras otro equipo de tu red ejecuta el modelo. El comando requiere que el servidor, el modelo y los medios de referencia estén disponibles en ese equipo. Para trabajar sin consumir créditos, crea un flujo de inferencia local con los pesos instalados y selecciona MP4 en el nodo Guardar vídeo. Exporta el flujo en formato API, con las entradas de imagen y texto ya configuradas.

```bash
python3 studio.py generar-clip flujo-rode.json --salida medios/rode-corre.mp4
```

La conexión predeterminada es `http://127.0.0.1:8188`. Para otro equipo, pasa `--servidor` con la dirección IP privada y el puerto de su ComfyUI. Si el flujo guarda varios MP4, usa `--nodo-salida` con el ID del nodo que genera el clip deseado. El comando comprueba con ffprobe que recibió vídeo y conserva cualquier archivo que ya exista en la ruta de salida. El tiempo de espera se puede ajustar con `--espera`, en segundos. [Rutas oficiales de ComfyUI](https://docs.comfy.org/development/comfyui-server/comms_routes) · [Guardar vídeo](https://docs.comfy.org/built-in-nodes/SaveVideo)

## Generación local de imágenes

Cada escena admite un campo `imagen` o un campo `prompt`. Para probar una escena con `prompt`, instala un binario de `sd-cli` en PATH que admita `--backend cpu` y consigue un checkpoint local compatible con `-m`, por ejemplo uno completo de SD 1.5. La integración solicita 384 × 640, 20 pasos y dos hilos. Revisa la licencia de los pesos que elijas. El código y los pesos tienen licencias independientes.

```json
{
  "escenas": [
    {
      "prompt": "An empty rural road at dawn, natural light, documentary photography",
      "narracion": "Antes de que el pueblo despertara, alguien ya estaba en camino."
    }
  ]
}
```

```bash
python3 studio.py render proyecto.local.json --modelo modelos/sd15.safetensors --salida salida-ia
```

La aplicación solicita un estilo fotográfico. La calidad visual, el tiempo de generación, el consumo de memoria y la disponibilidad de una compilación compatible con el Intel de 2012 quedan por medir. Usa fotos importadas para el flujo que ya se probó. [CLI de stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp/blob/master/examples/cli/README.md) · [Configuración de CPU](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/guides/backend.md) · [Modelos SD compatibles](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/models/sd.md)

## Decisiones técnicas

| Tecnología | Decisión |
| --- | --- |
| FFmpeg | Motor de vídeo y audio. Se probó con FFmpeg 7.1.5 en Linux. El modo de subtítulos incrustados usa libass. [Documentación](https://ffmpeg.org/ffmpeg-filters.html) |
| `say` y eSpeak NG | La voz de macOS es el motor predeterminado. eSpeak NG es una opción abierta y ligera, con voz sintética. |
| Piper | Sus modelos incluyen español de México. La edición actual usa `say` y eSpeak NG. [Voces de Piper](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/VOICES.md) |
| stable-diffusion.cpp | Integración local experimental para escenas con prompt. El modo CPU está documentado por el proyecto. |

## Pruebas

En el MacBook, ejecuta el diagnóstico desde esta carpeta:

```bash
python3 studio.py diagnostico
```

El diagnóstico muestra las versiones y la voz seleccionada. Luego genera una escena de prueba con voz, un tono de fondo y subtítulos. Comprueba el MP4 con ffprobe y borra los archivos temporales. Para comprobar también el montaje de un clip, ejecuta `python3 studio.py diagnostico --clips`.

Si ya exportaste tu propio vídeo, inspecciónalo sin repetir la exportación:

```bash
python3 studio.py diagnostico --video salida-prueba/video.mp4
```

El segundo comando comprueba los códecs, la duración y las dimensiones. Si hay una pista de subtítulos seleccionable, la señala. Para revisar el texto incrustado, abre el vídeo o comparte el MP4.

```bash
python3 -m unittest -v
```

Las pruebas requieren FFmpeg y ffprobe en PATH. La prueba de síntesis automática requiere además eSpeak NG. Las imágenes de las pruebas son patrones de color que permiten comprobar cada escena y detectar un fotograma inicial vacío. El flujo con fotos propias se ejecuta con el proyecto de ejemplo.

Resultado registrado el 8 de diciembre de 2026: **7 pruebas aprobadas** en Linux x86-64 con Python 3.12.16, FFmpeg 7.1.5 y eSpeak NG 1.53.0. Se verificaron los dos perfiles, los formatos de salida, los subtítulos incrustados y seleccionables, la música en bucle y la síntesis en español latinoamericano. La validación con pesos reales de Stable Diffusion y la ejecución con `say` en Big Sur siguen pendientes.
