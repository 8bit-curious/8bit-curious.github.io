#!/usr/bin/env python3
"""8BIT CURIOUS reel publisher. One run publishes at most one reel.

Reads queue.json, skips anything already in posted.json, and publishes the
first item that is approved and whose date (KST) is today or earlier.
The access token comes from the IG_TOKEN environment variable only.
"""
import datetime, json, os, sys, time, urllib.error, urllib.parse, urllib.request

API = os.environ.get("IG_API", "https://graph.facebook.com/v23.0")
IG_USER_ID = os.environ.get("IG_USER_ID", "17841438948005940")
TOKEN = os.environ.get("IG_TOKEN", "")
DRY = os.environ.get("DRY_RUN", "false").lower() == "true"
ONLY = os.environ.get("ONLY_NO", "").strip()
KST = datetime.timezone(datetime.timedelta(hours=9))


def call(method, path, params=None):
    params = dict(params or {})
    url = f"{API}/{path}"
    data = None
    if method == "GET":
        if params:
            url += "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode()
    # Meta sometimes answers 5xx "unknown error" for a moment. Retry those, but
    # never retry media_publish: a retry there could post the same reel twice.
    tries = 1 if path.endswith("media_publish") else 4
    for attempt in range(1, tries + 1):
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", f"Bearer {TOKEN}")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if TOKEN:
                body = body.replace(TOKEN, "***")
            if e.code >= 500 and attempt < tries:
                wait = 60 * attempt
                print(f"API error {e.code} on {method} {path} (try {attempt}/{tries}), retrying in {wait}s: {body}")
                time.sleep(wait)
                continue
            sys.exit(f"API error {e.code} on {method} {path}: {body}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < tries:
                print(f"Network error on {method} {path} (try {attempt}/{tries}): {e}; retrying")
                time.sleep(60 * attempt)
                continue
            sys.exit(f"Network error on {method} {path}: {e}")


SITE = "https://8bit-curious.github.io"


def cover_url(item):
    """Cover image for the reel: queue item's cover_url, else covers/epNNN.jpg if
    that file is in the repo (served by GitHub Pages). None means no cover."""
    if item.get("cover_url"):
        return item["cover_url"]
    path = f"covers/ep{int(item['no']):03d}.jpg"
    if not os.path.exists(path):
        return None
    url = f"{SITE}/{path}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
            if r.status == 200:
                return url
    except Exception as e:
        print(f"Cover not reachable yet ({e}); publishing without a cover.")
    return None


def main():
    queue = json.load(open("queue.json", encoding="utf-8"))
    posted = json.load(open("posted.json", encoding="utf-8")) if os.path.exists("posted.json") else {}
    today = datetime.datetime.now(KST).date().isoformat()
    item = None
    for q in queue:
        no = str(q["no"])
        if no in posted:
            continue
        if ONLY and no != ONLY:
            continue
        if not q.get("approved") and not DRY:
            continue  # a dry run also checks items that are not approved yet
        if q.get("date") and q["date"] > today:
            continue
        item = q
        break
    if not item:
        print("Nothing to publish.")
        return
    caption = open(item["caption_file"], encoding="utf-8").read().strip()
    print(f"Next: #{item['no']} {item['title']} -> {item['video_url']}")
    try:
        head = urllib.request.Request(item["video_url"], method="HEAD")
        with urllib.request.urlopen(head, timeout=30) as r:
            print("Video URL OK:", r.status, r.headers.get("Content-Type"), r.headers.get("Content-Length"))
    except Exception as e:
        sys.exit(f"Video URL is not reachable yet: {e}")
    cover = cover_url(item)
    print("Cover:", cover or "none (Instagram picks a frame)")
    if DRY:
        me = call("GET", IG_USER_ID, {"fields": "username"})
        print(f"Dry run OK. Token works for @{me.get('username')}. Caption length {len(caption)}.")
        return
    if not TOKEN:
        sys.exit("IG_TOKEN secret is missing.")
    params = {"media_type": "REELS", "video_url": item["video_url"],
              "caption": caption, "share_to_feed": "true"}
    cover = cover_url(item)
    if cover:
        params["cover_url"] = cover
    box = call("POST", f"{IG_USER_ID}/media", params)
    cid = box["id"]
    for _ in range(20):
        time.sleep(30)
        st = call("GET", cid, {"fields": "status_code,status"})
        print("status:", st.get("status_code"))
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            sys.exit(f"Container failed: {st}")
    else:
        sys.exit("Timed out waiting for the video to process.")
    media = call("POST", f"{IG_USER_ID}/media_publish", {"creation_id": cid})
    link = call("GET", media["id"], {"fields": "permalink"}).get("permalink", "")
    posted[str(item["no"])] = {"title": item["title"], "permalink": link, "date": today,
                               "published_at": datetime.datetime.now(KST).isoformat(timespec="seconds")}
    json.dump(posted, open("posted.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("Published:", link)
    if os.environ.get("GITHUB_OUTPUT"):  # story.py posts the same reel to the Story next
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"published_no={item['no']}\n")


if __name__ == "__main__":
    main()
