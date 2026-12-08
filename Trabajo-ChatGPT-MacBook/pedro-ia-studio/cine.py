"""Generación secuencial de tomas IA y montaje, sin sustitución por fotos."""
import argparse
import json
import platform
import subprocess
import sys
from pathlib import Path

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("proyecto", type=Path)
    p.add_argument("--salida", type=Path, required=True)
    for key in ("modelo-video", "codificador-texto", "vae"):
        p.add_argument("--"+key, type=Path, required=True)
    p.add_argument("--motor", choices=["say","espeak-ng"], default="say" if platform.system()=="Darwin" else "espeak-ng")
    p.add_argument("--voz")
    p.add_argument("--fotogramas", type=int, default=33)
    p.add_argument("--pasos", type=int, default=20)
    p.add_argument("--hilos", type=int, default=2)
    a = p.parse_args()
    source = a.proyecto.resolve()
    out = a.salida.resolve()
    if out.exists():
        p.error("La salida debe ser nueva.")
    data = json.loads(source.read_text(encoding="utf-8"))
    scenes = data["escenas"]
    if not scenes:
        p.error("No hay escenas.")
    for s in scenes:
        if not isinstance(s.get("accion"), str) or not s["accion"].strip() or not s.get("imagen"):
            p.error("Cada escena requiere imagen de referencia y accion.")
        if not (source.parent / s["imagen"]).is_file():
            p.error("Falta imagen de referencia.")
        if "planos" in s or "video" in s:
            p.error("Este flujo requiere una referencia por escena.")
    for model in (a.modelo_video,a.codificador_texto,a.vae):
        if not model.is_file():
            p.error("Falta un archivo de pesos: "+str(model))
    out.mkdir(parents=True)
    studio = Path(__file__).with_name("studio.py")
    def run(*args):
        subprocess.run([sys.executable,str(studio),*map(str,args)],check=True)
    for i,s in enumerate(scenes):
        clip = out / ("toma-%03d.mp4" % (i+1))
        run("generar-clip-local",source.parent/s.pop("imagen"),"--prompt",s.pop("accion"),
            "--modelo-video",a.modelo_video.resolve(),"--codificador-texto",a.codificador_texto.resolve(),
            "--vae",a.vae.resolve(),"--salida",clip,"--fotogramas",a.fotogramas,
            "--pasos",a.pasos,"--hilos",a.hilos,"--ahorrar-ram","--semilla",42+i)
        s["video"]=clip.name
        s["ajuste_video"]="bucle"
        s.pop("movimiento",None)
        if s.get("audio"):
            s["audio"]=str((source.parent/s["audio"]).resolve())
    if data.get("musica"):
        data["musica"]=str((source.parent/data["musica"]).resolve())
    manifest=out/"montaje.json"
    manifest.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    voice=["--voz",a.voz] if a.voz else []
    run("render",manifest,"--salida",out/"entrega","--motor",a.motor,*voice)
    run("diagnostico","--video",out/"entrega"/"video.mp4","--motor",a.motor)

if __name__=="__main__":
    main()
