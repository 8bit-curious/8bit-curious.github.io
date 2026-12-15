#!/usr/bin/env python3
"""8BIT CURIOUS reel cover maker.

python3 cover.py VIDEO T "엔진의 원리" "HOW AN ENGINE WORKS" out.jpg [--text-top Y]

Takes a frame at T seconds, blanks the small title text at the top of the
frame, dims the picture and puts a big pixel title in the middle, sized to
read inside the Instagram profile grid (center 3:4 crop, y 240..1680).
"""
import argparse, os, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.environ.get("FONTS", os.path.join(HERE, "fonts"))
BG = (10, 16, 37)
GOLD = (255, 200, 40)
INK = (12, 10, 30)


def frame(video, t):
    fd, p = tempfile.mkstemp(suffix=".png"); os.close(fd)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", video,
                    "-frames:v", "1", p], check=True)
    im = Image.open(p).convert("RGB"); os.remove(p)
    return im.resize((1080, 1920), Image.NEAREST) if im.size != (1080, 1920) else im


def pixel_text(text, font_file, px, scale, color, outline=1):
    """Draw text at the font's native pixel size, then blow it up with nearest
    neighbour so the dots stay crisp. outline is in native pixels."""
    f = ImageFont.truetype(os.path.join(FONTS, font_file), px)
    l, t, r, b = f.getbbox(text)
    w, h = r - l + 2 * outline + 2, b - t + 2 * outline + 3
    a = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(a)
    ox, oy = outline + 1 - l, outline + 1 - t
    # hard drop shadow one pixel down-right, then outline ring, then fill
    for dx in range(-outline, outline + 2):
        for dy in range(-outline, outline + 2):
            d.text((ox + dx, oy + dy), text, font=f, fill=INK + (255,))
    d.text((ox, oy), text, font=f, fill=color + (255,))
    return a.resize((w * scale, h * scale), Image.NEAREST)


def fit_scale(text, font_file, px, max_w, max_scale):
    f = ImageFont.truetype(os.path.join(FONTS, font_file), px)
    l, _, r, _ = f.getbbox(text)
    return max(1, min(max_scale, max_w // (r - l + 4)))


def make(video, t, title, en, out, text_top=0, text_bottom=600, mid=960, stage_bottom=1480, zoom=1.4, shift=0, title_mid=None):
    im = frame(video, t)
    d = ImageDraw.Draw(im)
    # keep only the machine stage (below the video's own text), zoom it up
    stage = im.crop((0, text_bottom, 1080, stage_bottom))
    stage = stage.resize((int(stage.width * zoom), int(stage.height * zoom)), Image.NEAREST)
    im = Image.new("RGB", (1080, 1920), BG)
    im.paste(stage, ((1080 - stage.width) // 2, mid - stage.height // 2 + shift))
    # dim + slight darken so the title pops but the machine still reads
    shade = Image.new("RGB", im.size, BG)
    im = Image.blend(im, shade, 0.30)
    # title band behind the text
    # long question titles wrap onto two lines (split at the space nearest the middle, or at "\n")
    lines = title.split("\n") if "\n" in title else [title]
    if len(lines) == 1 and len(title) > 13 and " " in title:
        sp = [i for i, ch in enumerate(title) if ch == " "]; cut = min(sp, key=lambda i: abs(i - len(title) / 2))
        lines = [title[:cut], title[cut + 1:]]
    s1 = min(fit_scale(ln, "Galmuri11-Bold.ttf", 12, 1000, 16) for ln in lines)
    parts = [pixel_text(ln, "Galmuri11-Bold.ttf", 12, s1, GOLD if i == len(lines) - 1 else (255, 255, 255)) for i, ln in enumerate(lines)]
    big = Image.new("RGBA", (max(p_.width for p_ in parts), sum(p_.height for p_ in parts) + 12 * (len(parts) - 1)), (0, 0, 0, 0))
    yy_ = 0
    for p_ in parts: big.paste(p_, ((big.width - p_.width) // 2, yy_), p_); yy_ += p_.height + 12
    s2 = fit_scale(en, "Galmuri9.ttf", 10, 900, 5)
    small = pixel_text(en, "Galmuri9.ttf", 10, s2, (235, 240, 255))
    gap = 28
    total = big.height + gap + small.height
    y0 = (title_mid or mid) - total // 2
    band = Image.new("RGBA", (1080, total + 120), BG + (190,))
    im.paste(band, (0, y0 - 60), band)
    d = ImageDraw.Draw(im)
    for yy in (y0 - 60, y0 + total + 56):  # pixel rule lines top/bottom of the band
        d.rectangle((60, yy, 1020, yy + 5), fill=GOLD)
    im.paste(big, ((1080 - big.width) // 2, y0), big)
    im.paste(small, ((1080 - small.width) // 2, y0 + big.height + gap), small)
    im.save(out, quality=92)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("t", type=float)
    ap.add_argument("title"); ap.add_argument("en"); ap.add_argument("out")
    ap.add_argument("--text-top", type=int, default=0)
    ap.add_argument("--text-bottom", type=int, default=600)
    ap.add_argument("--stage-bottom", type=int, default=1480)
    ap.add_argument("--zoom", type=float, default=1.4)
    ap.add_argument("--shift", type=int, default=0)
    ap.add_argument("--title-mid", type=int, default=None)
    ap.add_argument("--mid", type=int, default=960)
    a = ap.parse_args()
    make(a.video, a.t, a.title, a.en, a.out, a.text_top, a.text_bottom, a.mid, a.stage_bottom, a.zoom, a.shift, a.title_mid)
