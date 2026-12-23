"""시트 전체(get_values JSON)에서 사이트 공개 열만 남겨 topics.json으로 저장한다.
공개 저장소에 올리는 파일이므로 내부 메모 열(연동 제품, 사슬 등)은 절대 넣지 않는다.
연동 구분 열은 '건강기능식품' 여부만 남긴다.

제작 예정 주제 목록이 경쟁 채널의 아이디어 목록이 되지 않도록(2026-12-13 결정),
행은 이미 발행된 편과 '발행 대기'가 된 편(queue.json 에서 approved, 2026-12-23 결정)만 내보낸다.
나머지 예정 주제는 개수(soon_total)와 번호별 분류(cats)만 남긴다. cats 는 하루 사이에 새로 승인된 편을
build.py 가 바로 보여 줄 때 분류 칸에 쓴다(주제나 질문은 들어가지 않는다).
사용: python3 -I export_public.py sheet.json topics.json [posted.json] [queue.json]
(posted.json, queue.json 을 안 주면 현재 폴더의 같은 이름 파일을 쓴다)
"""
import json, os, re, sys
KEEP = ["번호", "분류", "주제", "English Title", "핵심 질문", "발행일", "한줄 설명",
        "Short Explanation", "릴스 링크", "제품 노출명", "제품 공식 문구", "제품 링크",
        "본문 첫 줄"]
# 편별 제품 구좌의 "광고주·기간" 열은 광고주 이름을 빼고 날짜(기간)만 "구좌 기간"으로 내보낸다.
PERIOD = "광고주·기간"
DATE = re.compile(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})")


def period_only(text):
    """'암웨이 2026-12-20~2027-01-31' -> '2026-12-20~2027-01-31'. '~'가 없으면 날짜 하나는 종료일로 본다."""
    text = (text or "").strip()
    if not text:
        return ""
    parts = text.split("~", 1) if "~" in text else ["", text]
    out = []
    for part in parts:
        m = DATE.search(part)
        out.append(f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else "")
    if not any(out):
        # 광고주 이름만 있으면 기간 없이 계속 켬. '~'를 썼는데 날짜를 못 읽으면 구좌를 끈다(build.py, publish.py가 '기간 오류'는 꺼진 것으로 봄)
        return "기간 오류" if "~" in text else ""
    return "~".join(out)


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
approved = {str(e.get("no") or e.get("n") or "") for e in queue
           if isinstance(e, dict) and e.get("approved") and str(e.get("no") or e.get("n") or "") not in posted_nos}
allow = posted_nos | approved

rows = d.get("content", d)["values"]
head = [h.strip() for h in rows[0]]
idx = [(i, h) for i, h in enumerate(head) if any(h.startswith(k) for k in KEEP)]
kind = next((i for i, h in enumerate(head) if h.startswith("연동 구분")), None)
per = next((i for i, h in enumerate(head) if h.startswith(PERIOD)), None)
ni = next(i for i, h in enumerate(head) if h == "번호")
ti = next(i for i, h in enumerate(head) if h == "주제")
li = next((i for i, h in enumerate(head) if h.startswith("릴스 링크")), None)
ci = next((i for i, h in enumerate(head) if h == "분류"), None)
out = [[h for _, h in idx] + ["구좌 기간", "연동 구분"]]
hidden = 0
cats = {}
for r in rows[1:]:
    cell = lambda i: (r[i].strip() if i is not None and i < len(r) else "")
    if not cell(ti):
        continue
    if cell(ni) not in allow and not cell(li):
        hidden += 1
        if cell(ni) and cell(ci):
            cats[cell(ni)] = cell(ci)
        continue
    v = [r[i] if i < len(r) else "" for i, _ in idx]
    k = r[kind] if kind is not None and kind < len(r) else ""
    pv = period_only(r[per]) if per is not None and per < len(r) else ""
    out.append(v + [pv] + (["건강기능식품"] if "건강기능식품" in k else [""]))
json.dump({"values": out, "soon_total": hidden, "cats": cats}, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
print(len(out) - 1, "rows,", len(out[0]), "public columns,", hidden, "planned topics kept private (count only)")
