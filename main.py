import asyncio
import json
import os
from pathlib import Path
import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import AudioFileClip, ImageClip, concatenate_videoclips

BASE_DIR = Path(__file__).resolve().parent
STORY_FILE = BASE_DIR / "story.json"
TEMP_DIR = BASE_DIR / "temp_audio"
OUTPUT_FILE = BASE_DIR / "output.mp4"

WIDTH, HEIGHT = 1080, 1920
VOICE = "uz-UZ-SardorNeural"  # Inglizcha kerak bo'lsa: "en-US-ChristopherNeural"

DEFAULT_STORY = [
    {
        "day": "1-KUN",
        "amount": "$10",
        "text": "Bugun menda atigi 10 dollar bor, lekin maqsadim katta.",
        "image": "assets/scene1.png",
    },
    {
        "day": "30-KUN",
        "amount": "$5,000",
        "text": "Intizom va mehnat bilan natija albatta keladi!",
        "image": "assets/scene2.png",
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


def load_or_create_bg(image_rel_path: str, scene_index: int) -> Image.Image:
    if image_rel_path:
        img_path = BASE_DIR / image_rel_path
        if img_path.exists():
            img = Image.open(img_path).convert("RGB")
            return img.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)

    # Rasm bo'lmasa — sahna uchun rangli gradient fon
    palettes = [
        ((15, 23, 42), (30, 58, 138)),
        ((24, 24, 27), (88, 28, 135)),
        ((6, 78, 59), (15, 23, 42)),
        ((127, 29, 29), (24, 24, 27)),
    ]
    c1, c2 = palettes[scene_index % len(palettes)]
    img = Image.new("RGB", (WIDTH, HEIGHT), c1)
    draw = ImageDraw.Draw(img)
    for y in range(HEIGHT):
        t = y / HEIGHT
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (WIDTH, y)], fill=(r, g, b))
    return img


def render_scene_frame(scene: dict, index: int) -> np.ndarray:
    img = load_or_create_bg(scene.get("image", ""), index)
    draw = ImageDraw.Draw(img)

    # 1. Yuqori hisoblagich paneli (KUN | SUMMA)
    day_text = str(scene.get("day", f"{index + 1}-KUN"))
    amount_text = str(scene.get("amount", ""))
    badge_text = f"{day_text}  |  {amount_text}" if amount_text else day_text

    badge_font = get_font(54, bold=True)
    bbox = draw.textbbox((0, 0), badge_text, font=badge_font)
    bw = bbox[2] - bbox[0]
    bh = bbox[3] - bbox[1]
    pad_x, pad_y = 48, 24
    box_x1 = (WIDTH - bw) // 2 - pad_x
    box_y1 = 110
    box_x2 = (WIDTH + bw) // 2 + pad_x
    box_y2 = box_y1 + bh + pad_y * 2

    draw.rounded_rectangle(
        [box_x1, box_y1, box_x2, box_y2],
        radius=28,
        fill=(15, 23, 42),
        outline=(34, 197, 94),
        width=6,
    )
    draw.text(
        ((WIDTH - bw) // 2, box_y1 + pad_y - 4),
        badge_text,
        font=badge_font,
        fill=(74, 222, 128),
    )

    # 2. Pastki qismda katta subtitrlar
    text = str(scene.get("text", "")).strip()
    sub_font = get_font(60, bold=True)
    lines = wrap_text(draw, text, sub_font, max_width=WIDTH - 140)
    line_height = 82
    total_h = len(lines) * line_height
    start_y = HEIGHT - total_h - 260

    # Subtitr orqasida yengil qora fon
    if lines:
        draw.rounded_rectangle(
            [50, start_y - 28, WIDTH - 50, start_y + total_h + 24],
            radius=24,
            fill=(0, 0, 0),
        )

    for i, line in enumerate(lines):
        lbbox = draw.textbbox((0, 0), line, font=sub_font)
        lw = lbbox[2] - lbbox[0]
        lx = (WIDTH - lw) // 2
        ly = start_y + i * line_height
        draw.text((lx + 3, ly + 3), line, font=sub_font, fill=(0, 0, 0))
        draw.text((lx, ly), line, font=sub_font, fill=(255, 255, 255))

    return np.array(img)


async def generate_audio(text: str, out_path: Path) -> None:
    communicate = edge_tts.Communicate(text=text, voice=VOICE)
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
        duration = max(audio_clip.duration + 0.35, 2.0)

        frame = render_scene_frame(scene, i)
        clip = ImageClip(frame).set_duration(duration).set_audio(audio_clip)
        clips.append(clip)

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
