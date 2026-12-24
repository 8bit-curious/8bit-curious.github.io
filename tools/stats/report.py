#!/usr/bin/env python3
"""Print the morning report from the logs of the "Channel stats" workflow (needs the gh CLI).

Compares the newest snapshot with the one closest to 24 hours earlier.
"""
import datetime, json, subprocess, sys

REPO = "repos/8bit-curious/8bit-curious.github.io"
TOP = 10


def gh(path):
    return subprocess.run(["gh", "api", f"{REPO}/{path}"], check=True, capture_output=True, text=True).stdout


def snapshot(run_id):
    for job in json.loads(gh(f"actions/runs/{run_id}/jobs"))["jobs"]:
        for line in gh(f"actions/jobs/{job['id']}/logs").splitlines():
            if " STATS {" in line:
                return json.loads(line.split(" STATS ", 1)[1])
    sys.exit(f"run {run_id}: no STATS line in the log")


def diff(now, before):
    return "" if now is None or before is None else f" ({now - before:+,})"


def num(n):
    return "확인 안 됨" if n is None else f"{n:,}"


def main():
    runs = json.loads(gh("actions/workflows/stats.yml/runs?per_page=30"))["workflow_runs"]
    runs = [r for r in runs if r["conclusion"] == "success"]
    if not runs:
        sys.exit("no successful stats run")
    when = lambda r: datetime.datetime.fromisoformat(r["run_started_at"].replace("Z", "+00:00"))
    runs.sort(key=when, reverse=True)
    now, old = snapshot(runs[0]["id"]), None
    age = lambda r: (when(runs[0]) - when(r)).total_seconds() / 3600
    past = [r for r in runs[1:] if 18 <= age(r) <= 36]
    if past:
        old = snapshot(min(past, key=lambda r: abs(age(r) - 24))["id"])
    prev = {p["code"]: p for p in old["posts"]} if old else {}
    at = datetime.datetime.fromisoformat(now["at"])
    print(f"기준 {at:%m/%d %H:%M} KST" + (f", 비교 {datetime.datetime.fromisoformat(old['at']):%m/%d %H:%M}" if old else ", 비교할 어제 기록 없음"))
    print(f"팔로워 {now['followers']:,}명{diff(now['followers'], old and old['followers'])}, 게시물 {now['media_count']:,}개")
    known = [p for p in now["posts"] if p["views"] is not None]
    if known:
        key, ranked = "views", known
        print(f"전체 조회수 {sum(p['views'] for p in known):,}회, 조회수를 못 읽은 게시물 {len(now['posts']) - len(known)}개")
    else:
        key, ranked = "likes", [p for p in now["posts"] if p["likes"] is not None]
        print("조회수 읽기 권한이 없어 좋아요 순으로 정렬")
    print("\n| 순위 | 게시물 | 조회수 | 좋아요 | 댓글 |\n|---|---|---|---|---|")
    for i, p in enumerate(sorted(ranked, key=lambda p: -p[key])[:TOP], 1):
        q = prev.get(p["code"], {})
        title = p["title"].replace("|", "/").replace("[", "(").replace("]", ")")
        print(f"| {i} | [{title}]({p['url']}) | {num(p['views'])}{diff(p['views'], q.get('views'))} | {num(p['likes'])}{diff(p['likes'], q.get('likes'))} | {num(p['comments'])} |")


if __name__ == "__main__":
    main()
