"""Pedro IA Studio, editor local de vídeos narrados."""
import argparse
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile
import textwrap
from typing import Optional, Tuple, Union
import wave

from comfy import render_clip


FPS = 24
SAMPLE_RATE = 48000
SAMPLES_PER_FRAME = SAMPLE_RATE // FPS
PROFILES = {"540": (540, 960), "720": (720, 1280)}
ENCODER = ("-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-threads", "2", "-pix_fmt", "yuv420p", "-video_track_timescale", "24000")


@dataclass(frozen=True)
class Shot:
    visual: str
    asset: Union[Path, str]
    motion: str
    end_frame: Optional[int] = None


@dataclass(frozen=True)
class Scene:
    shots: Tuple[Shot, ...]
    narration: str
    caption: str
    audio: Optional[Path]
    delivery: str = ""


def run(*args, cwd=None):
    return subprocess.run(
        [str(arg) for arg in args], cwd=cwd, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace", check=True,
    ).stdout


def ffmpeg(*args, cwd=None):
    return run("ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
               "-filter_threads", "2", "-filter_complex_threads", "2", *args, cwd=cwd)


def local_file(value, base, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} debe indicar un archivo local.")
    path = (base / value).resolve()
    if not path.is_file():
        raise ValueError(f"{label}: falta el archivo {path}")
    return path


def normalize_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} debe contener texto.")
    return " ".join(value.split())


def load_shot(data, base, label, end_frame=None):
    visuals = [key for key in ("imagen", "prompt", "video") if data.get(key) is not None]
    if len(visuals) != 1:
        raise ValueError(f"{label}: indica exactamente uno de 'imagen', 'prompt' o 'video'.")
    visual = visuals[0]
    asset = normalize_text(data[visual], label) if visual == "prompt" else local_file(data[visual], base, label)
    if visual == "video":
        motion = data.get("ajuste_video", "congelar")
        if motion not in ("congelar", "bucle") or "movimiento" in data:
            raise ValueError(f"{label}: usa 'ajuste_video' con 'congelar' o 'bucle'.")
    else:
        motion = data.get("movimiento", "acercar")
        if motion not in ("acercar", "alejar", "fijo") or "ajuste_video" in data:
            raise ValueError(f"{label}: usa 'movimiento' con 'acercar', 'alejar' o 'fijo'.")
    return Shot(visual, asset, motion, end_frame)


def load_shots(scene, base, label):
    if "planos" not in scene:
        return (load_shot(scene, base, label),)
    if any(key in scene for key in ("imagen", "video", "prompt", "movimiento", "ajuste_video")):
        raise ValueError(f"{label}: pon los medios y el movimiento dentro de cada plano.")
    raw = scene["planos"]
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{label}: 'planos' debe ser una lista con al menos un plano.")
    shots = []
    previous = 0
    for number, shot in enumerate(raw, 1):
        name = f"{label}, plano {number}"
        if not isinstance(shot, dict):
            raise ValueError(f"{name}: se esperaba un objeto JSON.")
        end_frame = None
        if number < len(raw):
            seconds = shot.get("hasta")
            if (type(seconds) not in (int, float) or seconds <= 0
                    or (type(seconds) is float and not math.isfinite(seconds * FPS))):
                raise ValueError(f"{name}: 'hasta' debe indicar un segundo positivo de la escena.")
            end_frame = round(seconds * FPS)
            if end_frame <= previous:
                raise ValueError(f"{name}: 'hasta' debe caer al menos un fotograma después del corte anterior.")
            previous = end_frame
        elif "hasta" in shot:
            raise ValueError(f"{name}: el último plano se extiende hasta el final de la narración. Omite 'hasta'.")
        shots.append(load_shot(shot, base, name, end_frame))
    return tuple(shots)


def load_project(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("escenas"), list) or not data["escenas"]:
        raise ValueError("El proyecto necesita una lista 'escenas' con al menos una escena.")
    base = path.resolve().parent
    music = local_file(data["musica"], base, "Música") if data.get("musica") is not None else None
    volume = data.get("volumen_musica", 0.15)
    if type(volume) not in (int, float) or not 0 <= volume <= 1:
        raise ValueError("'volumen_musica' debe estar entre 0 y 1.")
    scenes = []
    for number, scene in enumerate(data["escenas"], 1):
        label = f"Escena {number}"
        if not isinstance(scene, dict):
            raise ValueError(f"{label}: se esperaba un objeto JSON.")
        narration = normalize_text(scene.get("narracion"), f"{label}, narración")
        caption = normalize_text(scene.get("subtitulo", narration), f"{label}, subtítulo")
        audio = local_file(scene["audio"], base, label) if scene.get("audio") is not None else None
        delivery = normalize_text(scene["interpretacion"], f"{label}, interpretación") if (
            "interpretacion" in scene) else ""
        scenes.append(Scene(load_shots(scene, base, label), narration, caption, audio, delivery))
    return scenes, music, volume


