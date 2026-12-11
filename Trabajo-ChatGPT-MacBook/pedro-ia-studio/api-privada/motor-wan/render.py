"""Wan 2.2 runs on the worker's GPU, not at the Cloudflare endpoint."""
import argparse, importlib.util, shutil
from pathlib import Path

MODEL = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"

def preflight():
    missing = [m for m in ("torch", "diffusers", "accelerate") if importlib.util.find_spec(m) is None]
    tools = [name for name in ("ffmpeg", "ffprobe") if not shutil.which(name)]
    if tools:
        raise RuntimeError("Faltan " + ", ".join(tools))
    if importlib.util.find_spec("torch") is None:
        raise RuntimeError("PyTorch/CUDA no está instalado; no se reclamó ningún trabajo.")
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("No hay GPU CUDA disponible; no se reclamó ningún trabajo.")
    g = torch.cuda.get_device_properties(0)
    if g.total_memory < 20 * 2**30 or not torch.cuda.is_bf16_supported():
        raise RuntimeError("Esta receta requiere BF16 y al menos 20 GiB; se recomienda probar con 24 GB o más.")
    if missing:
        raise RuntimeError("Faltan dependencias: " + ", ".join(missing))
    return g.name

def render(prompt, out, *, seed=42, first_frame=None):
    import torch
    from diffusers import AutoencoderKLWan, WanImageToVideoPipeline, WanPipeline
    from diffusers.utils import export_to_video
    from PIL import Image, ImageOps
    vae = AutoencoderKLWan.from_pretrained(MODEL, subfolder="vae", torch_dtype=torch.float32)
    cls = WanImageToVideoPipeline if first_frame else WanPipeline
    pipe = cls.from_pretrained(MODEL, vae=vae, torch_dtype=torch.bfloat16, low_cpu_mem_usage=True)
    pipe.enable_model_cpu_offload()
    pipe.vae.enable_tiling()
    kwargs = {}
    if first_frame:
        with Image.open(first_frame) as image:
            kwargs["image"] = ImageOps.fit(image.convert("RGB"), (480, 832))
    with torch.inference_mode():
        frames = pipe(prompt=prompt, negative_prompt=(
            "static frame, face morphing, distorted hands, warped eyes, changing clothes, flicker, watermark, text"
        ), height=832, width=480, num_frames=65, num_inference_steps=25,
            guidance_scale=5.0, generator=torch.Generator(device="cuda").manual_seed(seed), **kwargs).frames[0]
    export_to_video(frames, str(out), fps=24)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--doctor",action="store_true")
    p.add_argument("--scene", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--first-frame", type=Path)
    args=p.parse_args()
    try:
        print("GPU:",preflight(),flush=True)
    except RuntimeError as exc:
        p.exit(2, str(exc)+"\n")
    if args.doctor:
        return
    if not args.scene or not args.out:
        p.error("--scene y --out son requeridos")
    render(args.scene.read_text(encoding="utf-8"),args.out,first_frame=args.first_frame)
if __name__=="__main__":
    main()
