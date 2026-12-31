# Narración opcional con VoxCPM2

Esta versión de Pedro IA Studio añade un motor de voz hablada. Los proyectos conservan sus audios locales y los motores anteriores siguen disponibles. Para probar una voz sin afectar un video, usa `probar-voz`. El archivo nuevo será WAV mono a 48 kHz y 24 bits.

## Instalación aislada en Windows

Usa Python 3.11 de 64 bits y FFmpeg con ffprobe en el PATH. En PowerShell, dentro de la carpeta de Pedro IA Studio de esta rama, ejecuta lo siguiente.

```powershell
py -3.11 -m venv .venv-voz
$python = ".\.venv-voz\Scripts\python.exe"
& $python -m pip install --upgrade pip
& $python -m pip install "voxcpm==2.0.3" "transformers==4.57.6" soundfile
& $python studio.py probar-voz "Jairo recibió la noticia que más temía. Su hija había muerto." --voz "Warm adult male narrator, Colombian Spanish, calm, intimate and clear" --salida prueba.wav
```

La primera ejecución descarga los pesos de [OpenBMB](https://huggingface.co/openbmb/VoxCPM2). Reserva unos 5 GB para ellos, además del entorno de Python. Si ya tienes la carpeta completa, agrega `--pesos-voz "D:\Modelos\VoxCPM2"` para evitar la consulta al servidor. La referencia se procesa localmente. En CPU, el tiempo y la memoria dependen del equipo. La instalación en Windows queda por comprobar. No instales estas dependencias sobre el Python 3.8 del motor anterior.

## Mantener una voz entre escenas

Escucha primero prueba.wav. Si te gusta su timbre, úsalo como referencia para el resto del proyecto. También puedes usar una grabación propia limpia, sin música, con una sola persona hablando.

```powershell
& $python studio.py probar-voz "Pero Jesús le dijo a Jairo, no temas, cree solamente." --referencia prueba.wav --salida segunda.wav
& $python studio.py render proyecto-jairo-prueba.json --motor voxcpm2 --referencia prueba.wav --salida salida-jairo-vox
```

Usa el nombre de tu JSON y una carpeta de salida nueva. Si el proyecto necesita generar imágenes, conserva también su opción habitual `--modelo`. Las escenas con el campo audio usan ese archivo. Si solo usas una descripción, la identidad puede variar entre escenas.

- Para orientar la interpretación combina `--referencia` con `--voz "Calm, slow and reassuring"`.
- Para continuar la interpretación de una muestra añade `--transcripcion` con sus palabras exactas y omite `--voz`.
- Para probar el flujo completo usa `diagnostico --motor voxcpm2 --clips`. Los archivos de diagnóstico son temporales.
- Para probar el adaptador con audio simulado ejecuta `python -m unittest test_voxcpm2`.

Revisa pronunciación, silencios, identidad vocal y posibles cortes antes de publicar. Las indicaciones de estilo son aproximadas. Solo usa voces autorizadas.

[Proyecto original](https://github.com/OpenBMB/VoxCPM) · [Paquete de Python](https://pypi.org/project/voxcpm/2.0.3/)

## Prueba de CPU con memoria limitada

La opción experimental `--voz-cpu-bf16` fuerza la CPU e inicializa los pesos en bfloat16 para disminuir el pico de memoria durante la carga. El tipo numérico predeterminado de PyTorch se restaura antes de sintetizar. El rendimiento depende del soporte de la CPU para este formato. No garantiza que el modelo quepa en 8 GB.

En una prueba de Linux con Python 3.12, PyTorch 2.8.0 CPU, cinco hilos y VoxCPM 2.0.3, el adaptador recibió el modelo precargado en bfloat16. Generó una frase de 4,16 segundos en 134 segundos. Esta medida excluye la descarga y la carga del modelo. La prueba usó una voz diseñada por texto y una segunda frase con referencia.

## Interpretación por escena

Para mantener el mismo narrador, pasa una muestra con `--referencia`. Usa `--voz` para el carácter general y el campo opcional `interpretacion` para el matiz de cada escena. Este campo se añade a las instrucciones de VoxCPM2 y queda fuera de los subtítulos. Se ignora si la escena tiene audio grabado. Omite `--transcripcion` al dirigir la interpretación.

```json
{
  "escenas": [
    {
      "imagen": "camino.jpg",
      "narracion": "Jairo todavía iba de camino con Jesús, cuando le dijeron… «Tu hija ha muerto».",
      "interpretacion": "Slow, intimate, holding back tears, a slight pause before the news"
    },
    {
      "imagen": "consuelo.jpg",
      "narracion": "Pero Jesús le dijo al padre: «No temas… cree solamente».",
      "interpretacion": "Tender and reassuring, soft voice, quiet conviction"
    }
  ]
}
```
