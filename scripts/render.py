import argparse
import asyncio
import json
import math
import random
import shutil
import struct
import subprocess
import tempfile
import textwrap
import wave
from pathlib import Path

import edge_tts
import jsonschema
from PIL import Image, ImageDraw, ImageFont

WIDTH = 1080
HEIGHT = 1920
SAMPLE_RATE = 44100
DEFAULT_VOICE = "pt-BR-AntonioNeural"

VIDEO_EXTS = (".mp4", ".mov", ".webm", ".mkv")
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".ogg")


def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def find_scene_media(assets_dir: Path, idx: int) -> tuple[Path | None, bool]:
    """Procura clipes ou imagens reais da cena em assets/ (ex.: scene_01.mp4, scene_01.png)."""
    if not assets_dir.exists():
        return None, False

    stems = [f"scene_{idx:02d}", f"scene_{idx}"]
    for stem in stems:
        for ext in VIDEO_EXTS:
            candidate = assets_dir / f"{stem}{ext}"
            if candidate.exists():
                return candidate, True
    for stem in stems:
        for ext in IMAGE_EXTS:
            candidate = assets_dir / f"{stem}{ext}"
            if candidate.exists():
                return candidate, False
    return None, False


def find_custom_audio(folder: Path, stems: list[str]) -> Path | None:
    if not folder.exists():
        return None
    for stem in stems:
        for ext in AUDIO_EXTS:
            candidate = folder / f"{stem}{ext}"
            if candidate.exists():
                return candidate
    return None


def make_speed_lines_overlay(out_path: Path, is_flow: bool = False, seed: int = 1) -> None:
    """Cria overlay RGBA com linhas radiais de velocidade apenas nas bordas."""
    rng = random.Random(seed)
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx, cy = WIDTH // 2, HEIGHT // 2 - 80
    color = (43, 217, 254) if is_flow else (255, 255, 255)

    for _ in range(56):
        angle = rng.uniform(0, 2 * math.pi)
        inner_r = rng.uniform(390, 560)
        outer_r = 1350
        alpha = rng.randint(55, 145)
        spread = rng.uniform(0.004, 0.016)
        p1 = (cx + math.cos(angle) * inner_r, cy + math.sin(angle) * inner_r)
        p2 = (cx + math.cos(angle - spread) * outer_r, cy + math.sin(angle - spread) * outer_r)
        p3 = (cx + math.cos(angle + spread) * outer_r, cy + math.sin(angle + spread) * outer_r)
        draw.polygon([p1, p2, p3], fill=(*color, alpha))

    img.save(out_path, "PNG")


