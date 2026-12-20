#!/usr/bin/env python3
"""8BIT CURIOUS YouTube Shorts uploader.

Uploads reels that are already published on Instagram (posted.json) and not yet
on YouTube (yt_posted.json), oldest first, at most YT_MAX per run.
So only episodes that passed review (검수) and went out on Instagram reach YouTube.

Secrets (GitHub repository secrets, never in this file):
  YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
Optional env:
  DRY_RUN=true    check token + show what would be uploaded, upload nothing
  ONLY_NO=12      upload only this episode number (must be in posted.json unless DRY_RUN)
  YT_MAX=2        uploads per run (default 2, so a backlog catches up quickly)
  YT_PRIVACY      public (default) / unlisted / private
"""
import datetime, json, os, re, sys, urllib.error, urllib.parse, urllib.request, uuid

KST = datetime.timezone(datetime.timedelta(hours=9))
SITE = "https://8bit-curious.github.io"
CID = os.environ.get("YT_CLIENT_ID", "")
CSECRET = os.environ.get("YT_CLIENT_SECRET", "")
RTOKEN = os.environ.get("YT_REFRESH_TOKEN", "")
DRY = os.environ.get("DRY_RUN", "false").lower() == "true"
ONLY = os.environ.get("ONLY_NO", "").strip()
MAX = int(os.environ.get("YT_MAX", "2") or 2)
PRIVACY = os.environ.get("YT_PRIVACY", "public") or "public"
SECRETS = [s for s in (CSECRET, RTOKEN) if s]


def scrub(text):
    for s in SECRETS:
        text = text.replace(s, "***")
    return text


def http(req, timeout=120):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return r, (json.loads(body) if body else {})
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} on {req.get_method()} {req.full_url.split('?')[0]}: "
                 f"{scrub(e.read().decode('utf-8', 'replace'))}")


def access_token():
    if not (CID and CSECRET and RTOKEN):
        sys.exit("YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN secrets are missing.")
    data = urllib.parse.urlencode({"client_id": CID, "client_secret": CSECRET,
                                   "refresh_token": RTOKEN, "grant_type": "refresh_token"}).encode()
    _, j = http(urllib.request.Request("https://oauth2.googleapis.com/token", data=data, method="POST"))
    SECRETS.append(j["access_token"])
    return j["access_token"]


def api(tok, method, url, body=None, headers=None):
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Authorization", f"Bearer {tok}")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    return http(req, timeout=600)


# ---------- text ----------
INSTA_LINES = ("프로필 링크", "link in bio")


def clean(s):
    return s.replace("<", "‹").replace(">", "›")  # YouTube rejects < and > in titles/descriptions


def english_heading(text):
    """Our captions have an all-caps English heading line (e.g. 'HOW A 4-STROKE ENGINE WORKS ⚙️')."""
    for l in text.splitlines():
        a = re.sub(r"[^\x00-\x7f]+", "", l).strip()
        letters = [c for c in a if c.isalpha()]
        if len(letters) >= 8 and all(c.isupper() for c in letters):
            return a
    return ""


def first_sentence(text, limit):
    s = text.strip().splitlines()[0] if text.strip() else ""
    m = re.match(r"(.+?[.?!])(\s|$)", s)
    s = m.group(1) if m else s
    return s if len(s) <= limit else s[:limit - 1].rstrip() + "…"


def make_title(item, caption):
    if item.get("yt_title"):
        t = item["yt_title"]
    else:
        tail = f" | {item['title']} #Shorts"
        t = first_sentence(caption, 100 - len(tail)) + tail
    return clean(t)[:100]


def make_description(caption):
    body = []
    for l in caption.splitlines():
        if any(k in l for k in INSTA_LINES):
            continue
        body.append(l)
    body = "\n".join(body).strip()
    head = (f"🔎 세상의 모든 잡학 지식 검색 👉 {SITE}\n"
            f"🔎 Search every curious fact 👉 {SITE}\n"
            "📮 찾는 지식이 없으면 사이트에서 신청해 주세요. 신청한 궁금증은 영상으로 만들어 드려요!\n")
    desc = head + "\n" + body
    if "#Shorts" not in desc and "#shorts" not in desc:
        desc += " #Shorts"
    desc = clean(desc)
    while len(desc.encode("utf-8")) > 4900:
        desc = desc[:-50]
    return desc


def tags_from(caption):
    tags = re.findall(r"#([^\s#]+)", caption)
    out, total = [], 0
    for t in ["8비트잡학사전", "8BIT CURIOUS", "Shorts"] + tags:
        if t not in out and total + len(t) + 3 < 480:
            out.append(t)
            total += len(t) + 3
    return out


def en_title(caption, item):
    head = english_heading(caption).title()
    return clean(f"{head} #Shorts")[:100] if head else None


