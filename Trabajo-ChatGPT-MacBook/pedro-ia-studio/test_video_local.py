"""Verifica el contrato del motor local y el empaquetado del clip."""
from argparse import Namespace
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from studio import ffmpeg, generate_local_clip, run


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requiere FFmpeg y ffprobe")
class LocalVideoTest(unittest.TestCase):
    def test_packages_the_engine_video_without_overwriting_existing_files(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as directory:
            root = Path(directory)
            fixture = root / "fixture.avi"
            ffmpeg("-f", "lavfi", "-i", "testsrc2=s=112x96:r=16:d=0.55", "-c:v", "mpeg4", fixture)
            tests = [root / name for name in ("rode.png", "wan.gguf", "texto.gguf", "vae.safetensors")]
            for path in tests:
                path.touch()
            image, model, encoder, vae = tests
            output = root / "clip.mp4"
            args = Namespace(imagen=str(image), modelo_video=str(model), codificador_texto=str(encoder),
                             vae=str(vae), prompt="Rode se gira.", ancho=112, alto=96, fotogramas=9,
                             pasos=2, hilos=2, guia=6, ahorrar_ram=True, semilla=42, salida=output)
            real_run = subprocess.run
            calls = []

            def run_fixture(command, **options):
                if command[0] != str(root / "sd-cli"):
                    return real_run(command, **options)
                calls.append(command)
                shutil.copyfile(fixture, command[command.index("-o") + 1])
                return subprocess.CompletedProcess(command, 0)

            with patch("studio.shutil.which", side_effect=lambda name: (
                    str(root / "sd-cli") if name == "sd-cli" else f"/usr/bin/{name}")):
                with patch("studio.subprocess.run", side_effect=run_fixture):
                    generate_local_clip(args)
                    with self.assertRaisesRegex(ValueError, "ya existe"):
                        generate_local_clip(args)
            self.assertEqual(len(calls), 1)
            command = calls[0]
            for option, value in (("-M", "vid_gen"), ("-i", str(image)),
                                  ("--backend", "cpu"), ("--video-frames", "9"),
                                  ("--params-backend", "te=disk")):
                self.assertEqual(command[command.index(option) + 1], value)
            stream = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-of", "json", output))["streams"][0]
            self.assertEqual((stream["codec_name"], stream["width"], stream["height"], stream["nb_frames"]),
                             ("h264", 112, 96, "9"))
