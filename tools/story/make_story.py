#!/usr/bin/env python3
"""Make the Story version of a reel: the reel plays as a rounded card (80 %,
like the app's "share reel to story" card) over a blurred copy of itself, with
the account name and length on top. Sped up slightly to fit the 60 s story limit.

Usage: python3 tools/story/make_story.py <no> [<no> ...]
Reads videos/<file> from queue.json's video_url (downloads it from Pages if the
file is not in the checkout) and writes videos/stories/epNNN.mp4.
"""
import json, os, subprocess, sys, tempfile, urllib.request
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920
SCALE = 0.80
VW, VH = int(W * SCALE) // 2 * 2, int(H * SCALE) // 2 * 2
VX, VY = (W - VW) // 2 // 2 * 2, (H - VH) // 2 // 2 * 2
RADIUS = 36
MAX_SEC = 59.0
LABEL_FONT = next((f for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",) if os.path.exists(f)),
                  os.path.join(HERE, "..", "cover", "fonts", "Galmuri11-Bold.ttf"))


def overlay(path, secs):
    """Card label (account name, length) drawn on top of the video."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(LABEL_FONT, 38)
    s = round(secs)
    for text, x, anchor in (("8bit_curious", VX + 40, "la"), (f"{s // 60}:{s % 60:02d}", VX + VW - 40, "ra")):
        d.text((x + 2, VY + 38 + 2), text, font=f, fill=(0, 0, 0, 170), anchor=anchor)
        d.text((x, VY + 38), text, font=f, fill=(255, 255, 255, 255), anchor=anchor)
    im.save(path)


def mask(path):
    """Rounded-corner alpha mask for the card."""
    m = Image.new("L", (VW, VH), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, VW - 1, VH - 1], radius=RADIUS, fill=255)
    m.save(path)


def duration(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                         capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def make(no, queue):
    item = queue[str(no)]
    rel = "videos/" + item["video_url"].rsplit("/videos/", 1)[1]
    tmp = tempfile.mkdtemp()
    src = rel
    if not os.path.exists(src) or os.path.getsize(src) < 10000:
        src = os.path.join(tmp, "reel.mp4")
        with urllib.request.urlopen(item["video_url"], timeout=180) as r, open(src, "wb") as f:
            f.write(r.read())
    d = duration(src)
    ov, mk = os.path.join(tmp, "ov.png"), os.path.join(tmp, "mask.png")
    overlay(ov, d)
    mask(mk)
    k = max(1.0, d / MAX_SEC)
    os.makedirs("videos/stories", exist_ok=True)
    dst = f"videos/stories/ep{int(no):03d}.mp4"
    fc = (f"[0:v]setpts=PTS/{k:.6f},split[a][b];"
          f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=40:3,"
          f"eq=brightness=-0.15:saturation=0.8[bg];"
          f"[b]scale={VW}:{VH},format=rgba[fv];[2:v]format=gray[ma];[fv][ma]alphamerge[fg];"
          f"[bg][fg]overlay={VX}:{VY}[m];[m][1:v]overlay=0:0,format=yuv420p[v];"
          f"[0:a]atempo={k:.6f}[a2]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-i", ov, "-i", mk, "-filter_complex", fc,
                    "-map", "[v]", "-map", "[a2]", "-r", "30", "-c:v", "libx264", "-profile:v", "high",
                    "-preset", "medium", "-crf", "21", "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
                    "-movflags", "+faststart", dst], check=True)
    print(dst, f"{duration(dst):.2f}s", os.path.getsize(dst))


if __name__ == "__main__":
    q = {str(x["no"]): x for x in json.load(open("queue.json", encoding="utf-8"))}
    for n in sys.argv[1:]:
        make(n, q)