def require_program(name):
    program = shutil.which(name)
    if not program:
        raise ValueError(f"No encuentro {name}. Consulta la instalación en README.md.")
    return program


def mac_voices():
    require_program("say")
    voices = []
    for line in run("say", "-v", "?").splitlines():
        match = re.match(r"^\s*(.+?)\s+(es[_-][\w-]+)\s+#", line)
        if match:
            voices.append(match.groups())
    return voices


def select_mac_voice(voice):
    voices = mac_voices()
    if voice:
        if not any(name == voice for name, _ in voices):
            raise ValueError("La voz indicada no figura entre las voces españolas de «voces».")
        return voice
    for name, locale in voices:
        if locale.lower() in {"es_mx", "es-mx", "es_419", "es-419", "es_co", "es-co"}:
            return name
    if voices:
        return voices[0][0]
    raise ValueError("Instala una voz en español en Accesibilidad o añade audio grabado a cada escena.")


def vox_audio(text, work, args, delivery=""):
    """Una instancia por render. La referencia se convierte solo en la carpeta temporal."""
    reference = getattr(args, "referencia", None)
    transcript = (getattr(args, "transcripcion", None) or "").strip()
    style = ", ".join(filter(None, [(args.voz or "").strip(), delivery.strip()]))
    if transcript and (not reference or style):
        raise ValueError("Usa --transcripcion con --referencia y sin --voz ni interpretación por escena.")
    if not text.strip():
        raise ValueError("Escribe el texto de la narración.")
    options = {}
    if reference:
        source = local_file(reference, Path.cwd(), "Referencia vocal")
        clip = work / "referencia.wav"
        if not clip.exists():
            ffmpeg("-protocol_whitelist", "file", "-i", source, "-map", "0:a:0",
                   "-ac", 1, "-ar", 16000, "-c:a", "pcm_s16le", clip)
        options["reference_wav_path"] = str(clip)
        if transcript:
            options.update(prompt_wav_path=str(clip), prompt_text=transcript)
    try:
        from voxcpm import VoxCPM
        import numpy as np
        import soundfile as sf
    except ImportError as exc:
        raise ValueError(f"Instala voxcpm==2.0.3 en Python 3.10–3.12. {exc}") from exc
    if not hasattr(args, "_vox"):
        directory = getattr(args, "pesos_voz", None)
        if directory and not Path(directory).is_dir():
            raise ValueError("La carpeta indicada en --pesos-voz no existe.")
        source_id = directory or "openbmb/VoxCPM2"
        settings = dict(load_denoiser=False, optimize=False)
        if getattr(args, "voz_cpu_bf16", False):
            # Solo durante la carga en este proceso CLI de un único hilo de control.
            import torch
            previous = torch.get_default_dtype()
            try:
                torch.set_default_dtype(torch.bfloat16)
                args._vox = VoxCPM.from_pretrained(source_id, device="cpu", **settings)
            finally:
                torch.set_default_dtype(previous)
        else:
            args._vox = VoxCPM.from_pretrained(source_id, **settings)
    model = args._vox
    if model.tts_model.sample_rate != SAMPLE_RATE:
        raise ValueError("Se requiere VoxCPM2 con salida a 48 kHz.")
    prompt = f"({style}) {text}" if style else text
    data = np.asarray(model.generate(text=prompt, **options)).squeeze()
    if data.ndim != 1 or not np.isfinite(data).all() or np.max(np.abs(data)) < 1e-5:
        raise ValueError("VoxCPM2 produjo audio vacío, silencioso o inválido.")
    output = work / "voz.wav"
    sf.write(str(output), data / max(1.0, float(np.max(np.abs(data))) / 0.97),
             SAMPLE_RATE, subtype="PCM_24")
    return output


