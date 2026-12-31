"""Pruebas del adaptador sin descargar pesos. Ejecutar con python -m unittest test_voxcpm2."""
import argparse
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch, MagicMock

import numpy as np
import studio


class VoxTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.args = argparse.Namespace(motor="voxcpm2", voz="Warm voice")
        self.module = MagicMock()
        self.load = self.module.VoxCPM.from_pretrained
        self.model = self.load.return_value
        self.model.tts_model.sample_rate = 48000
        self.model.generate.return_value = np.sin(np.arange(96000) * 0.07) * 0.2
        mock = patch.dict(sys.modules, {"voxcpm": self.module})
        mock.start()
        self.addCleanup(mock.stop)

    def test_design_and_cache(self):
        studio.synthesize("Primera.", self.work, self.args)
        result = studio.synthesize("Segunda.", self.work, self.args)
        self.load.assert_called_once()
        self.model.generate.assert_called_with(text="(Warm voice) Segunda.")
        with wave.open(str(result)) as f:
            self.assertEqual((f.getframerate(), f.getsampwidth()), (48000, 3))

    def test_reference(self):
        src = self.work / "entrada.wav"
        studio.ffmpeg("-f", "lavfi", "-i", "sine=duration=1", src)
        self.args.referencia = str(src)
        studio.synthesize("Hola", self.work, self.args)
        clip = str(self.work / "referencia.wav")
        self.model.generate.assert_called_with(text="(Warm voice) Hola", reference_wav_path=clip)
        with wave.open(clip) as f:
            self.assertEqual(f.getframerate(), 16000)
        self.args.voz = None
        self.args.transcripcion = "Texto."
        studio.synthesize("Hola", self.work, self.args)
        self.model.generate.assert_called_with(text="Hola", reference_wav_path=clip,
                                               prompt_wav_path=clip, prompt_text="Texto.")

    def test_restore_dtype_on_failure(self):
        self.args.voz_cpu_bf16 = True
        self.load.side_effect = OSError("Faltan pesos")
        torch = MagicMock()
        with patch.dict(sys.modules, {"torch": torch}), self.assertRaises(OSError):
            studio.synthesize("Hola", self.work, self.args)
        torch.set_default_dtype.assert_called_with(torch.get_default_dtype.return_value)

    def test_scene_direction(self):
        project = self.work / "project.json"
        (self.work / "foto.png").touch()
        project.write_text('{"escenas":[{"imagen":"foto.png","narracion":"No temas.",'
                           '"interpretacion":"Soft and reassuring"}]}', encoding="utf-8")
        scene = studio.load_project(project)[0][0]
        self.assertEqual(scene.caption, "No temas.")
        studio.synthesize(scene.narration, self.work, self.args, scene.delivery)
        self.model.generate.assert_called_with(text="(Warm voice, Soft and reassuring) No temas.")
        studio.synthesize("Otra escena.", self.work, self.args)
        self.model.generate.assert_called_with(text="(Warm voice) Otra escena.")

    def test_invalid(self):
        for signal in (np.zeros(800), np.array([1., np.nan])):
            self.model.generate.return_value = signal
            with self.assertRaises(ValueError):
                studio.synthesize("Hola", self.work, self.args)

    def test_render(self):
        with patch.object(sys, "argv", ["studio.py", "diagnostico", "--motor", "voxcpm2", "--clips"]):
            studio.main()
        self.load.assert_called_once()
