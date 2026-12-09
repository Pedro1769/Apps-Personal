import argparse,json,subprocess,sys,shutil,math
from studio import select_mac_voice
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("--fotogramas",type=int,default=33)
p.add_argument("--pasos",type=int,default=8)
p.add_argument("--ancho",type=int,default=96)
p.add_argument("--alto",type=int,default=160)
p.add_argument("--voz")
p.add_argument("--sd-cli", help="Ruta al ejecutable sd-cli")
p.add_argument("--proyecto",default="proyecto-jairo-prueba.json")
p.add_argument("--autorizar-produccion-experimental", action="store_true", help="Solo tras validar visualmente una toma con esta configuracion")
a=p.parse_args()
if not a.autorizar_produccion_experimental:
 sys.exit("Produccion WAN experimental bloqueada: la calidad visual no esta validada. No se generaron tomas.")
base=Path(__file__).resolve().parent
project=Path(a.proyecto)
if not project.is_absolute(): project=base/project
out=base/f"salida-{project.stem}-{a.ancho}x{a.alto}-{a.fotogramas}f-{a.pasos}p"
out.mkdir(exist_ok=True)
engine=shutil.which(a.sd_cli or "sd-cli")
if not engine and not a.sd_cli:
 import os
 for root in (base, base.parent, Path.home()/"Proyectos"):
  candidates=sorted(x for x in root.rglob("sd-cli") if x.is_file() and os.access(x,os.X_OK))
  if candidates:
   engine=str(candidates[0].resolve())
   break
if not engine: sys.exit("No se encontro sd-cli. Indica su ruta con --sd-cli /ruta/al/sd-cli")
print("Motor WAN:",engine,flush=True)
models=[base/"modelos"/n for n in ("wan-vace.gguf","umt5.gguf","wan-vae.safetensors")]
for m in models:
 if not m.is_file(): sys.exit("Falta "+str(m))
data=json.loads(project.read_text())
def run(*cmd): subprocess.run(list(map(str,cmd)),check=True)
voice=select_mac_voice(a.voz)
def duration(path):
 return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(path)],text=True).strip())
for i,s in enumerate(data["escenas"],1):
 audio=out/f"voz-{i:02}.aiff"
 run("say","-v",voice,"-r","158","-o",audio,s["narracion"])
 total=duration(audio)
 elapsed=0
 j=0
 shots=[]
 while elapsed<total+0.15:
  j+=1
  clip=out/f"toma-{i:02}-{j:03}.mp4"
  if not clip.exists():
   raw=clip.with_suffix(".avi")
   raw.unlink(missing_ok=True)
   print(f"Escena {i}, toma {j}, {elapsed:.1f}/{total:.1f} s",flush=True)
   angle=["wide establishing shot","medium shot from a different angle","close detail shot","slow tracking shot"][ (j-1)%4 ]
   run(engine,"-M","vid_gen","--diffusion-model",models[0],"--t5xxl",models[1],"--vae",models[2],"-p",s["accion"]+", "+angle,"--backend","cpu","--vae-tiling","--mmap","--params-backend","te=disk","-t","2","--cfg-scale","1","--sampling-method","euler","-W",a.ancho,"-H",a.alto,"--video-frames",a.fotogramas,"--fps","16","--steps",a.pasos,"--seed",42+i*1000+j,"-o",raw)
   tmp=clip.with_suffix(".tmp.mp4")
   run("ffmpeg","-y","-i",raw,"-an","-c:v","libx264","-pix_fmt","yuv420p",tmp)
   tmp.rename(clip)
   raw.unlink()
  length=duration(clip)
  if length<1: sys.exit("Toma demasiado corta: "+str(clip))
  # Reserve a margin for frame rounding in the final montage.
  elapsed+=math.floor(length*16)/16-0.125
  shots.append({"video":clip.name,"hasta":round(elapsed,3)})
  if elapsed>=total-0.1: break
 shots[-1].pop("hasta")
 s.pop("accion")
 s["audio"]=audio.name
 s["planos"]=shots
manifest=out/"montaje.json"
manifest.write_text(json.dumps(data,ensure_ascii=False,indent=2))
run(sys.executable,base/"studio.py","render",manifest,"--salida",out/"entrega","--motor","say","--formato","vertical")
run(sys.executable,base/"studio.py","diagnostico","--video",out/"entrega"/"video.mp4")
