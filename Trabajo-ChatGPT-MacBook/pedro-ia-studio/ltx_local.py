"""Pedro IA Studio · generación local experimental con LTX-Video 0.9.x.

Requiere PyTorch, Diffusers, transformers, accelerate, sentencepiece,
Pillow, safetensors, FFmpeg y una copia completa de Lightricks/LTX-Video
en formato Diffusers con su licencia. No descarga modelos. CPU es experimental
y puede agotar la RAM. Usar un equipo con suficiente memoria.
python ltx_local.py foto.png --modelo modelos/ltx --prompt "Slow head turn" --salida plano.mp4
"""
import argparse
import os
from pathlib import Path
import tempfile
import subprocess
from studio import ffmpeg, validate_clip, require_program

def generar(imagen, modelo, prompt, salida, dispositivo="cuda", semilla=42):
    from PIL import Image, ImageOps
    if salida.suffix.lower() != ".mp4" or os.path.lexists(salida):
        raise ValueError("Usa una ruta MP4 nueva.")
    if not prompt.strip():
        raise ValueError("Falta la acción.")
    for programa in ("ffmpeg", "ffprobe"):
        require_program(programa)
    with Image.open(imagen) as foto:
        if getattr(foto, "n_frames", 1) != 1:
            raise ValueError("Se requiere una imagen fija.")
        inicio = ImageOps.fit(ImageOps.exif_transpose(foto).convert("RGB"), (288,512))
    if not (modelo / "model_index.json").is_file():
        raise ValueError(f"Falta {modelo}/model_index.json. Instala LTX-Video en formato Diffusers.")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import torch
    from diffusers import LTXImageToVideoPipeline
    if dispositivo == "cuda" and not (torch.cuda.is_available() and torch.cuda.is_bf16_supported()):
        raise ValueError("Esta configuración requiere CUDA con BF16.")
    dtype = torch.bfloat16 if dispositivo == "cuda" else torch.float32
    motor = LTXImageToVideoPipeline.from_pretrained(
        str(modelo.resolve()), local_files_only=True, torch_dtype=dtype, use_safetensors=True)
    if dispositivo == "cuda":
        motor.enable_model_cpu_offload()
    else:
        motor.to("cpu")
    cuadros = motor(image=inicio, prompt=prompt, width=288, height=512,
                    num_frames=49, frame_rate=24, num_inference_steps=30,
                    generator=torch.Generator(device="cpu").manual_seed(semilla),
                    output_type="pil").frames[0]
    exportar(cuadros, salida)

def exportar(cuadros, salida):
    if len(cuadros) != 49 or all(c.tobytes() == cuadros[0].tobytes() for c in cuadros[1:]):
        raise ValueError("Secuencia incompleta o estática.")
    with tempfile.TemporaryDirectory(dir=salida.resolve().parent) as tmp:
        for i, cuadro in enumerate(cuadros):
            cuadro.save(Path(tmp) / f"{i:03}.png")
        video = Path(tmp) / "video.mp4"
        ffmpeg("-framerate", "24", "-i", Path(tmp)/"%03d.png", "-c:v", "libx264",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", video)
        validate_clip(video)
        os.link(video, salida)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("imagen", type=Path)
    p.add_argument("--modelo", type=Path, required=True)
    p.add_argument("--prompt", required=True)
    p.add_argument("--salida", type=Path, required=True)
    p.add_argument("--dispositivo", choices=["cuda","cpu"], default="cuda")
    p.add_argument("--semilla", type=int, default=42)
    try:
        generar(**vars(p.parse_args()))
    except (ValueError, RuntimeError, ImportError, OSError, subprocess.CalledProcessError) as error:
        p.exit(1, f"Error LTX: {error}\n")
