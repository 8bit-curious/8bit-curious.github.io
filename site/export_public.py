"""시트 전체(get_values JSON)에서 사이트 공개 열만 남겨 topics.json으로 저장한다.
공개 저장소에 올리는 파일이므로 내부 메모 열(연동 제품, 사슬 등)은 절대 넣지 않는다.
연동 구분 열은 '건강기능식품' 여부만 남긴다.

제작 예정 주제 목록이 경쟁 채널의 아이디어 목록이 되지 않도록(2026-12-13 결정),
행은 이미 발행된 편과 발행 대기열(queue.json)의 다음 몇 편만 내보낸다.
나머지 예정 주제는 개수(soon_total)만 남긴다.
사용: python3 -I export_public.py sheet.json topics.json [posted.json] [queue.json]
(posted.json, queue.json 을 안 주면 현재 폴더의 같은 이름 파일을 쓴다)
"""
import json, os, sys
KEEP = ["번호", "분류", "주제", "English Title", "핵심 질문", "발행일", "한줄 설명",
        "Short Explanation", "릴스 링크", "제품 노출명", "제품 공식 문구", "제품 링크", "제품 버튼 문구"]
# 다음 내보내기(하루 뒤)까지 발행될 수 있는 편수보다 넉넉하게. 화면에는 build.py 가 앞의 3편만 예고로 보여 준다.
LOOKAHEAD = 8


def jload(p, default):
    try:
        return json.load(open(p, encoding="utf-8")) if p and os.path.exists(p) else default
    except ValueError:
        return default


d = json.load(open(sys.argv[1], encoding="utf-8"))
posted = jload(sys.argv[3] if len(sys.argv) > 3 else "posted.json", {})
queue = jload(sys.argv[4] if len(sys.argv) > 4 else "queue.json", [])
if isinstance(posted, list):
    posted = {str(e.get("n") or e.get("no") or ""): e for e in posted if isinstance(e, dict)}
posted_nos = {str(k) for k in posted}
next_up = [str(e.get("no") or e.get("n") or "") for e in queue
           if isinstance(e, dict) and e.get("approved") and str(e.get("no") or e.get("n") or "") not in posted_nos]
allow = posted_nos | set(next_up[:LOOKAHEAD])

rows = d.get("content", d)["values"]
head = [h.strip() for h in rows[0]]
idx = [(i, h) for i, h in enumerate(head) if any(h.startswith(k) for k in KEEP)]
kind = next((i for i, h in enumerate(head) if h.startswith("연동 구분")), None)
ni = next(i for i, h in enumerate(head) if h == "번호")
ti = next(i for i, h in enumerate(head) if h == "주제")
li = next((i for i, h in enumerate(head) if h.startswith("릴스 링크")), None)
out = [[h for _, h in idx] + ["연동 구분"]]
hidden = 0
for r in rows[1:]:
    cell = lambda i: (r[i].strip() if i is not None and i < len(r) else "")
    if not cell(ti):
        continue
    if cell(ni) not in allow and not cell(li):
        hidden += 1
        continue
    v = [r[i] if i < len(r) else "" for i, _ in idx]
    k = r[kind] if kind is not None and kind < len(r) else ""
    out.append(v + (["건강기능식품"] if "건강기능식품" in k else [""]))
json.dump({"values": out, "soon_total": hidden}, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
print(len(out) - 1, "rows,", len(out[0]), "public columns,", hidden, "planned topics kept private (count only)")
