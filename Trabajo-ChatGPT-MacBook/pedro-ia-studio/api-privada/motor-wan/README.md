# Motor Wan 2.2 — Pedro IA Studio

Este proceso privado ejecuta los pesos del modelo en una GPU CUDA. **Cloudflare solo conserva la cola**. No hay una llamada de inferencia a una demo, a ElevenLabs ni a un proveedor que cobre por clip. No se compra ni alquila hardware automáticamente.

## Prueba realizada
Ejecutar `node test_local.mjs` desde este directorio (Node 22.13+, Python 3.10+, FFmpeg y ffprobe). La prueba arranca el Worker real del repositorio con SQLite y almacenamiento de prueba, reclama la escena con el cliente Python, codifica y valida un archivo, lo sube y lo descarga con la credencial de dueño. Comprueba que el archivo no es accesible de forma anónima. Usa una señal de vídeo de prueba, **no la presenta como inferencia Wan**.

## Puesta en producción pendiente
1. Reservar una máquina con CUDA y BF16. Los autores muestran una ejecución de referencia con GPU de 24 GB. Este perfil de 480×832, 65 cuadros y descarga a RAM se basa en una ejecución anterior con una L4, pero la calidad y velocidad de esta integración aún no se han medido con GPU. Reservar RAM y disco para decenas de GB de pesos y memoria de trabajo.
2. Instalar [PyTorch CUDA](https://pytorch.org/get-started/locally/) y después las dependencias de `requirements.txt`. Ejecutar `python consumer.py --check`. Si falta la GPU el proceso se detiene sin reclamar una escena ni descargar pesos.
3. Configurar el bucket privado de la API, verificar carga y recuperación y guardar una credencial **solo del motor** (`RENDER_TOKEN` en el Worker; `PEDRO_RENDER_TOKEN` en el entorno del motor). Configurar también `PEDRO_STUDIO_URL` como el origen exacto de la API. No enviar ni guardar secretos en GitHub.
4. Ejecutar `python consumer.py --run-once --storage-confirmed`. Toma un único trabajo de vídeo desde la cola. Usa la descripción como entrada de texto, genera en la GPU, exporta H.264 vertical 9:16, verifica una decodificación estricta y solo entonces sube. Un planificador propio puede ejecutarlo sin intervención. No programa ni activa cómputo pagado.
5. Para una prueba aislada de imagen a vídeo, fuera de la cola: `python render.py --scene escena.txt --first-frame inicio.png --out toma.mp4`. Esto no enlaza aún imágenes por escena desde la API. Las tomas deben revisarse visualmente antes de aprobarlas, especialmente ojos y continuidad del reparto.

Modelo: [Wan 2.2 TI2V-5B](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B-Diffusers).