def synthesize(text, work, args, delivery=""):
    if args.motor == "voxcpm2":
        return vox_audio(text, work, args, delivery)
    script = work / "narracion.txt"
    script.write_text(text, encoding="utf-8")
    if args.motor == "say":
        output = work / "voz.aiff"
        run("say", "-v", args.voz, "-r", "158", "-f", script, "-o", output)
    else:
        output = work / "voz.wav"
        run("espeak-ng", "-v", args.voz or "es-419", "-s", "150", "-f", script, "-w", output)
    return output


def generate_image(prompt, model, work):
    output = work / "imagen.png"
    output.unlink(missing_ok=True)
    run("sd-cli", "-m", model, "--backend", "cpu", "-t", "2", "-W", "384", "-H", "640",
        "--steps", "20", "-p", f"Photorealistic photograph, realistic lighting, {prompt}",
        "-n", "cartoon, illustration, text, watermark", "-o", output, cwd=work)
    if not output.is_file() or not output.stat().st_size:
        raise ValueError("sd-cli terminó sin generar la imagen.")
    return output


def timestamp(milliseconds):
    seconds, ms = divmod(milliseconds, 1000)
    minutes, sec = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours:02}:{minute:02}:{sec:02},{ms:03}"


def captions_for_scene(text, start_frame, end_frame, number):
    lines = textwrap.wrap(text, width=32, break_on_hyphens=False)
    cards = ["\n".join(lines[i:i + 2]) for i in range(0, len(lines), 2)]
    weights = [len(card.split()) for card in cards]
    start = round(start_frame * 1000 / FPS)
    end = round(end_frame * 1000 / FPS)
    elapsed = 0
    total = sum(weights)
    for card, weight in zip(cards, weights):
        card_start = start + (end - start) * elapsed // total
        elapsed += weight
        card_end = start + (end - start) * elapsed // total
        if card_end <= card_start:
            raise ValueError("El audio es demasiado breve para el subtítulo de esa escena.")
        # Evita que el texto del guion se interprete como HTML o etiquetas ASS.
        card = card.translate(str.maketrans("<>{}", "‹›❴❵"))
        yield f"{number}\n{timestamp(card_start)} --> {timestamp(card_end)}\n{card}\n"
        number += 1


