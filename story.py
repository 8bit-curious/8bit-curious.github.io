#!/usr/bin/env python3
"""Post the reel that publish.py just published to the Instagram Story too.

Best effort: whatever happens here, the reel is already up and posted.json is
already written, so this script never fails the workflow (always exits 0).

Instagram Story videos must be 3 to 60 seconds. Our reels are about 61.4 s, so
the video is sped up slightly (about 4 %, pitch kept) with ffmpeg to fit, then
sent with a resumable upload (rupload.facebook.com). If the video story fails,
the reel's cover image is posted as an image story instead.

Usage: STORY_NO=<reel number> python3 story.py
Result goes into posted.json[no]["story"].
"""
import datetime, json, os, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request

API_VER = "v23.0"
API = os.environ.get("IG_API", f"https://graph.facebook.com/{API_VER}")
RUPLOAD = f"https://rupload.facebook.com/ig-api-upload/{API_VER}"
IG_USER_ID = os.environ.get("IG_USER_ID", "17841438948005940")
TOKEN = os.environ.get("IG_TOKEN", "")
NO = os.environ.get("STORY_NO", "").strip()
SITE = "https://8bit-curious.github.io"
MAX_SEC = 59.0
KST = datetime.timezone(datetime.timedelta(hours=9))


class Fail(Exception):
    pass


def call(method, path, params=None, base=API):
    params = dict(params or {})
    url = f"{base}/{path}"
    data = None
    if method == "GET":
        if params:
            url += "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {TOKEN}")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        if TOKEN:
            body = body.replace(TOKEN, "***")
        raise Fail(f"API error {e.code} on {method} {path}: {body}")
    except urllib.error.URLError as e:
        raise Fail(f"Network error on {method} {path}: {e}")


def wait_and_publish(cid, tries=16, every=20):
    for _ in range(tries):
        time.sleep(every)
        st = call("GET", cid, {"fields": "status_code,status"})
        print("story status:", st.get("status_code"))
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise Fail(f"Story container failed: {st}")
    else:
        raise Fail("Timed out waiting for the story video to process.")
    return call("POST", f"{IG_USER_ID}/media_publish", {"creation_id": cid})["id"]


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def fit_video(src, dst):
    """Speed the video up just enough to be under MAX_SEC (keeps the ending)."""
    d = duration(src)
    if d <= MAX_SEC:
        return src, d
    f = d / MAX_SEC
    print(f"Video is {d:.2f}s, speeding up x{f:.4f} for the story")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src,
                    "-filter:v", f"setpts=PTS/{f:.6f}", "-filter:a", f"atempo={f:.6f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", dst], check=True)
    return dst, duration(dst)


def hosted_story(item):
    """Pre-made card version (tools/story/make_story.py, story-prep.yml) served by Pages."""
    url = f"{SITE}/videos/stories/ep{int(item['no']):03d}.mp4"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
            if r.status != 200:
                raise Fail(f"Story card not on Pages yet: {r.status}")
    except urllib.error.URLError as e:
        raise Fail(f"Story card not on Pages yet: {e}")
    cid = call("POST", f"{IG_USER_ID}/media", {"media_type": "STORIES", "video_url": url})["id"]
    return wait_and_publish(cid)


def video_story(item):
    tmp = tempfile.mkdtemp()
    src = os.path.join(tmp, "reel.mp4")
    with urllib.request.urlopen(item["video_url"], timeout=120) as r, open(src, "wb") as f:
        f.write(r.read())
    path, d = fit_video(src, os.path.join(tmp, "story.mp4"))
    print(f"Story video {d:.2f}s, {os.path.getsize(path)} bytes")
    cid = call("POST", f"{IG_USER_ID}/media", {"media_type": "STORIES", "upload_type": "resumable"})["id"]
    size = os.path.getsize(path)
    req = urllib.request.Request(f"{RUPLOAD}/{cid}", data=open(path, "rb").read(), method="POST")
    req.add_header("Authorization", f"OAuth {TOKEN}")
    req.add_header("offset", "0")
    req.add_header("file_size", str(size))
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            print("upload:", r.read().decode("utf-8", "replace")[:200])
    except urllib.error.HTTPError as e:
        raise Fail(f"Upload error {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")
    return wait_and_publish(cid)


def image_story(item):
    url = item.get("cover_url") or f"{SITE}/covers/ep{int(item['no']):03d}.jpg"
    with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
        if r.status != 200:
            raise Fail(f"Cover not reachable: {r.status}")
    cid = call("POST", f"{IG_USER_ID}/media", {"media_type": "STORIES", "image_url": url})["id"]
    return wait_and_publish(cid, tries=10, every=6)


def main():
    if not NO or not TOKEN:
        print("No reel number or token; nothing to do.")
        return
    queue = {str(q["no"]): q for q in json.load(open("queue.json", encoding="utf-8"))}
    item = queue.get(NO)
    if not item:
        print(f"#{NO} not in queue; skipping story.")
        return
    result = {"at": datetime.datetime.now(KST).isoformat(timespec="seconds")}
    try:
        result.update(id=hosted_story(item), kind="card")
    except Exception as e:
        print(f"Card story failed: {e}\nTrying a direct video upload.")
        result["card_error"] = str(e)[:300]
    if "id" not in result:
        try:
            result.update(id=video_story(item), kind="video")
        except Exception as e:
            print(f"Video story failed: {e}\nTrying the cover image as a story.")
            result["video_error"] = str(e)[:300]
    if "id" not in result:
        try:
            result.update(id=image_story(item), kind="image")
        except Exception as e2:
            print(f"Image story failed too: {e2}")
            result["error"] = str(e2)[:300]
    print("Story result:", result)
    posted = json.load(open("posted.json", encoding="utf-8"))
    if NO in posted:
        posted[NO]["story"] = result
        json.dump(posted, open("posted.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never fail the workflow because of a story
        print(f"Story step error (reel is fine): {e}")
    sys.exit(0)
