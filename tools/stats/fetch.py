#!/usr/bin/env python3
"""Read follower count and per-post numbers from Instagram and print them as one log line.

Read only: nothing is posted and nothing is written to the repo. The repo and its logs are
public, so only numbers anyone can see on Instagram are printed (no reach, saves or audience).
tools/stats/report.py turns the "STATS " line into the morning report.
"""
import datetime, json, os, sys, urllib.error, urllib.parse, urllib.request

API = os.environ.get("IG_API", "https://graph.facebook.com/v23.0")
IG_USER_ID = os.environ.get("IG_USER_ID", "17841438948005940")
TOKEN = os.environ.get("IG_TOKEN", "")
KST = datetime.timezone(datetime.timedelta(hours=9))


def get(path, **params):
    req = urllib.request.Request(f"{API}/{path}?{urllib.parse.urlencode(params)}")
    req.add_header("Authorization", f"Bearer {TOKEN}")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"API error {e.code} on {path}: {e.read().decode('utf-8', 'replace').replace(TOKEN, '***')}")


def shortcode(url):
    return url.rstrip("/").rsplit("/", 1)[-1]


def main():
    if not TOKEN:
        sys.exit("IG_TOKEN is missing")
    with open("posted.json", encoding="utf-8") as f:
        titles = {shortcode(r["permalink"]): r["title"] for r in json.load(f).values() if r.get("permalink")}
    me = get(IG_USER_ID, fields="followers_count,media_count")
    posts, after = [], None
    while True:
        params = {"fields": "caption,permalink,timestamp,like_count,comments_count,insights.metric(views)", "limit": 50}
        if after:
            params["after"] = after
        page = get(f"{IG_USER_ID}/media", **params)
        for m in page.get("data", []):
            code = shortcode(m["permalink"])
            views = next((i["values"][0]["value"] for i in m.get("insights", {}).get("data", [])
                          if i["name"] == "views"), None)
            caption = (m.get("caption") or "").strip()
            posts.append({"code": code, "title": titles.get(code) or caption.split("\n")[0][:40] or code,
                          "url": m["permalink"], "at": m["timestamp"], "views": views,
                          "likes": m.get("like_count"), "comments": m.get("comments_count")})
        if not page.get("paging", {}).get("next"):
            break
        after = page["paging"]["cursors"]["after"]
    print("STATS " + json.dumps({"at": datetime.datetime.now(KST).isoformat(timespec="seconds"),
                                 "followers": me["followers_count"], "media_count": me["media_count"],
                                 "posts": posts}, ensure_ascii=False))

def probe():
    for path, p in [("me/permissions", {}), (f"{IG_USER_ID}/media", {"fields": "permalink,like_count,comments_count", "limit": 2}),
                    (f"{IG_USER_ID}/media", {"fields": "permalink,view_count", "limit": 2}),
                    (IG_USER_ID, {"fields": "business_discovery.username(8bit_curious){followers_count,media.limit(2){permalink,view_count,like_count}}"})]:
        req = urllib.request.Request(f"{API}/{path}?{urllib.parse.urlencode(p)}")
        req.add_header("Authorization", f"Bearer {TOKEN}")
        try:
            out = urllib.request.urlopen(req, timeout=60).read().decode()
        except urllib.error.HTTPError as e:
            out = f"{e.code} " + e.read().decode()
        print("PROBE", path, p.get("fields", ""), out.replace(TOKEN, "***")[:900])


if __name__ == "__main__":
    probe()
    main()
