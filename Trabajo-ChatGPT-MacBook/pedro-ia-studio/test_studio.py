"""Pruebas reproducibles sin servicios externos, modelos ni medios descargados."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from studio import captions_for_scene, ffmpeg, run


HERE = Path(__file__).resolve().parent


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requiere FFmpeg y ffprobe")
class RenderTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix=".prueba-", dir=HERE)
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        for color, name in (("red", "escena uno.jpg"), ("blue", "escena dos.jpg")):
            ffmpeg("-f", "lavfi", "-i", f"color={color}:s=128x96", "-frames:v", "1", self.work / name)
        for frequency, duration, name in ((440, 1.12, "voz.wav"), (880, 0.31, "musica.wav")):
            ffmpeg("-f", "lavfi", "-i", f"sine=frequency={frequency}:duration={duration}", self.work / name)
        self.project = self.work / "proyecto.json"
        self.data = {
            "escenas": [
                {"imagen": "escena uno.jpg", "narracion": "Él llegó al amanecer.", "audio": "voz.wav"},
                {"imagen": "escena dos.jpg", "narracion": "¿Qué sucedió después?", "audio": "voz.wav"},
            ],
            "musica": "musica.wav",
        }

    def execute(self, *args):
        self.project.write_text(json.dumps(self.data), encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(HERE / "studio.py"), "render", str(self.project),
             "--salida", str(self.work / "entrega"), *args],
            capture_output=True, text=True,
        )

    def probe(self):
        video = self.work / "entrega" / "video.mp4"
        return json.loads(run("ffprobe", "-v", "error", "-show_streams", "-of", "json", video))["streams"]

    def test_imports_moving_clips_with_loop_and_freeze_in_horizontal_export(self):
        clip = self.work / "clip con movimiento.mp4"
        ffmpeg("-f", "lavfi", "-i", "color=red:s=128x96:r=24:d=0.5",
               "-f", "lavfi", "-i", "color=blue:s=128x96:r=24:d=0.5",
               "-f", "lavfi", "-i", "sine=frequency=2000:duration=1",
               "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-map", "2:a",
               "-c:v", "libx264", "-c:a", "aac", clip)
        del self.data["musica"]
        self.data["escenas"] = [
            {"video": clip.name, "ajuste_video": "bucle", "narracion": "Un clip en bucle.", "audio": "voz.wav"},
            {"video": clip.name, "narracion": "Un clip con pausa.", "audio": "voz.wav"},
            {"imagen": "escena dos.jpg", "movimiento": "fijo", "narracion": "Una imagen.", "audio": "voz.wav"},
        ]
        result = self.execute("--formato", "horizontal", "--subtitulos-separables")
        self.assertEqual(result.returncode, 0, result.stderr)
        picture, sound, captions = self.probe()
        self.assertEqual((picture["width"], picture["height"]), (960, 540))
        self.assertEqual(picture["nb_frames"], "99")
        self.assertAlmostEqual(float(sound["duration"]), float(picture["duration"]), places=2)
        self.assertEqual(captions["codec_name"], "mov_text")
        video = self.work / "entrega" / "video.mp4"
        # La primera escena vuelve a rojo. La segunda conserva su cuadro final azul.
        for time, channel in (("0.125", 0), ("0.667", 2), ("1.125", 0),
                              ("1.500", 0), ("2.000", 2), ("2.500", 2), ("2.875", 2)):
            frame = subprocess.check_output([
                "ffmpeg", "-v", "error", "-ss", time, "-i", str(video), "-frames:v", "1",
                "-vf", "scale=2:2", "-pix_fmt", "rgb24", "-f", "rawvideo", "-threads", "1", "-",
            ])
            self.assertGreater(frame[channel], 220, f"Fotograma en {time} s")
        # La narración tiene una cola de silencio mientras el audio del clip se descarta.
        sound_tail = subprocess.run([
            "ffmpeg", "-hide_banner", "-ss", "1.20", "-i", str(video), "-t", "0.08",
            "-vn", "-af", "volumedetect", "-f", "null", "-",
        ], capture_output=True, text=True, check=True)
        peak = re.search(r"max_volume: (-?[\d.]+) dB", sound_tail.stderr)
        self.assertIsNotNone(peak)
        self.assertLess(float(peak[1]), -45)

    def test_render_burned_captions_and_looped_music(self):
        result = self.execute()
        self.assertEqual(result.returncode, 0, result.stderr)
        picture, sound = self.probe()
        self.assertEqual((picture["codec_name"], picture["width"], picture["height"]),
                         ("h264", 540, 960))
        self.assertEqual(picture["nb_frames"], "66")
        self.assertEqual(sound["codec_name"], "aac")
        self.assertAlmostEqual(float(sound["duration"]), 2.75, places=2)
        srt = (self.work / "entrega" / "subtitulos.srt").read_text(encoding="utf-8")
        self.assertEqual(srt, "1\n00:00:00,000 --> 00:00:01,375\nÉl llegó al amanecer.\n\n"
                         "2\n00:00:01,375 --> 00:00:02,750\n¿Qué sucedió después?\n")
        video = self.work / "entrega" / "video.mp4"
        # Comprueba ambas imágenes y el texto incrustado desde el primer fotograma.
        for time, color in (("0", "red"), ("1.5", "blue")):
            frame = subprocess.check_output([
                "ffmpeg", "-v", "error", "-ss", time, "-i", str(video), "-frames:v", "1",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "1", "-",
            ])
            red, _, blue = frame[:3]
            self.assertGreater(red if color == "red" else blue, 220)
            subtitles_area = frame[650 * 540 * 3:]
            self.assertTrue(any(min(subtitles_area[i:i + 3]) > 230
                                for i in range(0, len(subtitles_area), 3)))
        # El último cuarto de segundo tiene silencio de voz y música todavía audible.
        audio = subprocess.run([
            "ffmpeg", "-hide_banner", "-ss", "2.60", "-i", str(video), "-t", "0.10",
            "-vn", "-af", "volumedetect", "-f", "null", "-",
        ], capture_output=True, text=True, check=True)
        peak = re.search(r"max_volume: (-?[\d.]+) dB", audio.stderr)
        self.assertIsNotNone(peak)
        self.assertGreater(float(peak[1]), -50)
        self.assertNotEqual(self.execute().returncode, 0)

    def test_selectable_subtitles_without_music(self):
        del self.data["musica"]
        result = self.execute("--calidad", "720", "--subtitulos-separables")
        self.assertEqual(result.returncode, 0, result.stderr)
        picture, sound, captions = self.probe()
        self.assertEqual((picture["width"], picture["height"]), (720, 1280))
        self.assertEqual((sound["codec_name"], captions["codec_name"]), ("aac", "mov_text"))
        self.assertEqual(captions["tags"]["language"], "spa")
        verified = run(sys.executable, HERE / "studio.py", "diagnostico", "--video",
                       self.work / "entrega" / "video.mp4")
        self.assertIn("720 × 1280", verified)
        self.assertIn("pista de subtítulos seleccionable", verified)

    def test_cuts_at_exact_frames_under_one_narration(self):
        self.data = {"escenas": [{
            "narracion": "Una narración para tres planos.", "audio": "voz.wav",
            "planos": [
                {"imagen": "escena uno.jpg", "hasta": 0.25},
                {"imagen": "escena dos.jpg", "hasta": 0.75},
                {"imagen": "escena uno.jpg"},
            ],
        }]}
        result = self.execute("--subtitulos-separables")
        self.assertEqual(result.returncode, 0, result.stderr)
        picture, sound, _ = self.probe()
        self.assertEqual(picture["nb_frames"], "33")
        self.assertAlmostEqual(float(sound["duration"]), 1.375, places=2)
        video = self.work / "entrega" / "video.mp4"
        for frame, channel in ((5, 0), (6, 2), (17, 2), (18, 0)):
            pixels = subprocess.check_output([
                "ffmpeg", "-v", "error", "-i", str(video), "-frames:v", "1",
                "-vf", f"select=eq(n\\,{frame}),scale=2:2",
                "-pix_fmt", "rgb24", "-f", "rawvideo", "-threads", "1", "-",
            ])
            self.assertGreater(pixels[channel], 220, f"Fotograma {frame}")
        srt = (self.work / "entrega" / "subtitulos.srt").read_text(encoding="utf-8")
        self.assertEqual(srt, "1\n00:00:00,000 --> 00:00:01,375\nUna narración para tres planos.\n")

    def test_rejects_a_cut_after_the_narration(self):
        scene = self.data["escenas"][0]
        image = scene.pop("imagen")
        scene["planos"] = [{"imagen": image, "hasta": 2}, {"imagen": image}]
        result = self.execute()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("antes del final de la escena", result.stderr)
        self.assertFalse((self.work / "entrega").exists())

    def test_missing_file_leaves_no_delivery(self):
        self.data["escenas"][0]["imagen"] = "no-existe.jpg"
        result = self.execute()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no-existe.jpg", result.stderr)
        self.assertFalse((self.work / "entrega").exists())

    def test_corrupt_image_leaves_no_delivery(self):
        (self.work / "escena dos.jpg").write_text("archivo dañado", encoding="utf-8")
        result = self.execute()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("FFmpeg".lower(), result.stderr.lower())
        self.assertFalse((self.work / "entrega").exists())
        self.assertFalse(any(self.work.glob(".pedro-ia-*")))

    def test_prompt_requires_model(self):
        scene = self.data["escenas"][0]
        del scene["imagen"]
        scene["prompt"] = "A path at sunrise"
        result = self.execute()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--modelo", result.stderr)
        self.assertFalse((self.work / "entrega").exists())

    @unittest.skipUnless(shutil.which("espeak-ng"), "Requiere eSpeak NG")
    def test_synthesizes_latin_american_spanish(self):
        del self.data["musica"]
        for scene in self.data["escenas"]:
            del scene["audio"]
        result = self.execute("--motor", "espeak-ng")
        self.assertEqual(result.returncode, 0, result.stderr)
        picture, sound = self.probe()
        self.assertGreater(float(sound["duration"]), 2)
        self.assertAlmostEqual(float(sound["duration"]), float(picture["duration"]), places=1)


class CaptionsTest(unittest.TestCase):
    def test_long_text_wraps_and_preserves_scene_boundaries(self):
        cards = list(captions_for_scene("Una frase de prueba con muchas palabras. " * 4, 24, 264, 5))
        self.assertGreater(len(cards), 1)
        self.assertTrue(cards[0].startswith("5\n00:00:01,000"))
        self.assertIn("--> 00:00:11,000", cards[-1])
        for card in cards:
            for line in card.splitlines()[2:]:
                self.assertLessEqual(len(line), 32)


if __name__ == "__main__":
    unittest.main()
