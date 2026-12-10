"""Onesíforo V2: reference-conditioned shots, audio mastering, resumable checkpoints."""
import argparse, asyncio, json, pathlib, subprocess, sys, wave, math, array
from pathlib import Path
SCENES = [
("Muchos le dieron la espalda a Pablo cuando estaba encarcelado.", "A lonely elderly Jewish apostle Paul, grey beard, coarse grey tunic, sitting in chains in a dark ancient Roman prison. Two visitors turn away outside the doorway. Cinematic historical realism, subtle natural human motion, warm torchlight."),
("Pero hubo un hombre que hizo todo lo contrario.", "Middle-aged Jewish man with dark curly hair, short dark beard, rough brown linen cloak, stops in a Roman street and looks determined. Cinematic historical realism, tracking shot, warm dusk light."),
("Su nombre era Onesíforo.", "Portrait of the same middle-aged Jewish man with dark curly hair, short dark beard, rough brown linen cloak, his eyes full of resolve, walking past Roman stone architecture. Natural breathing and head movement."),
("Cuando llegó a Roma, buscó a Pablo diligentemente hasta encontrarlo.", "Onesiphorus with dark curly hair and short beard, brown linen cloak, searching a crowded ancient Roman street, asking a passerby for directions, believable natural gestures, cinematic historical realism."),
("No se avergonzó de sus cadenas y muchas veces le dio ánimo.", "Inside a dim Roman prison, the brown-cloaked visitor approaches the grey-bearded elderly apostle Paul in chains, kneels beside him with compassion. Warm shaft of light, cinematic realism."),
("Hay personas que solo permanecen contigo mientras Dios te permite estar en lugares de honra.", "A biblical era man in a plain linen robe sits alone in a stone courtyard while several people walk away, wide cinematic shot, melancholy, realistic motion."),
("Pero el verdadero amor se manifiesta cuando alguien decide acompañarte en tus momentos más oscuros.", "Onesiphorus in rough brown linen cloak comforts elderly Paul sitting in a Roman prison, gentle hand on his shoulder, soft light across faces, cinematic close-up."),
("No seas solamente quien celebra las victorias de los demás.", "Ancient Roman street at twilight, people walk past a lonely man, one compassionate visitor stops and turns toward him. Realistic cinematic biblical drama."),
("Sé también quien los busca cuando todos se han marchado.", "Onesiphorus and elderly apostle Paul sit together in a dark Roman prison, warm sunlight enters through a narrow opening, hopeful expression and natural motion, cinematic ending."),
]
def run(args, **kw):
    return subprocess.run(args, check=True, **kw)
def probe(path):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=nw=1:nk=1',str(path)],text=True))
def valid(path):
    try: return path.is_file() and probe(path)>0
    except (ValueError, OSError, subprocess.SubprocessError): return False

def ass_time(s):
    c=round(s*100); return f'{c//360000}:{c//6000%60:02}:{c//100%60:02}.{c%100:02}'
async def voice(text,path):
    import edge_tts
    await edge_tts.Communicate(text,'es-CO-GonzaloNeural',rate='-5%').save(str(path))
def ambient(path, duration):
    sr=24000
    notes=[130.81,164.81,196.0,220.0]
    buf=array.array('h')
    for i in range(int(sr*duration)):
        t=i/sr; chord=int(t/4)%len(notes); x=notes[chord]; a=t%4
        val=sum(math.sin(2*math.pi*x*k*t)*math.exp(-a*(0.7+0.2*k))/(k*k) for k in (1,2,3))
        buf.append(int(1100*val*min(1,t, max(0,duration-t))))
    with wave.open(str(path),'wb') as w: w.setparams((1,2,sr,0,'NONE','not compressed')); w.writeframes(buf.tobytes())

