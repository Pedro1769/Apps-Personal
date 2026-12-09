#!/usr/bin/env bash
# Prueba aislada AnimateDiff. No modifica el motor Wan ni descarga pesos.
set -euo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$PWD"
src="$root/herramientas/stable-diffusion.cpp"
bin="$src/build/bin/sd-cli"
template="$src/dgl-templates/animatediff/animatediff-realisticvision-v6-img2video.dgl"
if [[ ! -x "$bin" ]]; then bin="$(command -v sd-cli || true)"; fi
if [[ -z "$bin" || ! -f "$template" ]]; then
  echo "No está instalada una versión con AnimateDiff/DGL. No se descargará nada automáticamente."
  exit 2
fi
if [[ $# -ne 3 ]]; then
  echo "Uso: bash prueba_animatediff.sh IMAGEN SD15_CHECKPOINT MOTION_V3"
  echo "Verifica primero soporte DGL sin cargar modelos:"
  "$bin" -M dgl --script "$template" --check
  exit 0
fi
for f in "$@"; do [[ -f "$f" ]] || { echo "Falta archivo: $f"; exit 2; }; done
command -v python3 >/dev/null
command -v ffmpeg >/dev/null
out="$root/salida-prueba-animatediff"
mkdir -p "$out"
python3 - "$template" "$out" "$@" <<'PY'
import json, pathlib, re, sys
template, out, image, weights, motion = sys.argv[1:]
s = pathlib.Path(template).read_text()
values = dict(input_path=str(pathlib.Path(image).resolve()), weights=str(pathlib.Path(weights).resolve()), model_path=str(pathlib.Path(motion).resolve()), output_path=str(pathlib.Path(out,'clip.avi').resolve()), prompt="cinematic realistic biblical man, natural breathing, subtle head turn, consistent face, natural lighting", negative_prompt="distorted face, flickering, warped eyes, malformed hands", width=384,height=384,frames=8,fps=8,steps=20,strength=0.45)
for k,v in values.items():
    s,n = re.subn(r'^([ \t]*'+re.escape(k)+r'\s*=\s*).+$',lambda m:m.group(1)+json.dumps(v),s,count=1,flags=re.M)
    if n!=1: raise SystemExit("Plantilla incompatible: "+k)
pathlib.Path(out,'prueba.dgl').write_text(s)
PY
"$bin" -M dgl --script "$out/prueba.dgl" --check
# Límite de 20 min para no repetir una producción larga sin evidencia.
python3 - "$bin" "$out" <<'PY'
import pathlib, subprocess, sys
binary,out=sys.argv[1:]
p=pathlib.Path(out)
with (p/'render.log').open('w') as log:
    try:
        subprocess.run([binary,'-M','dgl','--script',str(p/'prueba.dgl')],stdout=log,stderr=subprocess.STDOUT,timeout=1200,check=True)
    except subprocess.TimeoutExpired:
        raise SystemExit("Prueba detenida a los 20 minutos; revisar render.log.")
PY
ffmpeg -hide_banner -loglevel error -y -i "$out/clip.avi" -c:v libx264 -pix_fmt yuv420p "$out/clip.mp4"
echo "Prueba de movimiento (1 segundo, sin interpolación): $out/clip.mp4"
