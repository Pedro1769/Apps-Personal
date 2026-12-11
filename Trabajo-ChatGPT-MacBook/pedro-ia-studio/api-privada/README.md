# Pedro IA Studio · API privada

API inicial para conservar proyectos y cola, separada de los motores de vídeo, voz y música. **No cobra ni arranca GPU**. Un trabajo queda pendiente hasta que lo toma un motor. Un MP4 ya existente se puede importar; el API lo identifica como importado, no generado.

## Prueba sin cuentas ni pagos

`node test.mjs /ruta/a/un/clip.mp4` (Node 22.13+). Ejecuta las peticiones contra el Worker con SQLite real y un depósito de archivos de prueba en memoria. Comprueba control de acceso, persistencia de la cola tras reabrir la base, ausencia de trabajos duplicados y recuperación del MP4 byte por byte. No publica el clip.

## Publicación en nube

1. En tu cuenta de Cloudflare, en el plan gratuito, crear una base D1 y aplicar `schema.sql` al entorno remoto. Copiar `wrangler.example.toml` como `wrangler.toml` y rellenar el ID. La publicación real requiere una sesión autorizada y debe verificarse con una prueba de extremo a extremo.
2. Cargar un secreto largo y único `STUDIO_TOKEN` con Wrangler o en el panel de Cloudflare. Crear un `RENDER_TOKEN` distinto **solo** cuando haya un motor disponible. No copiar secretos a GitHub, a un archivo de proyecto ni al chat.
3. Desplegar el Worker en la cuenta del titular. Verificar que `/health` responde y que una ruta privada rechaza peticiones anónimas. Para recuperar archivos, configurar un bucket R2 privado como `ASSETS` solo tras confirmar sus requisitos y costos; la cola sí funciona sin R2. Las salidas de esta primera versión tienen un límite de 50 MB por archivo; para películas se conservan tomas separadas y se añade un exportador por lotes antes de soportar archivos grandes.
4. Para acceso desde el asistente, conectar llamadas de proyecto/cola/consulta con una credencial limitada a este estudio, no a toda la cuenta de Cloudflare. Verificar el acceso en la conversación antes de considerarlo habilitado. El token del motor no da acceso a proyectos ni a descargas de resultados.

## Operaciones

- `POST /v1/projects`: título.
- `GET /v1/projects/:id`: proyecto y trabajos.
- `POST /v1/jobs`: proyecto, escena, tipo (`video`, `narracion` o `musica`) e instrucciones. Requiere `Idempotency-Key`.
- `GET /v1/jobs/:id`: estado. `GET /v1/jobs/:id/result`: archivo privado cuando está listo.
- `PUT /v1/jobs/:id/result`: carga autenticada. El dueño puede importar un archivo con `X-Source: imported`; el motor entrega un archivo con su `X-Job-Lease`.
- `POST /v1/worker/claim`: el motor reclama el siguiente trabajo por tipo. Si no termina, otro motor puede reclamarlo al expirar la reserva de una hora.

Este módulo no crea cuentas, no cambia Pedro IA Studio en producción y no sustituye un motor cinematográfico.