ERA = "Live action historical film, Rome in 65 AD, first century Roman Empire. Photorealistic human skin, handwoven undyed wool and linen, leather sandals, stone and timber architecture, oil lamps, muted earth tones, cinematic 35mm film."
NEG = "modern clothing, jeans, t-shirt, buttons, zipper, suit, modern city, concrete apartment, electric lights, automobiles, plastic, contemporary prison, CGI, cartoon, text, watermark, disfigured face, extra fingers"
PAUL = "elderly Mediterranean Jewish man, thin face, receding grey hair, short grey beard, coarse grey linen tunic"
ONES = "middle-aged Mediterranean Jewish man, dark curly hair, short black beard, ochre brown wool cloak over cream linen tunic"
KEYS = [
(PAUL, "Paul seated alone behind ancient iron bars in a dim stone prison", "paul"),
(ONES, "Onesiphorus determined, walking beside Roman limestone colonnades", "ones"),
(ONES, "close portrait of Onesiphorus in a Roman stone alley", "ones"),
(ONES, "Onesiphorus asks a Roman passerby for directions near ancient stone arch", "ones"),
(PAUL+" and "+ONES, "two men meet face to face in prison; visitor kneels beside Paul, shackles visible", "both"),
(PAUL, "Paul seated alone, distant visitors depart through shadowy stone doorway", "paul"),
(PAUL+" and "+ONES, "two men sit close together, visitor comforts Paul, both faces visible", "both"),
(ONES, "Onesiphorus walking alone toward prison gate, Roman stone street at twilight", "ones"),
(PAUL+" and "+ONES, "two men sit shoulder to shoulder in prison, warm oil lamp light, hopeful expressions", "both"),
]
MOTIONS = [
"Slow camera dolly inward; Paul breathes and looks down, visitors turn away.",
"Slow lateral tracking camera, man walks forward deliberately, natural cloth movement.",
"Subtle blink and breathing, gentle camera push in, stable facial proportions.",
"Man gestures gently to passerby, subtle side tracking camera.",
"Visitor kneels and Paul turns toward him naturally; both faces remain consistent.",
"Slow pull back, distant figures walk away, man stays seated.",
"Visitor gently rests hand on Paul's shoulder, both breathe naturally.",
"Slow forward tracking, man walks toward gate, soft moving cloth.",
"Slow dolly back, two men exchange a subtle hopeful glance, stable faces.",
]
def make_stills(dest):
    from diffusers import StableDiffusionXLPipeline
    from transformers import CLIPVisionModelWithProjection
    from PIL import Image
    import torch, gc
    refs=dest/'references'; refs.mkdir(exist_ok=True)
    targets=[dest/f'{i:02}'/'reference.png' for i in range(1,10)]
    if all(x.is_file() for x in targets): return
    encoder=CLIPVisionModelWithProjection.from_pretrained("h94/IP-Adapter",subfolder="models/image_encoder",torch_dtype=torch.float16)
    pipe=StableDiffusionXLPipeline.from_pretrained("stabilityai/stable-diffusion-xl-base-1.0",torch_dtype=torch.float16,variant="fp16",image_encoder=encoder,low_cpu_mem_usage=True)
    pipe.enable_model_cpu_offload()
    pipe.enable_vae_slicing()
    pipe.enable_vae_tiling()
    def render(prompt, path, seed, ref=None):
        if path.exists(): return
        kwargs=dict(prompt=ERA+" "+prompt, negative_prompt=NEG,width=576,height=1024,num_inference_steps=30,guidance_scale=7.0,generator=torch.Generator(device="cpu").manual_seed(seed))
        if ref is not None: kwargs["ip_adapter_image"]=ref
        temp=path.with_suffix(".tmp.png")
        pipe(**kwargs).images[0].save(temp); temp.replace(path)
    # First build consistent cast portraits, then use them as visual conditioning.
    render(PAUL+", waist-up portrait in ancient Roman prison",refs/'paul.png',1701)
    render(ONES+", waist-up portrait beside stone wall",refs/'ones.png',1702)
    pipe.load_ip_adapter("h94/IP-Adapter",subfolder="sdxl_models",weight_name="ip-adapter-plus_sdxl_vit-h.safetensors")
    pipe.set_ip_adapter_scale(0.65)
    with Image.open(refs/'paul.png') as p, Image.open(refs/'ones.png') as o:
        pair=Image.new("RGB",(576,512))
        pair.paste(p.resize((288,512)),(0,0)); pair.paste(o.resize((288,512)),(288,0))
        for i,(cast,action,key) in enumerate(KEYS,1):
            path=targets[i-1]; path.parent.mkdir(exist_ok=True)
            ref=pair if key=="both" else (p if key=="paul" else o)
            render(cast+". "+action,path,1800+i,ref)
            print("REFERENCE",i,flush=True)
    del pipe,encoder; gc.collect(); torch.cuda.empty_cache()

def trim_voice(source,target):
    # Remove leading/trailing silence only, preserving internal phrasing.
    af="silenceremove=start_periods=1:start_duration=0.03:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_duration=0.04:start_threshold=-42dB,areverse,apad=pad_dur=0.22"
    run(["ffmpeg","-v","error","-y","-i",str(source),"-af",af,"-ar","48000","-ac","1",str(target)])
    assert valid(target)