# ---------- upload ----------
def video_path(item):
    url = item["video_url"]
    if url.startswith(SITE + "/"):
        p = urllib.parse.unquote(url[len(SITE) + 1:])
        if os.path.exists(p):
            return p
    p = f"/tmp/yt_{uuid.uuid4().hex}.mp4"
    with urllib.request.urlopen(url, timeout=300) as r, open(p, "wb") as f:
        f.write(r.read())
    return p


def upload(tok, item, meta, path):
    size = os.path.getsize(path)
    q = urllib.parse.urlencode({"uploadType": "resumable", "part": "snippet,status,localizations"})
    r, _ = api(tok, "POST", f"https://www.googleapis.com/upload/youtube/v3/videos?{q}",
               json.dumps(meta).encode(), {"Content-Type": "application/json; charset=UTF-8",
                                            "X-Upload-Content-Type": "video/mp4",
                                            "X-Upload-Content-Length": str(size)})
    loc = r.headers["Location"]
    with open(path, "rb") as f:
        data = f.read()
    _, j = api(tok, "PUT", loc, data, {"Content-Type": "video/mp4", "Content-Length": str(size)})
    return j["id"]


def set_thumbnail(tok, vid, no):
    """Attach covers/epNNN.jpg as the custom thumbnail if it exists. Never fails the run."""
    path = f"covers/ep{int(no):03d}.jpg"
    if not os.path.exists(path):
        print("  thumbnail: no", path)
        return False
    req = urllib.request.Request(
        f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}",
        data=open(path, "rb").read(), method="POST")
    req.add_header("Authorization", f"Bearer {tok}")
    req.add_header("Content-Type", "image/jpeg")
    try:
        with urllib.request.urlopen(req, timeout=120):
            print("  thumbnail set:", path)
            return True
    except urllib.error.HTTPError as e:
        print(f"  thumbnail failed (upload kept): HTTP {e.code} {scrub(e.read().decode('utf-8', 'replace'))[:300]}")
    except Exception as e:
        print("  thumbnail failed (upload kept):", e)


def main():
    queue = json.load(open("queue.json", encoding="utf-8"))
    posted = json.load(open("posted.json", encoding="utf-8")) if os.path.exists("posted.json") else {}
    yt = json.load(open("yt_posted.json", encoding="utf-8")) if os.path.exists("yt_posted.json") else {}
    byno = {str(q["no"]): q for q in queue}

    if ONLY:
        if ONLY in yt:
            print(f"#{ONLY} is already on YouTube: {yt[ONLY]['url']}")
            return
        if ONLY not in posted and not DRY:
            sys.exit(f"#{ONLY} is not published on Instagram yet (only reviewed + published reels go to YouTube).")
        todo = [ONLY] if ONLY in byno else []
    else:
        order = sorted(posted, key=lambda n: posted[n].get("published_at") or posted[n].get("date") or "")
        todo = [n for n in order if n not in yt and n in byno]
    todo = todo[:MAX]
    backfill = [n for n, v in yt.items() if not v.get("thumb")
                and os.path.exists(f"covers/ep{int(n):03d}.jpg")][:10]
    if not todo and not backfill:
        print("Nothing new for YouTube.")
        return

    tok = access_token()
    _, ch = api(tok, "GET", "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true")
    names = [c["snippet"]["title"] for c in ch.get("items", [])]
    print("Channel:", names or "(no channel on this Google account)")
    if not names:
        sys.exit("This Google account has no YouTube channel. Create the channel first, then redo the token.")

    for no in todo:
        item = byno[no]
        caption = open(item["caption_file"], encoding="utf-8").read().strip()
        title = make_title(item, caption)
        meta = {
            "snippet": {"title": title, "description": make_description(caption),
                        "tags": tags_from(caption), "categoryId": "27",
                        "defaultLanguage": "ko"},
            "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False,
                       "embeddable": True},
        }
        et = en_title(caption, item)
        if et:
            meta["localizations"] = {"en": {"title": et, "description": meta["snippet"]["description"]}}
        print(f"\n#{no} {item['title']}\n  title: {title}\n  en: {et}\n  video: {item['video_url']}")
        if DRY:
            print("  (dry run, not uploaded)\n" + "\n".join("  | " + l for l in meta["snippet"]["description"].splitlines()[:6]))
            continue
        path = video_path(item)
        vid = upload(tok, item, meta, path)
        url = f"https://youtube.com/shorts/{vid}"
        yt[no] = {"title": item["title"], "id": vid, "url": url,
                  "uploaded_at": datetime.datetime.now(KST).isoformat(timespec="seconds")}
        json.dump(yt, open("yt_posted.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("  Uploaded:", url)
        if set_thumbnail(tok, vid, no):
            yt[no]["thumb"] = True
        json.dump(yt, open("yt_posted.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # covers that arrived after the video was uploaded
    if not DRY:
        for n in backfill:
            print(f"\n#{n} thumbnail backfill ({yt[n]['url']})")
            if set_thumbnail(tok, yt[n]["id"], n):
                yt[n]["thumb"] = True
                json.dump(yt, open("yt_posted.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
