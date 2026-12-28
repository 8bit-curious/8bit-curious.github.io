"""8비트 잡학사전 사이트 빌더.

사용: python3 -I build.py <sheet.json|sheet.csv> <template.html> <out.html> [posted.json]

posted.json(발행기가 쌓는 번호별 릴스 주소)이 있으면 릴스 링크를 그걸로 채운다.

sheet.json 은 Google Sheets get_values 결과({"values": [[헤더...], [행...]]}) 그대로.
공개 열만 골라 페이지에 넣는다. '연동 제품', '연동 구분', '사실 검증', '승인' 같은
내부 열은 절대 페이지에 들어가지 않는다(아래 PUBLIC 목록에 있는 열만 읽음).
"""
import csv, json, sys, datetime, os, re

# 헤더 이름(앞부분 일치) -> 페이지용 키. 여기 없는 열은 읽지 않는다.
PUBLIC = [
    ("번호", "n"), ("분류", "c"), ("주제", "t"), ("English Title", "e"),
    ("핵심 질문", "q"), ("발행일", "d"), ("한줄 설명", "x"),
    ("Short Explanation", "xe"), ("릴스 링크", "u"),
    ("제품 노출명", "pn"), ("제품 공식 문구", "pw"), ("제품 링크", "pl"),
    ("구좌 켜기", "po"), ("구좌 기간", "pp"),  # 편별 제품 구좌: 시트 체크박스와 노출 기간
    ("연동 구분", "pk"),  # 건강기능식품 여부 판별에만 쓰고 페이지에는 넣지 않음
]


SOON_TOTAL = [0]
CATS = {}  # 아직 topics.json 에 행이 없는 편의 번호 -> 분류
# 시트 '한줄 설명'(M열)이 빈 채로 발행된 편은 캡션 파일(captions/epNNN.txt)에서 설명을 뽑아 채운다.
CAPTIONS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "captions")
SKIP = ("영상의 그림", "그림과 음악", "이해를 돕기", "🔎", "Sources", "#")


def caption_summary(no, limit=110):
    """캡션 첫 줄(질문) 다음의 한국어 설명에서 앞 문장 2~3개(최대 limit자)를 뽑는다."""
    try:
        lines = open(os.path.join(CAPTIONS, f"ep{int(no):03d}.txt"), encoding="utf-8").read().splitlines()[1:]
    except (OSError, ValueError):
        return ""
    sents = []
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        if re.match(r"[A-Z0-9 '?!,.\-]{6,}", ln) and not re.search(r"[가-힣]", ln):
            break  # 영어 문단 시작
        if ln.startswith(SKIP) or not re.search(r"[가-힣]", ln) or re.match(r"^[^\w가-힣(]", ln):
            continue  # 🔍 소제목, 안내 줄
        ln = re.sub(r"^\d+\)\s*", "", ln)
        sents += [x.strip() for x in re.split(r"(?<=[.!?])\s+", ln) if x.strip()]
    out = ""
    for x in sents:
        if out and len(out) + 1 + len(x) > limit:
            break
        out = (out + " " + x).strip()
        if len(out) >= 60:
            break
    return out[:limit]


def queue_question(e):
    """대기열 항목의 핵심 질문: 제목이 질문이면 제목, 아니면 캡션 첫 줄(끝의 이모지는 뗌)."""
    title = str(e.get("title") or "").strip()
    if title.endswith("?"):
        return title
    try:
        with open(os.path.join(CAPTIONS, f"ep{int(e.get('no')):03d}.txt"), encoding="utf-8") as f:
            first = f.readline().strip()
    except (OSError, TypeError, ValueError):
        return title
    m = re.match(r".*\?", first)
    return m.group(0) if m else title

def load(path):
    if path.endswith(".json"):
        data = json.load(open(path, encoding="utf-8"))
        if "content" in data:
            data = data["content"]
        try:
            SOON_TOTAL[0] = max(0, int(data.get("soon_total", 0)))
        except (TypeError, ValueError):
            SOON_TOTAL[0] = 0
        if isinstance(data.get("cats"), dict):
            CATS.update(data["cats"])
        return data["values"]
    return list(csv.reader(open(path, encoding="utf-8-sig")))


def load_posted(path):
    if not path or not os.path.exists(path):
        return {}
    d = json.load(open(path, encoding="utf-8"))
    out = {}
    if isinstance(d, dict):
        d = [dict(v, n=k) if isinstance(v, dict) else {"n": k, "permalink": v} for k, v in d.items()]
    for e in d:
        if not isinstance(e, dict):
            continue
        n = str(e.get("n") or e.get("번호") or e.get("num") or e.get("id") or "").strip()
        u = e.get("permalink") or e.get("url") or ""
        if n and isinstance(u, str):
            out[n] = {"u": u, "d": str(e.get("date") or e.get("posted_at") or e.get("발행일") or "")[:10],
                      "s": str(e.get("published_at") or e.get("date") or "")}
    return out


def load_queue(path):
    """queue.json(발행 대기열)에서 '발행 대기'(approved)인 편만 번호 -> (순번, 항목)으로."""
    if not path or not os.path.exists(path):
        return {}
    q = json.load(open(path, encoding="utf-8"))
    # 검수 탭의 "업로드 No."와 같은 기준: 대기열 목록 순서 그대로
    q = [e for e in q if isinstance(e, dict)]
    return {str(e.get("no") or e.get("n") or e.get("번호")): (i, e) for i, e in enumerate(q) if e.get("approved")}