def captions(dest, events, duration):
    import textwrap
    ass=dest/"subtitulos.ass"
    header="""[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Liberation Sans,42,&H00FFFFFF,&H00FFFFFF,&H00141414,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,2,60,100,260,1
Style: Brand,Liberation Sans,24,&H00FFFFFF,&H00FFFFFF,&H00141414,&H80000000,-1,0,0,0,100,100,1,0,1,2,0,8,40,40,75,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines=[f"Dialogue: 0,{ass_time(0)},{ass_time(duration)},Brand,,0,0,0,,P GOSPEL"]
    for st,en,txt in events:
        chunks=textwrap.wrap(txt,32); groups=[chunks[j:j+2] for j in range(0,len(chunks),2)]
        weights=[sum(len(x) for x in g) for g in groups]; total=sum(weights)
        cursor=st
        for g,w in zip(groups,weights):
            end=cursor+(en-st)*w/total
            lines.append(f"Dialogue: 0,{ass_time(cursor)},{ass_time(end)},Caption,,0,0,0,,"+r"\N".join(g)); cursor=end
    ass.write_text(header+"\n".join(lines)+"\n")
    return ass

def master(dest, parts, events):
    concat=dest/'concat.txt'; concat.write_text(''.join("file '"+str(x)+"'\n" for x in parts))
    joined=dest/'unido.mp4'
    run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(concat),'-c','copy',str(joined)])
    duration=probe(joined); ass=captions(dest,events,duration)
    bed=dest/'musica-original.wav'; ambient(bed,duration)
    final=dest/'Onesiforo-P-Gospel-V2.mp4'; tmp=dest/'final.tmp.mp4'
    run(['ffmpeg','-v','error','-y','-i',str(joined),'-i',str(bed),'-vf',f'ass={ass}',
         '-filter_complex','[0:a]loudnorm=I=-16:TP=-2:LRA=7[v];[1:a]volume=0.18[m];[v][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=7[a]',
         '-map','0:v','-map','[a]','-c:v','libx264','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-ar','48000','-movflags','+faststart',str(tmp)])
    assert valid(tmp); run(['ffmpeg','-v','error','-i',str(tmp),'-f','null','-']); tmp.replace(final)
    return final

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--repo',default='/content/LTX-Video'); ap.add_argument('--out',required=True); ap.add_argument('--frames',type=int,default=25); ap.add_argument('--stills-only',action='store_true'); a=ap.parse_args()
    repo=Path(a.repo).resolve(); dest=Path(a.out).resolve(); dest.mkdir(parents=True,exist_ok=True)
    assert (a.frames-1)%8==0
    if a.stills_only:
        make_stills(dest)
        return
    if not all((dest/f"{i:02}"/"reference.png").is_file() for i in range(1,10)):
        run([sys.executable,"-u",str(Path(__file__).resolve()),"--out",str(dest),"--stills-only"],timeout=3600)
    config=repo/'configs/pedro-t4.yaml'; assert config.is_file()
    run([sys.executable,'-m','pip','install','-q','edge-tts'],timeout=180)
    events=[]; parts=[]; ts=0
    for i,(line,_) in enumerate(SCENES,1):
        d=dest/f'{i:02}'; audio=d/'voz.mp3'; clean=d/'voz-trim.wav'; clip=d/'plano.mp4'; final=d/'montado.mp4'
        if not valid(audio):
            temp=d/'voz.tmp.mp3'; asyncio.run(voice(line,temp)); assert valid(temp); temp.replace(audio)
        if not valid(clean): trim_voice(audio,clean)
        dur=probe(clean)
        if not valid(clip):
            args=[sys.executable,'-u','inference.py','--prompt',ERA+' '+KEYS[i-1][0]+'. '+KEYS[i-1][1]+'. '+MOTIONS[i-1], '--conditioning_media_paths',str(d/'reference.png'),'--conditioning_start_frames','0','--height','448','--width','256','--num_frames',str(a.frames),'--seed',str(4242+i),'--offload_to_cpu','--output_path',str(d),'--pipeline_config',str(config)]
            with (d/'render.log').open('w') as f: run(args,cwd=repo,stdout=f,stderr=subprocess.STDOUT,timeout=1800)
            candidates=sorted(d.glob('video_output*.mp4')); candidate=next((x for x in candidates if valid(x)),None); assert candidate is not None; candidate.replace(clip)
        if not valid(final):
            rate=dur/probe(clip); tmp=d/'montado.tmp.mp4'
            run(['ffmpeg','-v','error','-y','-i',str(clip),'-i',str(clean),'-vf',f'setpts={rate:.8f}*PTS,fps=24,scale=720:1280:flags=lanczos,setsar=1','-t',f'{dur:.4f}','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-ar','48000',str(tmp)])
            assert valid(tmp); tmp.replace(final)
        actual=probe(final); events.append((ts,ts+actual,line)); ts+=actual; parts.append(final)
        print("ESCENA",i,"LISTA",flush=True)
    print("FINAL",master(dest,parts,events),flush=True)
if __name__=='__main__': main()
