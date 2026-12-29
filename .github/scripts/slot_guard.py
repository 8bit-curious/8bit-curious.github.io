#!/usr/bin/env python3
"""Publish-slot helper for the reel workflows (does not touch publish.py logic).

Slots start at 07:00, 13:00, 21:00 KST. One reel per slot.
  guard : prints skip=true to $GITHUB_OUTPUT if a reel was already published in the current slot.
  check : exits 1 (so GitHub emails a failure) if nothing was published in the current slot.
"""
import datetime, json, os, sys

KST = datetime.timezone(datetime.timedelta(hours=9))
SLOT_HOURS = (7, 13, 21)  # 2026-12-29 KKH: 하루 3편. 외부 크론의 10·17시 호출은 앞 회차에 묶여 건너뜀


def slot_start(now):
    starts = [now.replace(hour=h, minute=0, second=0, microsecond=0) for h in SLOT_HOURS]
    starts += [s - datetime.timedelta(days=1) for s in starts]
    return max(s for s in starts if s <= now)


def published_since(start):
    try:
        posted = json.load(open("posted.json", encoding="utf-8"))
    except FileNotFoundError:
        return []
    out = []
    for no, p in posted.items():
        t = p.get("published_at")
        if t and datetime.datetime.fromisoformat(t) >= start:
            out.append((no, p.get("title"), t))
    return out


def pending_today(now):
    posted = json.load(open("posted.json", encoding="utf-8")) if os.path.exists("posted.json") else {}
    today = now.date().isoformat()
    return [q for q in json.load(open("queue.json", encoding="utf-8"))
            if str(q["no"]) not in posted and q.get("approved") and (q.get("date") or "") <= today]


def main():
    mode = sys.argv[1]
    now = datetime.datetime.now(KST)
    start = slot_start(now)
    done = published_since(start)
    print(f"Now {now:%Y-%m-%d %H:%M} KST, slot since {start:%m-%d %H:%M}. Published in slot: {done or 'none'}")
    if mode == "guard":
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"skip={'true' if done else 'false'}\n")
        if done:
            print("Already published in this slot. Skipping to avoid a double post.")
        return
    if done:
        print("OK")
        return
    pend = pending_today(now)
    if pend:
        sys.exit(f"MISSED: no reel published since {start:%H:%M} KST although {len(pend)} approved reel(s) are waiting "
                 f"(next #{pend[0]['no']} {pend[0]['title']}). Check the 'Publish reel' runs.")
    sys.exit("QUEUE EMPTY: no approved reel is waiting. Approve more reels in the review sheet.")


if __name__ == "__main__":
    main()
