import asyncio
import json
import os
import random
import subprocess
import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from moviepy.editor import ImageClip, VideoFileClip, AudioFileClip, CompositeAudioClip
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials

with open("quotes.json", "r", encoding="utf-8") as f:
    quotes = json.load(f)
item = random.choice(quotes)

VOICE = "uz-UZ-SardorNeural"
AUDIO_FILE = "voice.mp3"
MUSIC_FILE = "ambient_music.wav"
BG_IMAGE = "bg_generated.png"
OUTPUT_VIDEO = "output.mp4"

async def create_voice(text, out_file):
    communicate = edge_tts.Communicate(text, VOICE)
    await communicate.save(out_file)

def make_gradient_bg(path="bg_generated.png", w=1080, h=1920):
    img = Image.new("RGB", (w, h), (10, 14, 26))
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        r = int(12 + 28 * t)
        g = int(16 + 22 * (1 - abs(t - 0.5) * 2))
        b = int(34 + 55 * (1 - t))
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    # Markazda yumshoq nur
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.ellipse((w//2 - 420, h//2 - 420, w//2 + 420, h//2 + 420), fill=(70, 110, 220, 55))
    overlay = overlay.filter(ImageFilter.GaussianBlur(140))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    img.save(path)

def make_ambient_music(duration, out_wav="ambient_music.wav"):
    # Yumshoq 2-ovozli ambient pad (ffmpeg)
    d = max(duration, 5.0)
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"sine=frequency=110:duration={d}",
        "-f", "lavfi", "-i", f"sine=frequency=164.81:duration={d}",
        "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=longest,lowpass=f=320,volume=0.25",
        out_wav
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# 1. Ovoz
asyncio.run(create_voice(item["text"], AUDIO_FILE))
voice_clip = AudioFileClip(AUDIO_FILE)
duration = voice_clip.duration + 1.0

# 2. Fon
if os.path.exists("background.mp4"):
    video = VideoFileClip("background.mp4").subclip(0, duration).resize((1080, 1920))
else:
    make_gradient_bg(BG_IMAGE)
    video = ImageClip(BG_IMAGE).set_duration(duration)

# 3. Musiqa + ovoz
if os.path.exists("music.mp3"):
    music_clip = AudioFileClip("music.mp3").subclip(0, duration).volumex(0.15)
else:
    make_ambient_music(duration, MUSIC_FILE)
    music_clip = AudioFileClip(MUSIC_FILE).subclip(0, duration).volumex(0.18)

final_audio = CompositeAudioClip([voice_clip, music_clip])
video = video.set_audio(final_audio)
video.write_videofile(OUTPUT_VIDEO, fps=24, codec="libx264", audio_codec="aac")

# 4. YouTube'ga yuklash
creds = Credentials(
    token=None,
    refresh_token=os.environ["YT_REFRESH_TOKEN"],
    client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"],
    token_uri="https://oauth2.googleapis.com/token",
)

youtube = build("youtube", "v3", credentials=creds)

body = {
    "snippet": {
        "title": item["title"],
        "description": item["description"],
        "tags": ["motivatsiya", "shorts", "foydali", "uzbek"],
        "categoryId": "22",
    },
    "status": {
        "privacyStatus": "public",
        "selfDeclaredMadeForKids": False,
    },
}

media = MediaFileUpload(OUTPUT_VIDEO, chunksize=-1, resumable=True)
request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
response = request.execute()
print("Yuklandi! Video ID:", response["id"])
