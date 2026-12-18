import argparse
import asyncio
import json
import math
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path

import edge_tts
import jsonschema
from PIL import Image, ImageDraw, ImageFont

WIDTH = 1080
HEIGHT = 1920
FPS = 25
VOICE = "pt-BR-AntonioNeural"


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


def make_placeholder(scene: dict, total_scenes: int, out_path: Path, title: str) -> None:
    is_flow = bool(scene.get("is_flow_highlight"))
    accent = (43, 217, 254) if is_flow else (255, 107, 44)
    img = Image.new("RGB", (WIDTH, HEIGHT), (11, 13, 18))
    draw = ImageDraw.Draw(img)

    # Fundo com gradiente escuro sutil
    for y in range(0, HEIGHT, 4):
        ratio = 1.0 - abs((y / HEIGHT) - 0.48) * 1.6
        ratio = max(0.0, ratio)
        r = int(11 + accent[0] * 0.14 * ratio)
        g = int(13 + accent[1] * 0.14 * ratio)
        b = int(18 + accent[2] * 0.14 * ratio)
        draw.rectangle([0, y, WIDTH, y + 4], fill=(r, g, b))

    # Linhas de velocidade
    if scene["fx"].get("speed_lines"):
        cx, cy = WIDTH // 2, HEIGHT // 2 - 100
        for i in range(28):
            angle = (2 * math.pi * i) / 28
            x1 = cx + int(math.cos(angle) * 260)
            y1 = cy + int(math.sin(angle) * 260)
            x2 = cx + int(math.cos(angle) * 1300)
            y2 = cy + int(math.sin(angle) * 1300)
            draw.line([(x1, y1), (x2, y2)], fill=accent, width=3)

    # Cartão central
    draw.rounded_rectangle(
        [72, 260, WIDTH - 72, HEIGHT - 340],
        radius=28,
        fill=(20, 24, 33),
        outline=accent,
        width=5,
    )

    font_tag = load_font(34, bold=True)
    font_title = load_font(44, bold=True)
    font_body = load_font(48, bold=True)
    font_meta = load_font(30, bold=False)

    draw.text((WIDTH // 2, 165), "ANIMEFORGE", fill=accent, font=font_title, anchor="mm")

    badge = f"CENA {scene['index']}/{total_scenes}"
    if is_flow:
        badge += "  •  CLÍMAX FLOW"
    draw.rounded_rectangle([120, 320, WIDTH - 120, 405], radius=16, fill=accent)
    draw.text((WIDTH // 2, 362), badge, fill=(11, 13, 18), font=font_tag, anchor="mm")

    draw.text(
        (WIDTH // 2, 470),
        f"PLANO: {scene['shot_type'].upper()}",
        fill=(180, 195, 215),
        font=font_meta,
        anchor="mm",
    )

    # Diálogo e narração
    dialogue = f"“{scene['dialogue_ptbr']}”" if scene.get("dialogue_ptbr") else ""
    wrapped_d = "\n".join(textwrap.wrap(dialogue, width=22))
    draw.multiline_text(
        (WIDTH // 2, 760),
        wrapped_d,
        fill=(255, 255, 255),
        font=font_body,
        anchor="mm",
        align="center",
        spacing=18,
    )

    narration = scene.get("narration_ptbr", "")
    wrapped_n = "\n".join(textwrap.wrap(narration, width=30))
    draw.multiline_text(
        (WIDTH // 2, 1140),
        wrapped_n,
        fill=(180, 200, 225),
        font=font_meta,
        anchor="mm",
        align="center",
        spacing=14,
    )

    # Rodapé de metadados
    meta = f"{title}  |  SFX: {scene['sfx']}  |  {scene['fx']['zoom_pan']}"
    wrapped_m = "\n".join(textwrap.wrap(meta, width=38))
    draw.multiline_text(
        (WIDTH // 2, HEIGHT - 420),
        wrapped_m,
        fill=accent,
        font=font_meta,
        anchor="mm",
        align="center",
    )

    img.save(out_path, "PNG")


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


async def _tts_to_mp3(text: str, mp3_path: Path) -> None:
    communicate = edge_tts.Communicate(text, VOICE)
    await communicate.save(str(mp3_path))


def build_audio(text: str, min_duration: float, out_wav: Path, tmp_dir: Path, idx: int) -> float:
    mp3_path = tmp_dir / f"tts_{idx:02d}.mp3"
    if text.strip():
        try:
            asyncio.run(_tts_to_mp3(text.strip(), mp3_path))
            if mp3_path.exists() and mp3_path.stat().st_size > 0:
                audio_dur = probe_duration(mp3_path)
                target_dur = max(float(min_duration), round(audio_dur + 0.15, 2))
                subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-i",
                        str(mp3_path),
                        "-af",
                        "apad",
                        "-t",
                        f"{target_dur:.2f}",
                        "-ar",
                        "44100",
                        "-ac",
                        "2",
                        "-c:a",
                        "pcm_s16le",
                        str(out_wav),
                    ],
                    check=True,
                )
                return target_dur
        except Exception as exc:
            print(f"[aviso] TTS falhou na cena {idx}, usando silêncio: {exc}")

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            f"{float(min_duration):.2f}",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        check=True,
    )
    return float(min_duration)


def render_scene_clip(
    scene: dict,
    media_path: Path,
    is_video: bool,
    audio_wav: Path,
    duration_sec: float,
    out_mp4: Path,
) -> None:
    frames = max(1, int(round(duration_sec * FPS)))
    fx = scene["fx"]
    filters: list[str] = []

    if is_video:
        filters.append(f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase")
        filters.append(f"crop={WIDTH}:{HEIGHT}")
        filters.append(f"fps={FPS}")
    else:
        zp = fx.get("zoom_pan", "zoom_in")
        if zp == "zoom_in":
            filters.append(
                f"zoompan=z='min(zoom+0.002,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS}"
            )
        elif zp == "zoom_out":
            filters.append(
                f"zoompan=z='if(lte(on,1),1.15,max(1.0,zoom-0.002))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS}"
            )
        elif zp == "pan_left":
            filters.append(
                f"zoompan=z='1.12':x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-(ih/zoom/2)':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS}"
            )
        elif zp == "pan_right":
            filters.append(
                f"zoompan=z='1.12':x='(iw-iw/zoom)*(on/{frames})':y='ih/2-(ih/zoom/2)':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS}"
            )
        else:
            filters.append(
                f"zoompan=z='1.0':x='0':y='0':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS}"
            )

    shake = fx.get("camera_shake", "none")
    if shake != "none":
        amp = 10 if shake == "light" else 22
        filters.append("scale=1130:2008")
        filters.append(f"crop={WIDTH}:{HEIGHT}:x='25+{amp}*sin(n*1.9)':y='44+{amp}*cos(n*2.3)'")

    if fx.get("impact_frame"):
        filters.append("drawbox=x=0:y=0:w=iw:h=ih:color=white@0.92:t=fill:enable='lt(t,0.08)'")

    filters.append("format=yuv420p")
    vf = ",".join(filters)

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(media_path),
            "-i",
            str(audio_wav),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-r",
            str(FPS),
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-t",
            f"{duration_sec:.2f}",
            str(out_mp4),
        ],
        check=True,
    )


def format_srt_time(seconds: float) -> str:
    total_ms = int(round(seconds * 1000))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Renderizador AnimeForge")
    parser.add_argument("--storyboard", default="scripts/sample_storyboard.json")
    parser.add_argument("--schema", default="shared/storyboard.schema.json")
    parser.add_argument("--assets-dir", default="assets")
    parser.add_argument("--output", default="out/teste-01.mp4")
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
    total = len(scenes)
    title = storyboard["title"]

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        clip_names: list[str] = []
        srt_lines: list[str] = []
        elapsed = 0.0

        for scene in scenes:
            idx = scene["index"]
            custom_mp4 = assets_dir / f"scene_{idx:02d}.mp4"
            custom_png = assets_dir / f"scene_{idx:02d}.png"

            if custom_mp4.exists():
                media_path, is_video = custom_mp4, True
            elif custom_png.exists():
                media_path, is_video = custom_png, False
            else:
                media_path = tmp_dir / f"card_{idx:02d}.png"
                make_placeholder(scene, total, media_path, title)
                is_video = False

            spoken_text = scene.get("narration_ptbr") or scene.get("dialogue_ptbr") or ""
            audio_wav = tmp_dir / f"audio_{idx:02d}.wav"
            actual_dur = build_audio(spoken_text, scene["duration_sec"], audio_wav, tmp_dir, idx)

            clip_name = f"scene_{idx:02d}.mp4"
            clip_path = tmp_dir / clip_name
            render_scene_clip(scene, media_path, is_video, audio_wav, actual_dur, clip_path)
            clip_names.append(clip_name)

            subtitle_text = scene.get("dialogue_ptbr") or spoken_text
            start_ts = format_srt_time(elapsed)
            end_ts = format_srt_time(elapsed + actual_dur)
            srt_lines.append(f"{idx}\n{start_ts} --> {end_ts}\n{subtitle_text}\n")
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

        srt_file = tmp_dir / "captions.srt"
        srt_file.write_text("\n".join(srt_lines), encoding="utf-8")

        subtitled_mp4 = tmp_dir / "final.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                "raw.mp4",
                "-vf",
                "subtitles=captions.srt:force_style='FontName=DejaVu Sans,FontSize=10,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=38'",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-c:a",
                "copy",
                "final.mp4",
            ],
            cwd=tmp_dir,
            check=True,
        )

        shutil.copy2(subtitled_mp4, out_path)
        print(f"Vídeo final gerado em: {out_path} ({elapsed:.1f}s)")


if __name__ == "__main__":
    main()
