"""Comprueba el intercambio de flujos y clips con un servidor HTTP de prueba."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
from subprocess import CalledProcessError
import tempfile
from threading import Thread
import unittest
from urllib.parse import parse_qs, urlsplit

from comfy import render_clip
from studio import ffmpeg, validate_clip


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requiere FFmpeg y ffprobe")
class ComfyTest(unittest.TestCase):
    def test_submits_workflow_and_downloads_only_selected_valid_mp4(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as directory:
            root = Path(directory)
            fixture = root / "fixture.mp4"
            ffmpeg("-f", "lavfi", "-i", "testsrc2=s=96x64:r=24:d=0.25", "-c:v", "libx264", fixture)
            good = fixture.read_bytes()
            graph = {node: {"class_type": "SaveVideo", "inputs": {}} for node in ("8", "24")}
            workflow = root / "api.json"
            workflow.write_text(json.dumps(graph), encoding="utf-8")
            requests = []
            payloads = {"toma con espacios.mp4": good, "no-video.mp4": b"texto"}

            class Handler(BaseHTTPRequestHandler):
                def send(self, payload, kind):
                    self.send_response(200)
                    self.send_header("Content-Type", kind)
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)

                def send_json(self, payload):
                    self.send(json.dumps(payload).encode("utf-8"), "application/json")

                def do_POST(self):
                    requests.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                    self.send_json({"prompt_id": "prueba"})

                def do_GET(self):
                    request = urlsplit(self.path)
                    if request.path == "/history/prueba":
                        self.send_json({"prueba": {"status": {"completed": True}, "outputs": {
                            "8": {"images": [{"filename": "no-video.mp4", "type": "output"}]},
                            "24": {"images": [{"filename": "toma con espacios.mp4",
                                               "subfolder": "escena uno", "type": "output"}]},
                        }}})
                    else:
                        query = parse_qs(request.query)
                        requests.append((request.path, query))
                        filename = query.get("filename", [""])[0]
                        self.send(payloads[filename], "video/mp4")

                def log_message(self, *args):
                    pass

            with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                self.addCleanup(thread.join, 3)
                address = f"http://127.0.0.1:{server.server_port}"
                output = root / "entrega.mp4"
                try:
                    render_clip(workflow, output, address, "24", 5, validate_clip)
                    self.assertEqual(output.read_bytes(), good)
                    self.assertEqual(requests[0], ("/prompt", {"prompt": graph}))
                    self.assertEqual(requests[1], ("/view", {
                        "filename": ["toma con espacios.mp4"], "subfolder": ["escena uno"], "type": ["output"],
                    }))
                    with self.assertRaisesRegex(ValueError, "ya existe"):
                        render_clip(workflow, output, address, "24", 5, validate_clip)
                    with self.assertRaisesRegex(ValueError, "encontraron 2"):
                        render_clip(workflow, root / "ambiguo.mp4", address, None, 5, validate_clip)
                    bad = root / "invalido.mp4"
                    with self.assertRaises((ValueError, CalledProcessError)):
                        render_clip(workflow, bad, address, "8", 5, validate_clip)
                    self.assertFalse(bad.exists())
                finally:
                    server.shutdown()


if __name__ == "__main__":
    unittest.main()
