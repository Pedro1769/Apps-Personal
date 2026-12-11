"""One job per invocation; all credentials go only to the explicit Studio origin."""
import argparse, json, os, re, subprocess, sys, tempfile, urllib.error, urllib.request
from pathlib import Path
from urllib.parse import urlsplit

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def api_client(base, token, *, permit_loopback=False):
    u=urlsplit(base)
    if not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in ("","/"):
        raise ValueError("La URL debe ser el origen exacto de tu API.")
    if u.scheme!="https" and not (permit_loopback and u.hostname=="127.0.0.1" and u.scheme=="http"):
        raise ValueError("Se requiere HTTPS.")
    if len(token)<32:
        raise ValueError("Falta PEDRO_RENDER_TOKEN.")
    opener=urllib.request.build_opener(NoRedirect())
    def call(path, method="GET", data=None, headers=None):
        req=urllib.request.Request(base.rstrip("/")+path,data=data,method=method,
            headers={"Authorization":"Bearer "+token,**(headers or {})})
        try:
            with opener.open(req, timeout=45) as reply:
                content=reply.read(65536)
                return reply.status,json.loads(content) if content else None
        except urllib.error.HTTPError as err:
            raise RuntimeError(f"La API respondió HTTP {err.code}; no se marcó ningún resultado como listo.") from None
    return call

def verify_mp4(src):
    subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(src),"-f","null","-"],check=True,timeout=60)
    info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(src)],timeout=20))
    v=next((s for s in info["streams"] if s.get("codec_type")=="video"),{})
    if v.get("codec_name")!="h264" or float(info["format"].get("duration",0))<0.5 or int(v.get("nb_frames",0))<12:
        raise ValueError("El archivo no corresponde a un clip H.264 reproducible.")
    if not 16 <= src.stat().st_size <= 50*1024*1024:
        raise ValueError("La toma supera el límite de almacenamiento o está vacía.")

def run_once(call, produce, verify=verify_mp4):
    status,job=call("/v1/worker/claim","POST",b'{"kind":"video"}',{"Content-Type":"application/json"})
    if status==204:
        return "sin trabajos"
    if status!=200 or job.get("kind")!="video" or not re.fullmatch(r"[a-f0-9-]{36}",job.get("id","")) or not re.fullmatch(r"[a-f0-9-]{36}",job.get("lease","")):
        raise ValueError("Respuesta de cola inválida")
    brief=job.get("brief")
    if not isinstance(brief,str) or not 1<=len(brief)<=6000:
        raise ValueError("Instrucciones de escena inválidas")
    with tempfile.TemporaryDirectory(prefix="pedro-wan-") as tmp:
        directory=Path(tmp)
        prompt,raw,mp4=(directory/n for n in ("escena.txt","modelo.mp4","resultado.mp4"))
        prompt.write_text(brief,encoding="utf-8")
        produce(prompt,raw)
        subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-y","-i",str(raw),"-an","-vf",
            "scale=468:832:force_original_aspect_ratio=increase,crop=468:832,setsar=1",
            "-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart","-crf","20",str(mp4)],
            check=True,timeout=150)
        verify(mp4)
        status,data=call("/v1/jobs/"+job["id"]+"/result","PUT",mp4.read_bytes(),
            {"Content-Type":"video/mp4","X-Job-Lease":job["lease"]})
        if status!=200 or data.get("status")!="ready" or data.get("source")!="rendered":
            raise RuntimeError("El servidor no confirmó el MP4.")
    return "listo: "+job["id"]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--check",action="store_true")
    p.add_argument("--run-once",action="store_true")
    p.add_argument("--storage-confirmed",action="store_true",
        help="Usar solo tras probar carga y descarga del almacenamiento privado de la API.")
    args=p.parse_args()
    if not args.run_once and not args.check:
        p.error("Selecciona --check o --run-once.")
    from render import preflight
    try:
        gpu=preflight()
        print("GPU apta para la receta:",gpu,flush=True)
        if not args.run_once:
            return
        if not args.storage_confirmed:
            p.error("Almacenamiento privado no verificado; no se reclamó ningún trabajo.")
        call=api_client(os.environ.get("PEDRO_STUDIO_URL",""),os.environ.get("PEDRO_RENDER_TOKEN",""))
        def produce(prompt,raw):
            cmd=[sys.executable,str(Path(__file__).with_name("render.py")),"--scene",str(prompt),"--out",str(raw)]
            subprocess.run(cmd,check=True,timeout=45*60)
        print(run_once(call,produce))
    except (ValueError,RuntimeError,subprocess.SubprocessError,OSError) as exc:
        p.exit(2,str(exc)+"\n")
if __name__=="__main__":
    main()
