#!/usr/bin/env python3
"""8BIT CURIOUS reel publisher. One run publishes at most one reel.

Reads queue.json, skips anything already in posted.json, and publishes the
first item that is approved and whose date (KST) is today or earlier.
The access token comes from the IG_TOKEN environment variable only.
"""
import csv, datetime, io, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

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
CAPTION_MAX = 2200  # Instagram caption limit

# 모든 본문에 붙는 안내 문구(2026-12-20 사용자 요청). 캡션 파일의 예전 "프로필 링크" 줄은 이걸로 바뀐다.
# "프로필 링크"·"link in bio"가 들어 있어 youtube.py 설명에서는 빠지고, 유튜브엔 사이트 주소 안내가 대신 붙는다.
CTA = ("🔎 궁금한 지식이 생기면 프로필 링크의 잡학사전에서 검색해 보세요. "
       "찾는 내용이 없으면 사이트에서 신청해 주세요. 신청한 궁금증부터 먼저 만들어 드려요!\n"
       "🔎 Search any curious fact, or request a new one 👉 link in bio")
OLD_CTA_KEYS = ("프로필 링크", "link in bio")


def build_caption(raw, limit=CAPTION_MAX):
    """Swap the old link-in-bio lines for CTA (or put CTA before the hashtags) and keep it under 2200 chars."""
    lines = raw.strip().splitlines()
    out, placed = [], False
    for l in lines:
        if any(k in l for k in OLD_CTA_KEYS):
            if not placed:
                out.append(CTA)
                placed = True
            continue
        out.append(l)
    if not placed:
        i = next((j for j in range(len(out) - 1, -1, -1) if out[j].lstrip().startswith("#")), len(out))
        out[i:i] = [CTA, ""] if i < len(out) else ["", CTA]
    cap = "\n".join(out).strip()
    # 너무 길면 덜 중요한 줄부터 뺀다: 출처 줄 → "코드로 만들었어요" 줄 → 영어 문단 끝 문장
    for key in ("Sources:", "코드로 만들었어요"):
        if len(cap) > limit:
            cap = "\n".join(l for l in cap.splitlines() if key not in l)
    while len(cap) > limit:
        ls = cap.splitlines()
        eng = [j for j, l in enumerate(ls) if len(l) > 80 and l.isascii()]
        if not eng or ". " not in ls[eng[-1]]:
            bul = [j for j, l in enumerate(ls) if l.lstrip().startswith("•")]
            if not bul:  # 마지막 수단: 해시태그를 뒤에서부터 덜어 낸다
                cap = cap[:limit].rsplit(" ", 1)[0]
                break
            del ls[bul[-1]]  # 출처 목록(•) 줄을 끝에서부터 뺀다
            cap = "\n".join(ls)
            continue
        ls[eng[-1]] = ls[eng[-1]].rsplit(". ", 1)[0] + "."
        cap = "\n".join(ls)
    return cap


def slot_open(period, today):
    """'광고주·기간' 칸: '암웨이 2026-12-20~2027-01-31', '~2027-01-31', 날짜 하나(=종료일), 비면 늘 켜짐. 사이트 slotOpen 과 같은 규칙."""
    iso = lambda x: (lambda m: f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}" if m else "")(re.search(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})", x or ""))
    p = (period or "").strip()
    start, end = (iso(x) for x in p.split("~", 1)) if "~" in p else ("", iso(p))
    if "~" in p and not start and not end:
        return False
    return (not start or start <= today) and (not end or today <= end)


def slot_line(no, today, cfg_path="site/config.json"):
    """편별 제품 구좌의 '본문 첫 줄'. 검수 탭에서 '구좌 여부'를 체크한 편만 모이는 시트 공개 탭(slot_* 열)을 읽어,
    사이트에 그 편 관련 제품 버튼이 보일 때만 돌려준다. 인스타 본문엔 링크를 넣지 않는다: 주소가 든 줄은 버린다."""
    try:
        url = json.load(open(cfg_path, encoding="utf-8")).get("req_csv", "")
        if not url.startswith("https://docs.google.com/spreadsheets/d/e/"):
            return ""
        with urllib.request.urlopen(url, timeout=30) as r:
            rows = list(csv.reader(io.StringIO(r.read().decode("utf-8"))))
    except Exception as e:
        print("구좌 목록을 못 읽어 본문 첫 줄 없이 올려요:", e)
        return ""
    if not rows:
        return ""
    head = [h.strip() for h in rows[0]]
    col = lambda k: head.index("slot_" + k) if "slot_" + k in head else None
    ni, ui, pi, wi, ki, fi, di = (col(k) for k in ("no", "url", "pn", "pw", "kind", "first", "period"))
    if None in (ni, ui, fi):
        return ""
    for r in rows[1:]:
        cell = lambda i: (r[i].strip() if i is not None and i < len(r) else "")
        if cell(ni) != str(no):
            continue
        line = " ".join(cell(fi).split())[:150]
        if not line or not cell(ui).startswith("https://") or not slot_open(cell(di), today):
            return ""
        if "건강기능식품" in cell(ki) and not (cell(pi) and cell(wi)):
            return ""
        if re.search(r"https?://|www\.|\.com|\.kr", line, re.I):
            print("본문 첫 줄에 주소가 있어 넣지 않았어요:", line)
            return ""
        return line
    return ""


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
    raw = open(item["caption_file"], encoding="utf-8").read()
    first = slot_line(item["no"], today)
    if first:  # 편별 제품 구좌(시트 '본문 첫 줄'): 본문 맨 위 한 줄, 기간이 끝나면 저절로 빠짐
        caption = first + "\n\n" + build_caption(raw, CAPTION_MAX - len(first) - 2)
        print("Slot first line:", first)
    else:
        caption = build_caption(raw)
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
        print("--- caption ---\n" + caption + "\n---------------")
        try:  # 자동 댓글(comment.py)에 필요한 권한이 있는지 확인
            perms = call("GET", "me/permissions").get("data", [])
            ok = {p["permission"] for p in perms if p.get("status") == "granted"}
            print("instagram_manage_comments:", "granted" if "instagram_manage_comments" in ok else "MISSING", sorted(ok))
        except SystemExit as e:
            print("Could not read permissions:", e)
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
    posted[str(item["no"])] = {"title": item["title"], "permalink": link, "date": today, "media_id": media["id"],
                               "published_at": datetime.datetime.now(KST).isoformat(timespec="seconds")}
    json.dump(posted, open("posted.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("Published:", link)
    if os.environ.get("GITHUB_OUTPUT"):  # story.py posts the same reel to the Story next
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"published_no={item['no']}\n")


if __name__ == "__main__":
    main()