def make_placeholder(scene: dict, total_scenes: int, out_path: Path, title: str) -> None:
    """Cartão placeholder seguro contra zoom/shake e com área inferior livre para legendas."""
    is_flow = bool(scene.get("is_flow_highlight"))
    accent = (43, 217, 254) if is_flow else (255, 107, 44)
    img = Image.new("RGB", (WIDTH, HEIGHT), (9, 11, 16))
    draw = ImageDraw.Draw(img)

    for y in range(0, HEIGHT, 4):
        ratio = max(0.0, 1.0 - abs((y / HEIGHT) - 0.44) * 1.65)
        r = int(9 + accent[0] * 0.16 * ratio)
        g = int(11 + accent[1] * 0.16 * ratio)
        b = int(16 + accent[2] * 0.16 * ratio)
        draw.rectangle([0, y, WIDTH, y + 4], fill=(r, g, b))

    if scene["fx"].get("speed_lines"):
        cx, cy = WIDTH // 2, 815
        for i in range(32):
            angle = (2 * math.pi * i) / 32
            x1 = cx + int(math.cos(angle) * 440)
            y1 = cy + int(math.sin(angle) * 440)
            x2 = cx + int(math.cos(angle) * 1350)
            y2 = cy + int(math.sin(angle) * 1350)
            draw.line([(x1, y1), (x2, y2)], fill=accent, width=3)

    left, top, right, bottom = 135, 290, WIDTH - 135, 1340
    draw.rounded_rectangle(
        [left, top, right, bottom],
        radius=28,
        fill=(18, 22, 31),
        outline=accent,
        width=5,
    )

    font_brand = load_font(30, bold=True)
    font_tag = load_font(32, bold=True)
    font_meta = load_font(23, bold=False)
    font_prompt = load_font(29, bold=True)
    font_small = load_font(22, bold=False)

    draw.text((WIDTH // 2, top + 48), "ANIMEFORGE  •  PRÉVIA SEM IMAGEM", fill=accent, font=font_brand, anchor="mm")

    badge = f"CENA {scene['index']}/{total_scenes}"
    if is_flow:
        badge += "  •  CLÍMAX FLOW"
    draw.rounded_rectangle([left + 45, top + 90, right - 45, top + 168], radius=16, fill=accent)
    draw.text((WIDTH // 2, top + 129), badge, fill=(9, 11, 16), font=font_tag, anchor="mm")

    meta_line = f"{scene['shot_type'].upper()}  |  SFX: {scene['sfx'].upper()}  |  {scene['fx']['zoom_pan'].upper()}"
    draw.text((WIDTH // 2, top + 218), meta_line, fill=(176, 194, 214), font=font_meta, anchor="mm")

    prompt_preview = (scene.get("image_prompt") or "").strip()
    if len(prompt_preview) > 140:
        prompt_preview = prompt_preview[:137] + "..."
    wrapped_prompt = "\n".join(textwrap.wrap(prompt_preview, width=30))
    draw.text((WIDTH // 2, top + 345), "CENA PLANEJADA", fill=accent, font=font_small, anchor="mm")
    draw.multiline_text(
        (WIDTH // 2, top + 510),
        wrapped_prompt,
        fill=(240, 245, 252),
        font=font_prompt,
        anchor="mm",
        align="center",
        spacing=12,
    )


    hint = f"Substitua em: assets/scene_{scene['index']:02d}.png ou .mp4"
    draw.rounded_rectangle([left + 45, bottom - 155, right - 45, bottom - 85], radius=12, fill=(28, 34, 48))
    draw.text((WIDTH // 2, bottom - 120), hint, fill=(190, 206, 224), font=font_small, anchor="mm")

    title_short = title if len(title) <= 38 else title[:35] + "..."
    draw.text((WIDTH // 2, bottom - 42), title_short, fill=(128, 146, 168), font=font_small, anchor="mm")

    img.save(out_path, "PNG")


def write_stereo_wav(path: Path, samples: list[float], sample_rate: int = SAMPLE_RATE) -> None:
    peak = max((abs(s) for s in samples), default=1.0)
    scale = min(1.0, 0.92 / peak) if peak > 0 else 1.0
    frames = bytearray()
    for s in samples:
        val = max(-32767, min(32767, int(s * scale * 32767)))
        frames.extend(struct.pack("<hh", val, val))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


def synth_sfx(sfx_name: str, out_wav: Path, seed: int = 1) -> None:
    """Sintetiza efeitos sonoros estilo ação shōnen sem precisar baixar arquivos externos."""
    rng = random.Random(seed)
    sr = SAMPLE_RATE
    name = (sfx_name or "").lower()

    if name == "thunder":
        dur = 2.2
        n = int(sr * dur)
        lp = 0.0
        samples = []
        for i in range(n):
            t = i / sr
            noise = rng.uniform(-1.0, 1.0)
            crack = noise * math.exp(-t * 28.0) * 1.15
            lp = lp * 0.94 + noise * 0.06
            rumble = (lp * 2.8 + math.sin(2 * math.pi * 48 * t) * 0.25) * math.exp(-t * 1.45)
            samples.append(crack + rumble * (0.75 + 0.25 * math.sin(2 * math.pi * 7.5 * t)))

    elif name == "energy_charge":
        dur = 1.9
        n = int(sr * dur)
        phase = 0.0
        samples = []
        for i in range(n):
            t = i / sr
            p = t / dur
            freq = 95.0 + 520.0 * (p ** 1.65)
            phase += 2 * math.pi * freq / sr
            env = math.sin(min(1.0, p * 1.08) * math.pi / 2) * (1.0 - max(0.0, (p - 0.85) / 0.15))
            hum = 0.45 * math.sin(phase) + 0.28 * math.sin(phase * 2.02) + 0.14 * math.sin(phase * 3.0)
            sparks = rng.uniform(-1.0, 1.0) * (0.18 if rng.random() > 0.72 else 0.03)
            samples.append((hum + sparks) * env)

    elif name == "punch_impact":
        dur = 0.95
        n = int(sr * dur)
        phase = 0.0
        lp = 0.0
        samples = []
        for i in range(n):
            t = i / sr
            freq = 165.0 * math.exp(-t * 16.0) + 38.0
            phase += 2 * math.pi * freq / sr
            thump = math.sin(phase) * math.exp(-t * 7.5) * 1.2
            noise = rng.uniform(-1.0, 1.0)
            snap = noise * math.exp(-t * 48.0) * 1.05
            lp = lp * 0.88 + noise * 0.12
            tail = lp * math.exp(-t * 4.5) * 0.9
            samples.append(thump + snap + tail)

    elif name == "whoosh":
        dur = 0.85
        n = int(sr * dur)
        lp1 = 0.0
        lp2 = 0.0
        samples = []
        for i in range(n):
            t = i / sr
            p = t / dur
            env = math.sin(math.pi * p) ** 1.4
            noise = rng.uniform(-1.0, 1.0)
            cutoff = 0.06 + 0.28 * env
            lp1 += cutoff * (noise - lp1)
            lp2 += (cutoff * 0.5) * (lp1 - lp2)
            samples.append((lp1 - lp2) * 2.8 * env)

    elif name == "shockwave":
        dur = 1.9
        n = int(sr * dur)
        phase = 0.0
        lp = 0.0
        samples = []
        for i in range(n):
            t = i / sr
            freq = 135.0 * math.exp(-t * 5.2) + 28.0
            phase += 2 * math.pi * freq / sr
            sub = math.sin(phase) * math.exp(-t * 2.4) * 1.15
            ring = math.sin(2 * math.pi * (420 - 110 * t) * t) * math.exp(-t * 4.5) * 0.22
            noise = rng.uniform(-1.0, 1.0)
            lp = lp * 0.92 + noise * 0.08
            roar = lp * math.exp(-t * 2.1) * 2.1
            crack = noise * math.exp(-t * 36.0) * 0.7
            samples.append(sub + ring + roar + crack)

    elif name == "explosion":
        dur = 2.2
        n = int(sr * dur)
        lp = 0.0
        phase = 0.0
        samples = []
        for i in range(n):
            t = i / sr
            noise = rng.uniform(-1.0, 1.0)
            crack = noise * math.exp(-t * 24.0) * 1.1
            lp = lp * 0.935 + noise * 0.065
            boom = lp * math.exp(-t * 1.55) * 2.9
            freq = 105.0 * math.exp(-t * 6.0) + 30.0
            phase += 2 * math.pi * freq / sr
            sub = math.sin(phase) * math.exp(-t * 2.6) * 0.85
            samples.append(crack + boom + sub)

    elif name == "sword_clash":
        dur = 0.9
        n = int(sr * dur)
        samples = []
        for i in range(n):
            t = i / sr
            ring = (
                math.sin(2 * math.pi * 1680 * t) * 0.45
                + math.sin(2 * math.pi * 2430 * t) * 0.35
                + math.sin(2 * math.pi * 3190 * t) * 0.2
            ) * math.exp(-t * 5.8)
            scrape = rng.uniform(-1.0, 1.0) * math.exp(-t * 28.0) * 0.6
            samples.append(ring + scrape)

    else:
        dur = 1.1
        n = int(sr * dur)
        phase = 0.0
        samples = []
        for i in range(n):
            t = i / sr
            freq = 130.0 * math.exp(-t * 10.0) + 36.0
            phase += 2 * math.pi * freq / sr
            hit = math.sin(phase) * math.exp(-t * 5.0)
            snap = rng.uniform(-1.0, 1.0) * math.exp(-t * 32.0) * 0.6
            samples.append(hit + snap)

    write_stereo_wav(out_wav, samples, sr)


def synth_bgm_loop(out_wav: Path) -> None:
    """Loop rítmico tenso (120 BPM, 4s em ré menor) para base de ação."""
    sr = SAMPLE_RATE
    dur = 4.0
    n = int(sr * dur)
    beat_sec = 0.5
    samples = []
    bass_notes = [73.42, 73.42, 87.31, 65.41]

    for i in range(n):
        t = i / sr
        beat_idx = int(t / beat_sec)
        bt = t - beat_idx * beat_sec

        kick_freq = 92.0 * math.exp(-bt * 18.0) + 42.0
        kick_amp = 0.55 if beat_idx % 2 == 0 else 0.34
        kick = math.sin(2 * math.pi * kick_freq * bt) * math.exp(-bt * 9.5) * kick_amp

        sub_t = t % 0.25
        hat = math.sin(2 * math.pi * 220 * sub_t) * math.exp(-sub_t * 38.0) * 0.09

        bar_idx = min(3, int(t))
        bf = bass_notes[bar_idx]
        pad = (
            math.sin(2 * math.pi * bf * t) * 0.28
            + math.sin(2 * math.pi * (bf * 1.5) * t) * 0.14
            + math.sin(2 * math.pi * (bf * 2.0) * t) * 0.06
        )
        lfo = 0.72 + 0.28 * math.sin(2 * math.pi * 0.5 * t)
        samples.append(kick + hat + pad * lfo)

    write_stereo_wav(out_wav, samples, sr)


def probe_duration(media_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    out = res.stdout.strip()
    return float(out) if out else 0.0


async def _tts_to_mp3(text: str, mp3_path: Path, voice: str, rate: str, pitch: str) -> None:
    try:
        communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
        await communicate.save(str(mp3_path))
    except TypeError:
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(str(mp3_path))


def escape_ass_text(text: str) -> str:
    return text.replace("\\", " ").replace("{", "(").replace("}", ")").strip()


def format_ass_time(seconds: float) -> str:
    total_cs = max(0, int(round(seconds * 100)))
    hours, rem = divmod(total_cs, 360_000)
    minutes, rem = divmod(rem, 6_000)
    secs, cs = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def build_ass_file(cues: list[tuple[float, float, str, str]], out_path: Path) -> None:
    header = """[Script Info]
Title: AnimeForge
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Narrator,DejaVu Sans,50,&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,-1,0,0,0,100,100,0,0,1,5,2,2,72,72,290,1
Style: Dialogue,DejaVu Sans,58,&H003CE6FF,&H003CE6FF,&H00000000,&HAA000000,-1,-1,0,0,100,100,0,0,1,6,3,2,72,72,290,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header.rstrip()]
    for start, end, style, text in cues:
        wrap_width = 24 if style == "Dialogue" else 28
        wrapped = r"\N".join(textwrap.wrap(escape_ass_text(text), width=wrap_width))
        if not wrapped:
            continue
        lines.append(
            f"Dialogue: 0,{format_ass_time(start)},{format_ass_time(end)},{style},,0,0,0,,{wrapped}"
        )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def choose_dialogue_pitch(scene: dict, characters: list[dict], idx: int) -> str:
    """Alterna o tom de voz entre os personagens quando possível."""
    narration = (scene.get("narration_ptbr") or "").lower()
    for pos, ch in enumerate(characters[:2]):
        name = (ch.get("name") or "").lower()
        if name and name in narration:
            return "-8Hz" if pos == 0 else "+5Hz"
    return "-8Hz" if idx % 2 == 1 else "+5Hz"


def build_scene_audio_and_cues(
    scene: dict,
    characters: list[dict],
    audio_mode: str,
    use_sfx: bool,
    assets_dir: Path,
    tmp_dir: Path,
    idx: int,
    voice: str,
) -> tuple[Path, float, list[tuple[float, float, str, str]]]:
    """Gera áudio sincronizado (voz + SFX opcional) e os tempos exatos das legendas."""
    min_dur = float(scene["duration_sec"])
    narration = (scene.get("narration_ptbr") or "").strip()
    dialogue = (scene.get("dialogue_ptbr") or "").strip()

    segments: list[tuple[str, str, str, str]] = []
    if audio_mode == "narration":
        if narration:
            segments.append(("Narrator", narration, "+10%", "-4Hz"))
        elif dialogue:
            segments.append(("Dialogue", dialogue, "+12%", choose_dialogue_pitch(scene, characters, idx)))
    elif audio_mode == "dialogue":
        if dialogue:
            segments.append(("Dialogue", dialogue, "+12%", choose_dialogue_pitch(scene, characters, idx)))
        elif narration:
            segments.append(("Narrator", narration, "+10%", "-4Hz"))
    else:
        if narration:
            segments.append(("Narrator", narration, "+12%", "-4Hz"))
        if dialogue:
            segments.append(("Dialogue", dialogue, "+14%", choose_dialogue_pitch(scene, characters, idx)))

    cues: list[tuple[float, float, str, str]] = []
    voice_parts: list[Path] = []
    cursor = 0.08

    if segments:
        lead_wav = tmp_dir / f"lead_{idx:02d}.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r={SAMPLE_RATE}:cl=stereo",
                "-t", f"{cursor:.3f}", "-c:a", "pcm_s16le", str(lead_wav),
            ],
            check=True,
        )
        voice_parts.append(lead_wav)

    for seg_i, (style, text, rate, pitch) in enumerate(segments):
        mp3_path = tmp_dir / f"tts_{idx:02d}_{seg_i}.mp3"
        wav_path = tmp_dir / f"tts_{idx:02d}_{seg_i}.wav"
        try:
            asyncio.run(_tts_to_mp3(text, mp3_path, voice, rate, pitch))
            if mp3_path.exists() and mp3_path.stat().st_size > 0:
                seg_dur = probe_duration(mp3_path)
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-i", str(mp3_path),
                        "-ar", str(SAMPLE_RATE), "-ac", "2", "-c:a", "pcm_s16le",
                        str(wav_path),
                    ],
                    check=True,
                )
                voice_parts.append(wav_path)
                cues.append((cursor, cursor + seg_dur, style, text))
                cursor += seg_dur

                if seg_i < len(segments) - 1:
                    gap = 0.12
                    gap_wav = tmp_dir / f"gap_{idx:02d}_{seg_i}.wav"
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r={SAMPLE_RATE}:cl=stereo",
                            "-t", f"{gap:.3f}", "-c:a", "pcm_s16le", str(gap_wav),
                        ],
                        check=True,
                    )
                    voice_parts.append(gap_wav)
                    cursor += gap
        except Exception as exc:
            print(f"[aviso] TTS falhou na cena {idx} ({style}): {exc}")

    target_dur = max(min_dur, round(cursor + 0.15, 2))
    voice_track = tmp_dir / f"voice_{idx:02d}.wav"

    if voice_parts:
        lst = tmp_dir / f"vlist_{idx:02d}.txt"
        lst.write_text("\n".join(f"file '{p.name}'" for p in voice_parts) + "\n", encoding="utf-8")
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst.name,
                "-af", "apad", "-t", f"{target_dur:.3f}",
                "-ar", str(SAMPLE_RATE), "-ac", "2", "-c:a", "pcm_s16le",
                voice_track.name,
            ],
            cwd=tmp_dir,
            check=True,
        )
    else:
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r={SAMPLE_RATE}:cl=stereo",
                "-t", f"{target_dur:.3f}", "-c:a", "pcm_s16le", str(voice_track),
            ],
            check=True,
        )

    if not cues and (narration or dialogue):
        cues.append((0.1, max(0.5, target_dur - 0.1), "Narrator", narration or dialogue))

    if not use_sfx:
        return voice_track, target_dur, cues

    sfx_name = (scene.get("sfx") or "").strip().lower()
    custom_sfx = find_custom_audio(assets_dir / "sfx", [sfx_name]) if sfx_name else None
    if custom_sfx:
        sfx_path = custom_sfx
    else:
        sfx_path = tmp_dir / f"sfx_{idx:02d}.wav"
        synth_sfx(sfx_name, sfx_path, seed=100 + idx)

    sfx_gain = 0.85 if scene["fx"].get("impact_frame") else 0.50
    mixed_wav = tmp_dir / f"audio_{idx:02d}.wav"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(voice_track),
            "-i", str(sfx_path),
            "-filter_complex",
            f"[0:a]volume=2.0[v];[1:a]apad,atrim=0:{target_dur:.3f},volume={sfx_gain}[s];"
            f"[v][s]amix=inputs=2:duration=first:dropout_transition=0,alimiter=limit=0.95[aout]",
            "-map", "[aout]",
            "-ar", str(SAMPLE_RATE), "-ac", "2", "-c:a", "pcm_s16le",
            "-t", f"{target_dur:.3f}",
            str(mixed_wav),
        ],
        check=True,
    )
    return mixed_wav, target_dur, cues


def render_scene_clip(
    scene: dict,
    media_path: Path,
    is_video: bool,
    is_placeholder: bool,
    audio_wav: Path,
    duration_sec: float,
    out_mp4: Path,
    tmp_dir: Path,
    fps: int,
) -> None:
    frames = max(1, int(round(duration_sec * fps)))
    fx = scene["fx"]
    filters: list[str] = []

    if is_video:
        filters.append(f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase")
        filters.append(f"crop={WIDTH}:{HEIGHT}")
        filters.append(f"fps={fps}")
    else:
        filters.append("scale=1440:2560:force_original_aspect_ratio=increase")
        filters.append("crop=1440:2560")
        zp = fx.get("zoom_pan", "zoom_in")
        denom = max(1, frames)
        if zp == "zoom_in":
            filters.append(
                f"zoompan=z='min(1.0+0.14*on/{denom},1.14)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={WIDTH}x{HEIGHT}:fps={fps}"
            )
        elif zp == "zoom_out":
            filters.append(
                f"zoompan=z='max(1.0,1.14-0.14*on/{denom})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={WIDTH}x{HEIGHT}:fps={fps}"
            )
        elif zp == "pan_left":
            filters.append(
                f"zoompan=z='1.12':x='(iw-iw/zoom)*(1-on/{denom})':y='ih/2-(ih/zoom/2)':d={frames}:s={WIDTH}x{HEIGHT}:fps={fps}"
            )
        elif zp == "pan_right":
            filters.append(
                f"zoompan=z='1.12':x='(iw-iw/zoom)*(on/{denom})':y='ih/2-(ih/zoom/2)':d={frames}:s={WIDTH}x{HEIGHT}:fps={fps}"
            )
        else:
            filters.append(
                f"zoompan=z='1.0':x='0':y='0':d={frames}:s={WIDTH}x{HEIGHT}:fps={fps}"
            )

    shake = fx.get("camera_shake", "none")
    if shake != "none":
        amp = 11 if shake == "light" else 24
        filters.append("scale=1160:2062")
        filters.append(
            f"crop={WIDTH}:{HEIGHT}:x='40+{amp}*exp(-t*1.2)*sin(n*2.3)':y='71+{amp}*exp(-t*1.2)*cos(n*2.7)'"
        )

    if fx.get("impact_frame"):
        filters.append("drawbox=x=0:y=0:w=iw:h=ih:color=white@0.95:t=fill:enable='lt(t,0.06)'")
        filters.append("eq=contrast=2.1:brightness=0.05:saturation=0:enable='between(t,0.06,0.12)'")
        filters.append("drawbox=x=0:y=0:w=iw:h=ih:color=white@0.38:t=fill:enable='between(t,0.12,0.18)'")

    filters.append("setsar=1")
    filters.append("format=yuv420p")
    vf_chain = ",".join(filters)

    use_speed_overlay = (not is_video) and (not is_placeholder) and bool(fx.get("speed_lines"))
    cmd: list[str] = ["ffmpeg", "-y"]
    if is_video:
        cmd.extend(["-stream_loop", "-1", "-i", str(media_path)])
    else:
        cmd.extend(["-i", str(media_path)])
    cmd.extend(["-i", str(audio_wav)])

    if use_speed_overlay:
        overlay_png = tmp_dir / f"speed_{scene['index']:02d}.png"
        make_speed_lines_overlay(
            overlay_png,
            is_flow=bool(scene.get("is_flow_highlight")),
            seed=200 + int(scene["index"]),
        )
        cmd.extend(["-loop", "1", "-i", str(overlay_png)])
        cmd.extend([
            "-filter_complex",
            f"[0:v]{vf_chain}[base];[base][2:v]overlay=0:0:shortest=1:enable='lt(mod(t,0.16),0.10)'[vout]",
            "-map", "[vout]",
            "-map", "1:a:0",
        ])
    else:
        cmd.extend(["-vf", vf_chain, "-map", "0:v:0", "-map", "1:a:0"])

    cmd.extend([
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "22",
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", str(SAMPLE_RATE),
        "-ac", "2",
        "-t", f"{duration_sec:.3f}",
        str(out_mp4),
    ])
    subprocess.run(cmd, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Renderizador AnimeForge")
    parser.add_argument("--storyboard", default="scripts/sample_storyboard.json")
    parser.add_argument("--schema", default="shared/storyboard.schema.json")
    parser.add_argument("--assets-dir", default="assets")
    parser.add_argument("--output", default="out/teste-01.mp4")
    parser.add_argument("--audio-mode", choices=["both", "narration", "dialogue"], default="both")
    parser.add_argument("--voice", default=DEFAULT_VOICE)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--no-sfx", action="store_true")
    parser.add_argument("--no-bgm", action="store_true")
    args = parser.parse_args()

    storyboard_path = Path(args.storyboard).resolve()
    schema_path = Path(args.schema).resolve()
    assets_dir = Path(args.assets_dir).resolve()
    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
    if schema_path.exists():
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        jsonschema.validate(instance=storyboard, schema=schema)
        print("Storyboard validado contra storyboard.schema.json.")

    scenes = storyboard["scenes"]
    characters = storyboard.get("characters", [])
    total = len(scenes)
    title = storyboard["title"]

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        clip_names: list[str] = []
        all_cues: list[tuple[float, float, str, str]] = []
        elapsed = 0.0
        real_count = 0

        for scene in scenes:
            idx = int(scene["index"])
            media_path, is_video = find_scene_media(assets_dir, idx)
            if media_path is not None:
                is_placeholder = False
                real_count += 1
                print(f"[cena {idx}] Usando mídia real: {media_path.name}")
            else:
                media_path = tmp_dir / f"card_{idx:02d}.png"
                make_placeholder(scene, total, media_path, title)
                is_video = False
                is_placeholder = True
                print(f"[cena {idx}] Sem mídia em assets/ — usando cartão placeholder.")

            audio_wav, actual_dur, scene_cues = build_scene_audio_and_cues(
                scene=scene,
                characters=characters,
                audio_mode=args.audio_mode,
                use_sfx=not args.no_sfx,
                assets_dir=assets_dir,
                tmp_dir=tmp_dir,
                idx=idx,
                voice=args.voice,
            )

            clip_name = f"scene_{idx:02d}.mp4"
            clip_path = tmp_dir / clip_name
            render_scene_clip(
                scene=scene,
                media_path=media_path,
                is_video=is_video,
                is_placeholder=is_placeholder,
                audio_wav=audio_wav,
                duration_sec=actual_dur,
                out_mp4=clip_path,
                tmp_dir=tmp_dir,
                fps=args.fps,
            )
            clip_names.append(clip_name)

            for c_start, c_end, c_style, c_text in scene_cues:
                all_cues.append((elapsed + c_start, elapsed + c_end, c_style, c_text))
            elapsed += actual_dur

        concat_file = tmp_dir / "concat.txt"
        concat_file.write_text(
            "\n".join(f"file '{name}'" for name in clip_names) + "\n",
            encoding="utf-8",
        )
        raw_mp4 = tmp_dir / "raw.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", "raw.mp4"],
            cwd=tmp_dir,
            check=True,
        )

        source_for_subs = raw_mp4
        if not args.no_bgm:
            custom_bgm = find_custom_audio(assets_dir / "music", ["bgm", "music", "trilha"])
            if custom_bgm:
                bgm_path = custom_bgm
            else:
                bgm_path = tmp_dir / "bgm_loop.wav"
                synth_bgm_loop(bgm_path)
            fade_d = min(1.2, elapsed)
            fade_start = max(0.0, elapsed - fade_d)
            with_bgm = tmp_dir / "with_bgm.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-i", str(raw_mp4),
                    "-stream_loop", "-1", "-i", str(bgm_path),
                    "-filter_complex",
                    f"[0:a]volume=1.8[m];[1:a]atrim=0:{elapsed:.3f},volume=0.26,afade=t=out:st={fade_start:.3f}:d={fade_d:.3f}[b];"
                    f"[m][b]amix=inputs=2:duration=first:dropout_transition=0,alimiter=limit=0.95[aout]",
                    "-map", "0:v:0",
                    "-map", "[aout]",
                    "-c:v", "copy",
                    "-c:a", "aac",
                    "-b:a", "192k",
                    "-ar", str(SAMPLE_RATE),
                    "-ac", "2",
                    "-t", f"{elapsed:.3f}",
                    str(with_bgm),
                ],
                check=True,
            )
            source_for_subs = with_bgm

        ass_file = tmp_dir / "captions.ass"
        build_ass_file(all_cues, ass_file)

        final_mp4 = tmp_dir / "final.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", str(source_for_subs),
                "-vf", "ass=captions.ass",
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-crf", "22",
                "-pix_fmt", "yuv420p",
                "-c:a", "copy",
                "-movflags", "+faststart",
                str(final_mp4),
            ],
            cwd=tmp_dir,
            check=True,
        )

        shutil.copy2(final_mp4, out_path)
        print(f"Vídeo final gerado em: {out_path} ({elapsed:.1f}s | {real_count}/{total} cenas com mídia real)")


if __name__ == "__main__":
    main()
