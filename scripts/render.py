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
    draw.rounded_rectangle([left + 45, bottom - 155, right - 45, bottom - 85], radius=1
