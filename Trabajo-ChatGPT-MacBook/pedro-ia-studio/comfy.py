"""Exporta el MP4 de un flujo de trabajo ejecutado en un ComfyUI propio."""
import ipaddress
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def local_endpoint(url):
    parts = urlsplit(url)
    if (parts.scheme != "http" or not parts.hostname or parts.username is not None
            or parts.path.rstrip("/") or parts.query or parts.fragment):
        raise ValueError("Indica una dirección HTTP local de ComfyUI, por ejemplo http://127.0.0.1:8188.")
    if parts.hostname != "localhost":
        try:
            address = ipaddress.ip_address(parts.hostname)
        except ValueError:
            raise ValueError("Usa localhost o la dirección IP privada de tu servidor ComfyUI.") from None
        if not (address.is_loopback or (address.is_private and not address.is_unspecified)):
            raise ValueError("La dirección de ComfyUI debe pertenecer a tu equipo o red privada.")
    if parts.port == 0:
        raise ValueError("El puerto de ComfyUI debe ser mayor que cero.")
    return url.rstrip("/")


def open_response(opener, url, data=None):
    request = Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    try:
        return opener.open(request, timeout=15)
    except HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise ValueError(f"ComfyUI respondió HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise ValueError(f"No se pudo contactar con ComfyUI: {exc.reason}") from exc


def read_json(opener, url, data=None):
    with open_response(opener, url, data) as response:
        result = json.load(response)
    if not isinstance(result, dict):
        raise ValueError("ComfyUI devolvió una respuesta JSON inesperada.")
    return result


def load_workflow(path, node):
    graph = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(graph, dict) or not graph or not all(
            isinstance(item, dict) and isinstance(item.get("class_type"), str)
            and isinstance(item.get("inputs"), dict) for item in graph.values()):
        raise ValueError("Exporta el flujo de ComfyUI en formato API, con sus nodos y entradas.")
    if node is not None and node not in graph:
        raise ValueError(f"El nodo {node} no existe en el flujo.")
    return graph


def await_completion(opener, url, job_id, wait_seconds, poll_seconds):
    deadline = time.monotonic() + wait_seconds
    while True:
        entry = read_json(opener, f"{url}/history/{quote(job_id, safe='')}").get(job_id)
        if entry is not None:
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                for event in status.get("messages", []):
                    if len(event) == 2 and event[0] == "execution_error" and isinstance(event[1], dict):
                        detail = event[1].get("exception_message", "")
                        raise ValueError(f"Falló el flujo de ComfyUI: {detail}")
                raise ValueError("Falló el flujo de ComfyUI. Consulta el historial del servidor.")
            if status.get("completed") or "outputs" in entry:
                return entry.get("outputs", {})
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError(f"Se agotó la espera por {job_id}. El trabajo puede seguir en ComfyUI.")
        time.sleep(min(remaining, poll_seconds))


def select_mp4(outputs, node):
    groups = [outputs.get(node, {})] if node is not None else outputs.values()
    videos = []
    for group in groups:
        for key in ("videos", "gifs", "images"):
            for media in group.get(key, []):
                if (media.get("type") == "output" and isinstance(media.get("filename"), str)
                        and Path(media["filename"]).suffix.lower() == ".mp4"):
                    videos.append(media)
    if len(videos) != 1:
        raise ValueError(f"Se esperaba una salida MP4 y se encontraron {len(videos)}. "
                         "Configura Guardar vídeo en MP4 o elige un nodo con --nodo-salida.")
    return videos[0]


def render_clip(workflow, output, server, node, wait_seconds, validate, poll_seconds=2):
    base = local_endpoint(server)
    if not math.isfinite(wait_seconds) or wait_seconds <= 0:
        raise ValueError("'--espera' debe ser un número positivo de segundos.")
    if output.suffix.lower() != ".mp4" or not output.parent.is_dir():
        raise ValueError("La salida debe ser un archivo .mp4 en una carpeta que ya exista.")
    if output.exists() or output.is_symlink():
        raise ValueError(f"La salida ya existe: {output}")
    graph = load_workflow(workflow, node)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    queued = read_json(opener, f"{base}/prompt", json.dumps({"prompt": graph}).encode("utf-8"))
    job_id = queued.get("prompt_id")
    if not isinstance(job_id, str) or not job_id:
        raise ValueError(f"ComfyUI no aceptó el flujo: {queued}")
    print(f"Trabajo enviado a ComfyUI: {job_id}", flush=True)
    outputs = await_completion(opener, base, job_id, wait_seconds, poll_seconds)
    video = select_mp4(outputs, node)
    query = urlencode({"filename": video["filename"], "subfolder": video.get("subfolder", ""), "type": "output"})
    with tempfile.TemporaryDirectory(prefix=".pedro-clip-", dir=output.parent) as temp:
        downloaded = Path(temp) / "clip.mp4"
        with open_response(opener, f"{base}/view?{query}") as response, downloaded.open("wb") as file:
            shutil.copyfileobj(response, file, 1024 * 1024)
        validate(downloaded)
        os.link(downloaded, output)
    print(f"Clip guardado en {output}")
