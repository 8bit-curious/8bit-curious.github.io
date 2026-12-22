#!/usr/bin/env python3
"""Leave the channel's first comment on the reel that publish.py just published.

Best effort, always exits 0: the reel and posted.json are already done.
Needs the instagram_manage_comments permission on IG_TOKEN.
Usage: COMMENT_NO=<reel number> python3 comment.py
Result goes into posted.json[no]["comment"].
"""
import datetime, json, os, sys, urllib.error, urllib.parse, urllib.request

API = os.environ.get("IG_API", "https://graph.facebook.com/v23.0")
TOKEN = os.environ.get("IG_TOKEN", "")
NO = os.environ.get("COMMENT_NO", "").strip()
KST = datetime.timezone(datetime.timedelta(hours=9))

# 2026-12-20 사용자 요청: 팔로우하고 세상의 모든 지식을 언제든 주머니 속에서 꺼내 보라는 느낌.
# 똑같은 문장이 매번 달리면 스팸처럼 보일 수 있어 편 번호로 돌려 쓴다.
COMMENTS = [
    "👾 팔로우해 두면 세상의 모든 지식이 늘 주머니 속에! 궁금할 때마다 언제든 꺼내 보세요 📲",
    "📌 팔로우하고 세상의 모든 지식을 주머니에 쏙 넣어 두세요. 궁금해지는 순간 바로 꺼내 보면 돼요 👾",
    "🎒 세상의 모든 궁금증, 팔로우 한 번이면 주머니 속에 쏙! 언제 어디서든 꺼내 보세요 📲",
]


def main():
    if not (TOKEN and NO):
        print("No token or reel number; skipping comment.")
        return
    posted = json.load(open("posted.json", encoding="utf-8"))
    rec = posted.get(NO) or {}
    mid = rec.get("media_id")
    if not mid:
        print("No media_id recorded; skipping comment.")
        return
    if rec.get("comment"):
        print("Comment already left.")
        return
    msg = COMMENTS[int(NO) % len(COMMENTS)]
    req = urllib.request.Request(f"{API}/{mid}/comments",
                                 data=urllib.parse.urlencode({"message": msg}).encode(), method="POST")
    req.add_header("Authorization", f"Bearer {TOKEN}")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            cid = json.load(r).get("id")
    except urllib.error.HTTPError as e:
        print(f"Comment failed {e.code}: {e.read().decode('utf-8', 'replace').replace(TOKEN, '***')}")
        return
    except Exception as e:
        print("Comment failed:", e)
        return
    rec["comment"] = {"id": cid, "at": datetime.datetime.now(KST).isoformat(timespec="seconds")}
    posted[NO] = rec
    json.dump(posted, open("posted.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("Comment left:", cid)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("Comment step error:", e)
    sys.exit(0)