def main(src, tpl, out, posted_path=None, queue_path=None, reqs_path=None):
    posted = load_posted(posted_path)
    queue = load_queue(queue_path)
    cfgp = os.path.join(os.path.dirname(os.path.abspath(tpl)), "config.json")
    raw = json.load(open(cfgp, encoding="utf-8")) if os.path.exists(cfgp) else {}
    cfg = {"handle": re.sub(r"[^A-Za-z0-9._]", "", raw.get("handle", "")),
           "en_name": str(raw.get("en_name", "")),
           # off: 제품 안 보임 / name: 제품명·문구만 / link: 링크까지
           "products": raw.get("products", "off") if raw.get("products") in ("off", "name", "link") else "off",
           # 3D 모형이 있는 편(메인 맨 위에 적은 순서대로 고정, 카드에는 알림 버튼): n 주제 번호, name 모형 이름, img 이미 공개된 그림
           "models": [{"n": str(m["n"]), "name": str(m.get("name", "")), "img": str(m.get("img", ""))} for m in raw.get("models") or [] if re.fullmatch(r"\d+", str(m.get("n", "")))],
           "disclosure": str(raw.get("disclosure", "")),
           "form_action": raw.get("form_action", "") if str(raw.get("form_action", "")).startswith("https://docs.google.com/forms/") else "",
           "req_csv": raw.get("req_csv", "") if str(raw.get("req_csv", "")).startswith("https://docs.google.com/spreadsheets/d/e/") else "",
           "form_entry": raw.get("form_entry", "") if re.fullmatch(r"entry\.\d+", str(raw.get("form_entry", ""))) else ""}
    rows = load(src)
    head = [h.strip() for h in rows[0]]
    idx = {}
    for prefix, key in PUBLIC:
        for i, h in enumerate(head):
            if h.startswith(prefix):
                idx[key] = i
                break
    items = []
    for r in rows[1:]:
        get = lambda k: (r[idx[k]].strip() if k in idx and idx[k] < len(r) else "")
        if not get("t"):
            continue
        it = {k: get(k) for _, k in PUBLIC}
        p = posted.get(it["n"])
        if p and not it["u"]:
            it["u"] = p["u"]
            it["d"] = it["d"] or p["d"]
        # 정렬 키: 발행된 편은 발행 시각, 대기 중인 편은 대기열 순번
        if p and p["s"]:
            it["s"] = p["s"]
        if not it["u"] and it["n"] in queue:
            it["o"] = queue[it["n"]][0]
        u = it["u"]
        # 인스타그램 릴스/게시물 링크만 허용
        if u and not u.startswith(("https://www.instagram.com/", "https://instagram.com/")):
            it["u"] = ""
        if it["u"] and not it["x"]:
            it["x"] = caption_summary(it["n"])
            if it["x"]:
                print(f"경고: {it['n']}번 한줄 설명(M열)이 비어 캡션에서 채움", file=sys.stderr)
        if not it["u"]:
            # 공개 전 항목은 설명을 숨기고 질문만 보여준다
            it["x"] = it["xe"] = ""
        # 제품 구좌는 페이지가 열릴 때 시트 공개 탭(검수 탭 '구좌 여부' 체크)에서 읽어 붙인다(template.html applySlots).
        # 빌드 결과에는 제품 칸을 넣지 않아 체크를 풀면 바로 꺼지게 한다.
        for k in ("pk", "pn", "pw", "pl", "po", "pp"):
            it.pop(k, None)
        items.append(it)
    # 공개 전 편은 '발행 대기'(대기열에서 승인)인 편만 모두 보여 주고, 나머지는 개수로만 센다
    soon = SOON_TOTAL[0] + sum(1 for i in items if not i["u"])
    items = [i for i in items if i["u"] or i.get("o") is not None]
    # topics.json 은 하루 한 번 갱신되므로, 그 사이 새로 승인된 편은 대기열 정보로 바로 채운다(개수는 soon_total 에 이미 포함)
    have = {i["n"] for i in items}
    for n, (order, e) in queue.items():
        if n in have:
            continue
        it = {"n": n, "c": CATS.get(n, ""), "t": str(e.get("title") or ""), "e": "", "q": queue_question(e),
              "d": "", "x": "", "xe": "", "u": "", "o": order}
        p = posted.get(n)
        if p and p["u"].startswith(("https://www.instagram.com/", "https://instagram.com/")):
            # 승인된 그날 바로 발행까지 된 편
            it.update(u=p["u"], d=p["d"], s=p["s"], x=caption_summary(n))
            it.pop("o")
            soon = max(0, soon - 1)
        items.append(it)
    for i in items:
        if i["c"] == "생활":  # 시트에 섞여 있는 같은 분류. 필터 버튼이 둘로 나뉘지 않게 합친다
            i["c"] = "생활 과학"
    published = sum(1 for i in items if i["u"])
    today = datetime.date.today().isoformat()
    reqs = []
    if reqs_path and os.path.exists(reqs_path):
        for r in json.load(open(reqs_path, encoding="utf-8")):
            if isinstance(r, dict) and r.get("s") in ("공개", "제작 예정", "제작 완료") and str(r.get("q", "")).strip():
                reqs.append({"q": str(r["q"]).strip()[:80], "s": r["s"]})
    payload = json.dumps({"items": items, "updated": today, "reqs": reqs[:100], "soon": soon}, ensure_ascii=False)
    payload = payload.replace("</", "<\\/")
    cfgs = json.dumps(cfg, ensure_ascii=False).replace("</", "<\\/")
    html = open(tpl, encoding="utf-8").read().replace("/*DATA*/null", payload).replace("/*CFG*/null", cfgs)
    open(out, "w", encoding="utf-8").write(html)
    print(f"{len(items)} items, {published} published -> {out}")


if __name__ == "__main__":
    main(*sys.argv[1:7])
