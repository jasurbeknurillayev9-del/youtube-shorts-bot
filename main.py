import asyncio
import json
import os
from pathlib import Path
import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import AudioFileClip, CompositeVideoClip, ImageClip

BASE_DIR = Path(__file__).resolve().parent
QUOTES_FILE = BASE_DIR / "quotes.json"
AUDIO_FILE = BASE_DIR / "voice.mp3"
OUTPUT_FILE = BASE_DIR / "output.mp4"

WIDTH, HEIGHT = 1080, 1920
VOICE = "en-US-ChristopherNeural"

FALLBACK_QUOTES = [
    {
        "title": "Discipline Beats Motivation #Shorts",
        "quote": "Discipline is choosing between what you want now and what you want most.",
        "author": "Abraham Lincoln",
    }
]


def load_quotes() -> list[dict]:
    if not QUOTES_FILE.exists():
        return FALLBACK_QUOTES
    with QUOTES_FILE.open("r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, list) or not data:
        return FALLBACK_QUOTES
    return data


def get_font(size: int, bold: bool = False):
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


def make_background_frame(quote: str, author: str) -> np.ndarray:
    img = Image.new("RGB", (WIDTH, HEIGHT), (15, 18, 28))
    draw = ImageDraw.Draw(img)

    # Yuqori va pastki yumshoq gradient effekt
    for y in range(HEIGHT):
        t = y / HEIGHT
        r = int(15 + 22 * t)
        g = int(18 + 14 * (1 - abs(t - 0.5) * 2))
        b = int(32 + 38 * (1 - t))
        draw.line([(0, y), (WIDTH, y)], fill=(r, g, b))

    quote_font = get_font(64, bold=True)
    author_font = get_font(42, bold=False)

    lines = wrap_text(draw, f"“{quote}”", quote_font, max_width=WIDTH - 160)
    line_height = 88
    total_height = len(lines) * line_height
    start_y = (HEIGHT - total_height) // 2 - 40

    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=quote_font)
        w = bbox[2] - bbox[0]
        x = (WIDTH - w) // 2
        y = start_y + i * line_height
        draw.text((x + 3, y + 3), line, font=quote_font, fill=(0, 0, 0))
        draw.text((x, y), line, font=quote_font, fill=(248, 250, 252))

    author_text = f"— {author}"
    abbox = draw.textbbox((0, 0), author_text, font=author_font)
    aw = abbox[2] - abbox[0]
    ax = (WIDTH - aw) // 2
    ay = start_y + total_height + 55
    draw.text((ax, ay), author_text, font=author_font, fill=(148, 163, 184))

    return np.array(img)


async def create_voice(text: str, out_path: Path) -> None:
    communicate = edge_tts.Communicate(text=text, voice=VOICE)
    await communicate.save(str(out_path))


def main() -> None:
    quotes = load_quotes()
    index = int(os.environ.get("QUOTE_INDEX", "0")) % len(quotes)
    item = quotes[index]

    quote = (item.get("quote") or item.get("text") or item.get("title") or "").strip()
    author = (item.get("author") or "Unknown").strip()
    spoken_text = f"{quote}. {author}." if author != "Unknown" else quote

    asyncio.run(create_voice(spoken_text, AUDIO_FILE))

    audio_clip = AudioFileClip(str(AUDIO_FILE))
    duration = max(audio_clip.duration + 0.8, 3.0)

    frame = make_background_frame(quote, author)
    video_clip = (
        ImageClip(frame)
        .set_duration(duration)
        .set_audio(audio_clip)
    )

    video_clip.write_videofile(
        str(OUTPUT_FILE),
        fps=24,
        codec="libx264",
        audio_codec="aac",
        preset="medium",
        threads=2,
    )

    audio_clip.close()
    video_clip.close()
    print(f"Tayyor: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
