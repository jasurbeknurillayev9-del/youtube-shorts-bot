import asyncio
import json
import math
import os
from pathlib import Path
import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import AudioFileClip, VideoClip, concatenate_videoclips

BASE_DIR = Path(__file__).resolve().parent
STORY_FILE = BASE_DIR / "story.json"
TEMP_DIR = BASE_DIR / "temp_audio"
OUTPUT_FILE = BASE_DIR / "output.mp4"

WIDTH, HEIGHT = 1080, 1920
VOICE = "uz-UZ-SardorNeural"

DEFAULT_STORY = [
    {
        "day": "1-SAHNA",
        "amount": "0:00",
        "text": "Quyoshli o‘rmonda kichik quyoncha Bobo yangi do‘st qidirib yurardi.",
        "image": "assets/kid1.png",
        "min_duration": 9.0,
    },
    {
        "day": "2-SAHNA",
        "amount": "0:09",
        "text": "Birdan u yaltiroq sariq yulduzchani topib oldi!",
        "image": "assets/kid2.png",
        "min_duration": 9.0,
    },
    {
        "day": "3-SAHNA",
        "amount": "0:18",
        "text": "Yulduzcha Boboga kulib: «Kel, birga sakrab o‘ynaymiz!» — dedi.",
        "image": "assets/kid3.png",
        "min_duration": 9.5,
    },
    {
        "day": "4-SAHNA",
        "amount": "0:28",
        "text": "Ular kamalak ostida kuylashdi. Xayrli kun, do‘stlar!",
        "image": "assets/kid4.png",
        "min_duration": 9.5,
    },
]


def load_story() -> list[dict]:
    if not STORY_FILE.exists():
        return DEFAULT_STORY
    with STORY_FILE.open("r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, list) or not data:
        return DEFAULT_STORY
    return data


def get_font(size: int, bold: bool = True):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    words = text.split()
    lines = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        bbox = draw.textbbox((0, 0), trial, font=font)
        if bbox[2] - bbox[0] <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def load_base_image(image_rel_path: str, scene_index: int) -> Image.Image:
    if image_rel_path:
        img_path = BASE_DIR / image_rel_path
        if img_path.exists():
            img = Image.open(img_path).convert("RGB")
            # Zoom va bounce vaqtida cheti oq/bo'sh qolmasligi uchun biroz kattaroq olamiz
            return img.resize((int(WIDTH * 1.22), int(HEIGHT * 1.22)), Image.Resampling.LANCZOS)

    palettes = [
        ((56, 189, 248), (187, 247, 208)),
        ((253, 224, 71), (134, 239, 172)),
        ((196, 181, 253), (125, 211, 252)),
        ((254, 205, 211), (253, 230, 138)),
    ]
    c1, c2 = palettes[scene_index % len(palettes)]
    img = Image.new("RGB", (int(WIDTH * 1.22), int(HEIGHT * 1.22)), c1)
    draw = ImageDraw.Draw(img)
    w, h = img.size
    for y in range(h):
        t = y / h
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    return img


def draw_outlined_text(draw, pos, text, font, fill, outline=(25, 35, 55), width=6):
    x, y = pos
    for dx in range(-width, width + 1):
        for dy in range(-width, width + 1):
            if dx * dx + dy * dy <= width * width:
                draw.text((x + dx, y + dy), text, font=font, fill=outline)
    draw.text((x, y), text, font=font, fill=fill)


def make_scene_clip(scene: dict, index: int, audio_clip: AudioFileClip) -> VideoClip:
    min_dur = float(scene.get("min_duration", 8.5))
    duration = max(audio_clip.duration + 0.8, min_dur)
    base_img = load_base_image(scene.get("image", ""), index)
    bw, bh = base_img.size

    text = str(scene.get("text", "")).strip()
    sub_font = get_font(56, bold=True)
    badge_font = get_font(40, bold=True)

    probe_img = Image.new("RGB", (WIDTH, HEIGHT))
    probe_draw = ImageDraw.Draw(probe_img)
    lines = wrap_text(probe_draw, text, sub_font, max_width=WIDTH - 140)
    line_h = 74
    total_sub_h = len(lines) * line_h
    sub_start_y = HEIGHT - total_sub_h - 230

    badge_text = f"{scene.get('day', f'{index + 1}-SAHNA')}"
    bb = probe_draw.textbbox((0, 0), badge_text, font=badge_font)
    badge_w = bb[2] - bb[0]

    def make_frame(t: float) -> np.ndarray:
        progress = min(max(t / duration, 0.0), 1.0)
        # Yumshoq zoom + sakrash (bounce) effekti
        zoom = 1.0 + 0.08 * progress + 0.015 * math.sin(t * 2.4)
        crop_w = int(WIDTH / zoom)
        crop_h = int(HEIGHT / zoom)

        pan_dir = -1 if index % 2 == 0 else 1
        cx = (bw - crop_w) // 2 + int(pan_dir * 45 * (progress - 0.5))
        bounce_y = int(18 * abs(math.sin(t * 3.2)))
        cy = (bh - crop_h) // 2 - bounce_y

        cx = max(0, min(cx, bw - crop_w))
        cy = max(0, min(cy, bh - crop_h))

        frame_img = base_img.crop((cx, cy, cx + crop_w, cy + crop_h)).resize(
            (WIDTH, HEIGHT), Image.Resampling.BILINEAR
        )
        draw = ImageDraw.Draw(frame_img)

        # Yuqori kichik sahna belgisi
        draw.rounded_rectangle(
            [(WIDTH - badge_w) // 2 - 32, 85, (WIDTH + badge_w) // 2 + 32, 165],
            radius=36,
            fill=(255, 255, 255),
            outline=(56, 189, 248),
            width=5,
        )
        draw.text(
            ((WIDTH - badge_w) // 2, 102),
            badge_text,
            font=badge_font,
            fill=(30, 41, 59),
        )

        # Pastki yumshoq subtitr lentasi
        if lines:
            draw.rounded_rectangle(
                [56, sub_start_y - 24, WIDTH - 56, sub_start_y + total_sub_h + 24],
                radius=32,
                fill=(25, 35, 55),
            )
            for i, line in enumerate(lines):
                lb = draw.textbbox((0, 0), line, font=sub_font)
                lw = lb[2] - lb[0]
                lx = (WIDTH - lw) // 2
                ly = sub_start_y + i * line_h
                draw_outlined_text(draw, (lx, ly), line, sub_font, fill=(255, 250, 205))

        return np.array(frame_img)

    return VideoClip(make_frame, duration=duration).set_audio(audio_clip)


async def generate_audio(text: str, out_path: Path) -> None:
    communicate = edge_tts.Communicate(text=text, voice=VOICE, rate="-5%")
    await communicate.save(str(out_path))


def main() -> None:
    TEMP_DIR.mkdir(exist_ok=True)
    story = load_story()

    clips = []
    audio_clips = []

    for i, scene in enumerate(story):
        text = str(scene.get("text", "")).strip()
        audio_path = TEMP_DIR / f"scene_{i}.mp3"
        asyncio.run(generate_audio(text, audio_path))

        audio_clip = AudioFileClip(str(audio_path))
        audio_clips.append(audio_clip)
        clips.append(make_scene_clip(scene, i, audio_clip))

    final_video = concatenate_videoclips(clips, method="compose")
    final_video.write_videofile(
        str(OUTPUT_FILE),
        fps=24,
        codec="libx264",
        audio_codec="aac",
        preset="medium",
        threads=2,
    )

    for ac in audio_clips:
        ac.close()
    for c in clips:
        c.close()
    final_video.close()
    print(f"Tayyor: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
