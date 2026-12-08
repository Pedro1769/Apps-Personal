import argparse,json,subprocess,sys,shutil
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("--fotogramas",type=int,default=17)
p.add_argument("--pasos",type=int,default=4)
p.add_argument("--ancho",type=int,default=96)
p.add_argument("--alto",type=int,default=160)
a=p.parse_args()
base=Path(__file__).resolve().parent
out=base/"salida-abel-ia"
out.mkdir(exist_ok=True)
engine=shutil.which("sd-cli")
if not engine: sys.exit("Falta sd-cli en PATH")
models=[base/"modelos"/n for n in ("wan-vace.gguf","umt5.gguf","wan-vae.safetensors")]
for m in models:
 if not m.is_file(): sys.exit("Falta "+str(m))
data=json.loads((base/"proyecto-abel.json").read_text())
def run(*cmd): subprocess.run(list(map(str,cmd)),check=True)
for i,s in enumerate(data["escenas"],1):
 clip=out/f"toma-{i:02}.mp4"
 if not clip.exists():
  raw=out/f"toma-{i:02}.avi"
  print(f"Generando toma {i}/{len(data['escenas'])}",flush=True)
  run(engine,"-M","vid_gen","--diffusion-model",models[0],"--t5xxl",models[1],"--vae",models[2],"-p",s["accion"],"--backend","cpu","--vae-tiling","--mmap","--params-backend","te=disk","-t","2","--cfg-scale","1","--sampling-method","euler","-W",a.ancho,"-H",a.alto,"--video-frames",a.fotogramas,"--fps","16","--steps",a.pasos,"--seed",42+i,"-o",raw)
  tmp=out/f"temporal-{i:02}.mp4"
  run("ffmpeg","-y","-i",raw,"-an","-c:v","libx264","-pix_fmt","yuv420p",tmp)
  tmp.rename(clip)
  raw.unlink()
 s.pop("accion")
 s["video"]=clip.name
 s["ajuste_video"]="bucle"
manifest=out/"montaje.json"
manifest.write_text(json.dumps(data,ensure_ascii=False,indent=2))
run(sys.executable,base/"studio.py","render",manifest,"--salida",out/"entrega","--motor","say","--formato","vertical")
run(sys.executable,base/"studio.py","diagnostico","--video",out/"entrega"/"video.mp4")