def append_narration(audio, index, work, narration):
    normalized = work / "normalizada.wav"
    ffmpeg("-protocol_whitelist", "file", "-i", audio, "-map", "0:a:0", "-ac", "1", "-ar", SAMPLE_RATE,
           "-c:a", "pcm_s16le", normalized)
    with wave.open(str(normalized), "rb") as voice:
        sample_count = voice.getnframes()
        if not sample_count:
            raise ValueError(f"Escena {index + 1}: el audio está vacío.")
        frames = math.ceil((sample_count + SAMPLE_RATE // 4) / SAMPLES_PER_FRAME)
        while True:
            chunk = voice.readframes(SAMPLE_RATE)
            if not chunk:
                break
            narration.writeframesraw(chunk)
    narration.writeframesraw(b"\0\0" * (frames * SAMPLES_PER_FRAME - sample_count))
    return frames


def render_shot(shot, asset, filename, frames, width, height, work):
    loop = []
    if shot.visual == "video":
        if shot.motion == "bucle":
            loop = ["-stream_loop", "-1"]
        filters = (f"setpts=PTS-STARTPTS,fps={FPS}:round=up,"
                   f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                   f"crop={width}:{height},setsar=1,tpad=stop=-1:stop_mode=clone")
        stream = "0:V:0"
    else:
        progress = f"on/{max(frames - 1, 1)}"
        zoom = {"acercar": f"1+0.07*{progress}", "alejar": f"1.07-0.07*{progress}", "fijo": "1"}
        # Trabaja al doble de la resolución final para suavizar el zoom.
        filters = (f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,"
                   f"crop={width * 2}:{height * 2},setsar=1,"
                   f"zoompan=z='{zoom[shot.motion]}':x='iw/2-iw/zoom/2':"
                   f"y='ih/2-ih/zoom/2':d={frames}:s={width}x{height}:fps={FPS}")
        stream = "0:v:0"
    ffmpeg(*loop, "-protocol_whitelist", "file", "-i", asset, "-map", stream, "-vf", filters, "-frames:v", frames,
           "-an", *ENCODER, filename, cwd=work)


def finish(work, music, volume, soft, video_format):
    inputs = ["-f", "concat", "-safe", "1", "-i", "escenas.txt", "-i", "narracion.wav"]
    if music:
        inputs.extend(("-stream_loop", "-1", "-protocol_whitelist", "file", "-i", music))
        audio = ["-filter_complex",
                 f"[2:a:0]volume={volume}[m];[1:a:0][m]amix=inputs=2:duration=first:normalize=0,"
                 "alimiter=limit=0.95:level=false:latency=true[a]", "-map", "[a]"]
    else:
        audio = ["-map", "1:a:0"]
    if soft:
        index = 3 if music else 2
        inputs.extend(("-i", "subtitulos.srt"))
        video = ["-c:v", "copy", "-map", f"{index}:s:0", "-c:s", "mov_text",
                 "-metadata:s:s:0", "language=spa", "-disposition:s:0", "default"]
    else:
        margin = 65 if video_format == "vertical" else 24
        style = f"FontSize=19,Outline=2,Shadow=0,Alignment=2,MarginL=22,MarginR=22,MarginV={margin}"
        video = ["-vf", f"subtitles=subtitulos.srt:force_style='{style}'", *ENCODER]
    ffmpeg(*inputs, "-map", "0:v:0", *audio, *video, "-c:a", "aac", "-b:a", "128k",
           "-movflags", "+faststart", "video.mp4", cwd=work)


def render(args):
    scenes, music, volume = load_project(args.proyecto)
    output = args.salida.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError(f"La carpeta de salida ya existe: {output}")
    if not output.parent.is_dir():
        raise ValueError(f"No existe la carpeta donde guardar: {output.parent}")
    require_program("ffmpeg")
    model = None
    if any(shot.visual == "prompt" for scene in scenes for shot in scene.shots):
        if not args.modelo:
            raise ValueError("Las escenas con 'prompt' requieren --modelo o una imagen importada.")
        model = local_file(str(args.modelo), Path.cwd(), "Modelo")
        require_program("sd-cli")
    if any(scene.audio is None for scene in scenes):
        if args.motor == "say":
            args.voz = select_mac_voice(args.voz)
        elif args.motor == "espeak-ng":
            require_program("espeak-ng")
    width, height = PROFILES[args.calidad]
    if args.formato == "horizontal":
        width, height = height, width
    with tempfile.TemporaryDirectory(prefix=".pedro-ia-", dir=output.parent) as temp:
        work = Path(temp)
        entries, subtitles = [], []
        elapsed_frames = 0
        with wave.open(str(work / "narracion.wav"), "wb") as narration:
            narration.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            for index, scene in enumerate(scenes):
                print(f"Procesando escena {index + 1}/{len(scenes)}", flush=True)
                audio = scene.audio or synthesize(scene.narration, work, args, scene.delivery)
                frames = append_narration(audio, index, work, narration)
                start = 0
                for number, shot in enumerate(scene.shots, 1):
                    end = frames if shot.end_frame is None else shot.end_frame
                    if shot.end_frame is not None and end >= frames:
                        raise ValueError(f"Escena {index + 1}, plano {number}: el corte 'hasta' debe ocurrir "
                                         f"antes del final de la escena ({frames / FPS:.2f} s).")
                    shot_frames = end - start
                    asset = generate_image(shot.asset, model, work) if shot.visual == "prompt" else shot.asset
                    filename = f"escena-{index:04}-plano-{number:04}.mp4"
                    render_shot(shot, asset, filename, shot_frames, width, height, work)
                    entries.append(f"file {filename}\nduration {shot_frames / FPS:.9f}\n")
                    start = end
                subtitles.extend(captions_for_scene(scene.caption, elapsed_frames,
                                                    elapsed_frames + frames, len(subtitles) + 1))
                elapsed_frames += frames
        (work / "escenas.txt").write_text("".join(entries), encoding="utf-8")
        (work / "subtitulos.srt").write_text("\n".join(subtitles), encoding="utf-8")
        print("Exportando MP4…", flush=True)
        finish(work, music, volume, args.subtitulos_separables, args.formato)
        ready = work / "entrega"
        ready.mkdir()
        for name in ("video.mp4", "subtitulos.srt"):
            (work / name).rename(ready / name)
        output.mkdir()
        try:
            for name in ("video.mp4", "subtitulos.srt"):
                os.replace(ready / name, output / name)
        except OSError:
            for name in ("video.mp4", "subtitulos.srt"):
                (output / name).unlink(missing_ok=True)
            output.rmdir()
            raise
    print(f"Vídeo y subtítulos guardados en {output}")


def probe_video(video):
    require_program("ffprobe")
    data = json.loads(run(
        "ffprobe", "-v", "error", "-protocol_whitelist", "file",
        "-show_streams", "-show_format", "-of", "json", video,
    ))
    picture = next((stream for stream in data["streams"] if stream["codec_type"] == "video"), {})
    sound = next((stream for stream in data["streams"] if stream["codec_type"] == "audio"), {})
    duration = float(data["format"].get("duration", 0))
    width, height = picture.get("width", 0), picture.get("height", 0)
    if "mp4" not in data["format"].get("format_name", "").split(","):
        raise ValueError("El contenedor no es MP4 ni pertenece a su familia.")
    if picture.get("codec_name") != "h264" or sound.get("codec_name") != "aac":
        raise ValueError("El archivo debe tener vídeo H.264 y audio AAC.")
    if duration <= 0 or width <= 0 or height <= 0:
        raise ValueError("El vídeo no tiene duración o dimensiones válidas.")
    print(f"MP4: {width} × {height}, {duration:.2f} s, H.264 y AAC.")
    if any(stream["codec_type"] == "subtitle" for stream in data["streams"]):
        print("Se detectó una pista de subtítulos seleccionable.")


def validate_clip(path):
    result = json.loads(run("ffprobe", "-v", "error", "-protocol_whitelist", "file",
                            "-select_streams", "V:0", "-count_packets",
                            "-show_entries", "stream=nb_read_packets:format=format_name", "-of", "json", path))
    streams = result.get("streams", [])
    if ("mp4" not in result.get("format", {}).get("format_name", "").split(",")
            or not streams or int(streams[0].get("nb_read_packets", 0)) < 2):
        raise ValueError("El motor no devolvió un MP4 con varios fotogramas de vídeo.")


def generate_local_clip(args):
    if any(size < 16 or size % 16 for size in (args.ancho, args.alto)):
        raise ValueError("El ancho y el alto deben ser múltiplos positivos de 16.")
    if args.fotogramas < 5 or (args.fotogramas - 1) % 4:
        raise ValueError("Usa una cantidad de fotogramas de la forma 4n + 1, por ejemplo 9, 17 o 33.")
    if args.pasos < 1 or args.hilos < 1:
        raise ValueError("'--pasos' y '--hilos' deben ser mayores que cero.")
    if not math.isfinite(args.guia) or args.guia < 1:
        raise ValueError("'--guia' debe ser un número finito de al menos 1.")
    output = args.salida.absolute()
    if output.suffix.lower() != ".mp4" or not output.parent.is_dir():
        raise ValueError("La salida debe ser un archivo .mp4 en una carpeta que ya exista.")
    if output.exists() or output.is_symlink():
        raise ValueError(f"La salida ya existe: {output}")
    base = Path.cwd()
    image = local_file(args.imagen, base, "Imagen de referencia")
    model = local_file(args.modelo_video, base, "Modelo Wan VACE")
    encoder = local_file(args.codificador_texto, base, "Codificador de texto UMT5")
    vae = local_file(args.vae, base, "VAE de Wan")
    prompt = normalize_text(args.prompt, "Acción del plano")
    engine = Path(require_program("sd-cli")).resolve()
    require_program("ffmpeg")
    require_program("ffprobe")
    with tempfile.TemporaryDirectory(prefix=".pedro-local-", dir=output.parent) as temp:
        work = Path(temp)
        raw = work / "generado.avi"
        clip = work / "clip.mp4"
        memory_options = ["--mmap", "--params-backend", "te=disk"] if args.ahorrar_ram else []
        print("Generando el clip localmente con Wan VACE…", flush=True)
        subprocess.run([
            str(engine), "-M", "vid_gen", "--diffusion-model", str(model),
            "--t5xxl", str(encoder), "--vae", str(vae), "-i", str(image),
            "-p", prompt, "-n", "still image, unnatural movement, distorted face, subtitles, watermark",
            "--backend", "cpu", "--vae-tiling", *memory_options, "-t", str(args.hilos),
            "--cfg-scale", str(args.guia),
            "--sampling-method", "euler", "-W", str(args.ancho), "-H", str(args.alto),
            "--video-frames", str(args.fotogramas), "--fps", "16",
            "--steps", str(args.pasos), "--seed", str(args.semilla), "-o", str(raw),
        ], cwd=work, stdin=subprocess.DEVNULL, check=True)
        if not raw.is_file():
            raise ValueError("sd-cli terminó sin crear el vídeo intermedio.")
        ffmpeg("-protocol_whitelist", "file", "-i", raw, "-map", "0:V:0", "-an",
               *ENCODER, "-movflags", "+faststart", clip)
        validate_clip(clip)
        os.link(clip, output)
    print(f"Clip guardado en {output}")


def diagnose(args):
    print(f"Sistema: {platform.system()} {platform.mac_ver()[0] or platform.release()} "
          f"({platform.machine()}). Python {platform.python_version()}.")
    require_program("ffmpeg")
    require_program("ffprobe")
    print(run("ffmpeg", "-version").splitlines()[0])
    if args.video:
        probe_video(local_file(args.video, Path.cwd(), "Vídeo"))
        return
    if args.motor == "say":
        print(f"Voz seleccionada: {select_mac_voice(args.voz)}.")
    elif args.motor == "espeak-ng":
        require_program("espeak-ng")
        print(f"Motor: eSpeak NG. Voz: {args.voz or 'es-419'}.")
    with tempfile.TemporaryDirectory(prefix=".diagnostico-", dir=Path(__file__).resolve().parent) as temp:
        work = Path(temp)
        image = work / "imagen.ppm"
        image.write_bytes(b"P6\n54 96\n255\n" + b"\x25\x55\x70" * (54 * 96))
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=220:duration=0.3", work / "tono.wav")
        scenes = [{"imagen": image.name, "narracion": "Esta es una prueba de voz en español."}]
        if args.clips:
            ffmpeg("-f", "lavfi", "-i", f"testsrc2=s=180x320:r={FPS}:d=1",
                   "-c:v", "libx264", work / "movimiento.mp4")
            scenes.append({
                "narracion": "Esta escena cambia de plano mientras continúa la narración.",
                "planos": [
                    {"video": "movimiento.mp4", "ajuste_video": "bucle", "hasta": 1.5},
                    {"imagen": image.name, "movimiento": "alejar"},
                ],
            })
        project = work / "proyecto.json"
        project.write_text(json.dumps({
            "musica": "tono.wav",
            "escenas": scenes,
        }), encoding="utf-8")
        output = work / "resultado"
        render(argparse.Namespace(proyecto=project, salida=output, calidad="540", formato="vertical",
                                  motor=args.motor, voz=args.voz, modelo=None,
                                  referencia=args.referencia, transcripcion=args.transcripcion,
                                  pesos_voz=args.pesos_voz, voz_cpu_bf16=args.voz_cpu_bf16,
                                  subtitulos_separables=False))
        probe_video(output / "video.mp4")
        captions = (output / "subtitulos.srt").read_text(encoding="utf-8")
        if "Esta es una prueba" not in captions:
            raise ValueError("El SRT de la prueba no contiene el texto esperado.")
    print("Diagnóstico aprobado: síntesis, mezcla, exportación MP4 y archivo SRT.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="comando", required=True)
    commands.add_parser("voces", help="Lista las voces españolas instaladas en macOS.")
    engines = ("say", "espeak-ng", "voxcpm2")
    default_engine = "say" if platform.system() == "Darwin" else "espeak-ng"
    diagnostic = commands.add_parser("diagnostico", help="Prueba la instalación o inspecciona un MP4.")
    check = diagnostic.add_mutually_exclusive_group()
    check.add_argument("--video", help="Inspecciona un MP4 existente sin volver a renderizar.")
    check.add_argument("--clips", action="store_true", help="Incluye un clip de prueba en movimiento.")
    diagnostic.add_argument("--motor", choices=engines, default=default_engine)
    diagnostic.add_argument("--voz", help="Voz o descripción para VoxCPM2.")
    clip = commands.add_parser("generar-clip", help="Ejecuta un flujo de vídeo en tu servidor ComfyUI.")
    clip.add_argument("flujo", type=Path, help="Flujo JSON guardado por ComfyUI en formato API.")
    clip.add_argument("--salida", type=Path, required=True, help="Ruta nueva para el MP4.")
    clip.add_argument("--servidor", default="http://127.0.0.1:8188", help="Dirección HTTP de ComfyUI.")
    clip.add_argument("--nodo-salida", help="Identificador del nodo que guarda el MP4.")
    clip.add_argument("--espera", type=float, default=1800, help="Tiempo máximo de espera en segundos.")
    local_clip = commands.add_parser("generar-clip-local", help="Genera un clip con Wan VACE y sd-cli en CPU.")
    local_clip.add_argument("imagen", help="Imagen de referencia local.")
    local_clip.add_argument("--prompt", required=True, help="Acción que debe suceder en el plano.")
    local_clip.add_argument("--modelo-video", required=True, help="Pesos del modelo Wan VACE 1.3B.")
    local_clip.add_argument("--codificador-texto", required=True, help="Pesos del codificador UMT5-XXL.")
    local_clip.add_argument("--vae", required=True, help="Pesos del VAE Wan 2.1.")
    local_clip.add_argument("--salida", type=Path, required=True)
    local_clip.add_argument("--ancho", type=int, default=272)
    local_clip.add_argument("--alto", type=int, default=480)
    local_clip.add_argument("--fotogramas", type=int, default=33)
    local_clip.add_argument("--pasos", type=int, default=20)
    local_clip.add_argument("--hilos", type=int, default=2, help="Hilos de CPU usados por el motor.")
    local_clip.add_argument("--guia", type=float, default=6, help="Intensidad con la que el modelo sigue el prompt.")
    local_clip.add_argument("--ahorrar-ram", action="store_true", help="Mapea los pesos y lee desde disco los del codificador.")
    local_clip.add_argument("--semilla", type=int, default=42)
    export = commands.add_parser("render", help="Exporta video.mp4 y subtitulos.srt.")
    export.add_argument("proyecto", type=Path)
    export.add_argument("--salida", type=Path, required=True, help="Carpeta nueva.")
    export.add_argument("--calidad", choices=PROFILES, default="540")
    export.add_argument("--formato", choices=("vertical", "horizontal"), default="vertical")
    export.add_argument("--motor", choices=engines, default="say")
    export.add_argument("--voz", help="Voz de say, código eSpeak NG o descripción para VoxCPM2.")
    export.add_argument("--modelo", type=Path, help="Modelo local de Stable Diffusion.")
    export.add_argument("--subtitulos-separables", action="store_true",
                        help="Añade una pista seleccionable al MP4 en lugar de grabar el texto.")
    preview = commands.add_parser("probar-voz", help="Crea un WAV con VoxCPM2 sin renderizar vídeo.")
    preview.set_defaults(motor="voxcpm2")
    preview.add_argument("texto")
    preview.add_argument("--salida", type=Path, required=True, help="Archivo WAV nuevo.")
    for command in (preview, diagnostic, export):
        command.add_argument("--referencia", help="Muestra local autorizada de voz para VoxCPM2.")
        command.add_argument("--transcripcion", help="Texto exacto de la muestra, sin estilo adicional.")
        command.add_argument("--voz-cpu-bf16", action="store_true",
                             help="Carga en CPU con bfloat16 para reducir la memoria inicial.")
        command.add_argument("--pesos-voz", help="Carpeta local de VoxCPM2 para uso sin conexión.")
    preview.add_argument("--voz", help="Descripción del timbre o estilo.")
    args = parser.parse_args()
    if getattr(args, "motor", None) in ("say", "espeak-ng") and (
            args.referencia or args.transcripcion or args.pesos_voz or args.voz_cpu_bf16):
        parser.error("Selecciona --motor voxcpm2 para usar estas opciones.")
    try:
        if args.comando == "probar-voz":
            if args.salida.suffix.lower() != ".wav" or args.salida.exists():
                raise ValueError("Elige un archivo .wav nuevo.")
            with tempfile.TemporaryDirectory() as temp:
                audio = synthesize(args.texto, Path(temp), args)
                with audio.open("rb") as source, args.salida.open("xb") as target:
                    shutil.copyfileobj(source, target)
            print(args.salida)
        elif args.comando == "voces":
            for name, locale in mac_voices():
                print(f"{name}  ({locale})")
        elif args.comando == "diagnostico":
            diagnose(args)
        elif args.comando == "generar-clip":
            require_program("ffprobe")
            render_clip(args.flujo, args.salida, args.servidor, args.nodo_salida, args.espera, validate_clip)
        elif args.comando == "generar-clip-local":
            generate_local_clip(args)
        else:
            render(args)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip()
        parser.exit(1, f"Error en {exc.cmd[0]}: {detail or f'código {exc.returncode}'}\n")
    except (OSError, ValueError, wave.Error) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
