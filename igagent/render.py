"""Render a script into a 1080x1920 Reel (H.264 + AAC, 30 fps) with Pillow and ffmpeg.

One slide per line (hook, 5 beats, call to action). Each slide has a slow
zoom so the Reel doesn't look like a static slideshow. Optional background
music (--music file.mp3) is mixed in at low volume; otherwise a silent
audio track is added, because some players reject video-only Reels.
"""
from __future__ import annotations

import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
PALETTES = [((24, 24, 48), (120, 40, 160)), ((10, 50, 60), (20, 140, 120)), ((60, 20, 20), (200, 90, 40))]
FONT_PATHS = ["/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf",
              "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]


def _font(size: int) -> ImageFont.ImageFont:
    for p in FONT_PATHS:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def slide(text: str, kind: str, idx: int, total: int, palette) -> Image.Image:
    c1, c2 = palette
    img = Image.new("RGB", (W, H), c1)
    d = ImageDraw.Draw(img)
    for y in range(H):  # vertical gradient
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(c1, c2)))
    size = 96 if kind == "hook" else 78
    f = _font(size)
    lines = textwrap.wrap(text, width=16 if kind == "hook" else 20)
    y = H // 2 - len(lines) * (size + 20) // 2
    for line in lines:
        w = d.textlength(line, font=f)
        d.text(((W - w) / 2, y), line, font=f, fill="white", stroke_width=5, stroke_fill="black")
        y += size + 20
    # progress bar keeps people watching to the end
    d.rectangle([80, H - 220, 80 + (W - 160) * (idx + 1) / total, H - 205], fill="white")
    return img


def render(script: dict, out_dir: Path, seconds_per_slide: float = 3.5, music: str | None = None, palette_idx: int = 0) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    texts = [("hook", script["hook"])] + [("beat", b) for b in script["beats"]] + [("cta", script.get("cta", ""))]
    texts = [(k, t) for k, t in texts if t]
    pal = PALETTES[palette_idx % len(PALETTES)]
    clips = []
    frames = int(seconds_per_slide * 30)
    for i, (kind, text) in enumerate(texts):
        png = out_dir / f"s{i:02d}.png"
        slide(text, kind, i, len(texts), pal).save(png)
        clip = out_dir / f"s{i:02d}.mp4"
        # slow zoom-in: zoompan on an upscaled still
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(png),
            "-vf", f"scale=2160:3840,zoompan=z='min(zoom+0.0008,1.08)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps=30",
            "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(clip)], check=True)
        clips.append(clip)
    lst = out_dir / "clips.txt"
    lst.write_text("".join(f"file '{c.name}'\n" for c in clips))
    silent = out_dir / "video_only.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(silent)], check=True)
    reel = out_dir / "reel.mp4"
    audio = ["-i", music, "-filter_complex", "[1:a]volume=0.25[a]", "-map", "0:v", "-map", "[a]"] if music else \
        ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v", "-map", "1:a"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), *audio, "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(reel)], check=True)
    for p in clips + [silent, lst]:
        p.unlink(missing_ok=True)
    return reel
