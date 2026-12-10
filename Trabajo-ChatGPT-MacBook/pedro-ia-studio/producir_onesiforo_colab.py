"""Pedro IA Studio - produce Onesiforo in the existing patched LTX Colab runtime."""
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
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--repo',default='/content/LTX-Video'); ap.add_argument('--out',default='/content/onesiforo-final'); ap.add_argument('--frames',type=int,default=49); a=ap.parse_args()
    repo=Path(a.repo).resolve(); dest=Path(a.out).resolve(); dest.mkdir(parents=True,exist_ok=True)
    config=repo/'configs/pedro-t4.yaml'; assert config.is_file()
    run([sys.executable,'-m','pip','install','-q','edge-tts'],timeout=180)
    ts=0.; events=[]; parts=[]
    for i,(line,prompt) in enumerate(SCENES,1):
        d=dest/f'{i:02}'; d.mkdir(exist_ok=True)
        audio=d/'voz.mp3'; clip=d/'plano.mp4'; final=d/'montado.mp4'
        if not valid(audio):
            tmp=d/'voz.tmp.mp3'; asyncio.run(voice(line,tmp)); assert valid(tmp); tmp.replace(audio)
        dur=probe(audio)+0.15
        if not valid(clip):
            args=[sys.executable,'-u','inference.py','--prompt',prompt,'--height','448','--width','256','--num_frames',str(a.frames),'--seed',str(4242+i),'--offload_to_cpu','--output_path',str(d),'--pipeline_config',str(config)]
            with (d/'render.log').open('w') as f: run(args,cwd=repo,stdout=f,stderr=subprocess.STDOUT,timeout=1800)
            files=sorted(d.glob('video_output*.mp4')); assert files
            candidate=next((x for x in files if valid(x)),None); assert candidate is not None
            candidate.replace(clip)
        vdur=probe(clip); rate=dur/vdur
        # Match narration by slowing generated motion, without a static image.
        tmp=d/'montado.tmp.mp4'
        if not valid(final):
            run(['ffmpeg','-v','error','-y','-i',str(clip),'-i',str(audio),'-vf',f'setpts={rate:.8f}*PTS,fps=24,scale=720:1280:flags=lanczos,setsar=1','-af','apad','-t',f'{dur:.4f}','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(tmp)])
            assert valid(tmp); tmp.replace(final)
        parts.append(final); events.append((ts,ts+dur,line)); ts+=dur
        print(f'ESCENA {i}/{len(SCENES)} LISTA',flush=True)
    concat=dest/'concat.txt'; concat.write_text(''.join("file '"+str(x)+"'\n" for x in parts))
    joined=dest/'unido.mp4'; run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(concat),'-c','copy',str(joined)])
    ass=dest/'subtitulos.ass'
    header="""[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,38,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,2,60,60,245,1
Style: Brand,DejaVu Sans,26,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2,0,8,40,40,75,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    import textwrap
    lines=[f'Dialogue: 0,{ass_time(0)},{ass_time(ts)},Brand,,0,0,0,,P GOSPEL']
    for st,en,txt in events:
        lines.append(f'Dialogue: 0,{ass_time(st)},{ass_time(en)},Caption,,0,0,0,,'+r'\N'.join(textwrap.wrap(txt,30)))
    ass.write_text(header+'\n'.join(lines)+'\n')
    bed=dest/'musica-original.wav'; ambient(bed,ts)
    final=dest/'Onesiforo-P-Gospel.mp4'
    run(['ffmpeg','-v','error','-y','-i',str(joined),'-i',str(bed),'-vf',f'ass={str(ass).replace(chr(39), chr(92)+chr(39))}', '-filter_complex','[0:a][1:a]amix=inputs=2:duration=first:weights=1 0.35[a]','-map','0:v','-map','[a]','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(final)])
    print('VIDEO FINAL',final,probe(final),flush=True)
if __name__=='__main__': main()
