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
    ("제품 버튼 문구", "pb"), ("구좌 기간", "pp"),  # 편별 제품 구좌: 버튼 문구와 노출 기간
    ("연동 구분", "pk"),  # 건강기능식품 여부 판별에만 쓰고 페이지에는 넣지 않음
]


SOON_TOTAL = [0]
KST = datetime.timezone(datetime.timedelta(hours=9))


def slot_open(period, today):
    """구좌 기간 'YYYY-MM-DD~YYYY-MM-DD'(한쪽은 비어도 됨) 안이면 True. 비어 있으면 늘 켜짐. publish.py 와 같은 규칙."""
    period = (period or "").strip()
    if not period:
        return True
    if "~" not in period:
        return False  # '기간 오류' 등
    start, end = (x.strip() for x in period.split("~", 1))
    return (not start or start <= today) and (not end or today <= end)
TEASE = 3  # 공개 전 편은 발행 대기열 앞의 몇 편만 "다음 편 예고"로 보여 준다(나머지는 개수만)


def load(path):
    if path.endswith(".json"):
        data = json.load(open(path, encoding="utf-8"))
        if "content" in data:
            data = data["content"]
        try:
            SOON_TOTAL[0] = max(0, int(data.get("soon_total", 0)))
        except (TypeError, ValueError):
            SOON_TOTAL[0] = 0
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
    """queue.json(발행 대기열) 순서를 번호 -> 순번으로."""
    if not path or not os.path.exists(path):
        return {}
    q = json.load(open(path, encoding="utf-8"))
    # 검수 탭의 "업로드 No."와 같은 기준: 대기열 목록 순서 그대로
    q = [e for e in q if isinstance(e, dict)]
    return {str(e.get("no") or e.get("n") or e.get("번호")): i for i, e in enumerate(q)}


def main(src, tpl, out, posted_path=None, queue_path=None, reqs_path=None):
    posted = load_posted(posted_path)
    queue = load_queue(queue_path)
    cfgp = os.path.join(os.path.dirname(os.path.abspath(tpl)), "config.json")
    raw = json.load(open(cfgp, encoding="utf-8")) if os.path.exists(cfgp) else {}
    cfg = {"handle": re.sub(r"[^A-Za-z0-9._]", "", raw.get("handle", "")),
           "en_name": str(raw.get("en_name", "")),
           # off: 제품 안 보임 / name: 제품명·문구만 / link: 링크까지
           "products": raw.get("products", "off") if raw.get("products") in ("off", "name", "link") else "off",
           "disclosure": str(raw.get("disclosure", "")),
           "form_action": raw.get("form_action", "") if str(raw.get("form_action", "")).startswith("https://docs.google.com/forms/") else "",
           "req_csv": raw.get("req_csv", "") if str(raw.get("req_csv", "")).startswith("https://docs.google.com/spreadsheets/d/e/") else "",
           "form_entry": raw.get("form_entry", "") if re.fullmatch(r"entry\.\d+", str(raw.get("form_entry", ""))) else ""}
    rows = load(src)
    now = datetime.datetime.now(KST).date().isoformat()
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
            it["o"] = queue[it["n"]]
        u = it["u"]
        # 인스타그램 릴스/게시물 링크만 허용
        if u and not u.startswith(("https://www.instagram.com/", "https://instagram.com/")):
            it["u"] = ""
        if not it["u"]:
            # 공개 전 항목은 설명을 숨기고 질문만 보여준다
            it["x"] = it["xe"] = ""
        hf = "건강기능식품" in it.pop("pk")
        # 구좌 기간이 지났거나 아직이면 제품 칸 전체를 끈다(기간이 끝나면 저절로 빠짐)
        if not slot_open(it.pop("pp"), now):
            it["pn"] = it["pw"] = it["pl"] = it["pb"] = ""
        if not it["pl"].startswith("https://") or cfg["products"] != "link":
            it["pl"] = ""
        if not it["pl"]:
            it["pb"] = ""
        it["pb"] = it["pb"][:30]
        # 제품은 공개된 원리에만, 설정이 켜져 있을 때만. 건강기능식품은 공식 문구가 있어야 노출
        if cfg["products"] == "off" or not it["u"] or (hf and not (it["pw"] and it["pn"])):
            it["pn"] = it["pw"] = it["pl"] = it["pb"] = ""
        if not it["pn"]:
            it["pw"] = ""
            if not it["pb"]:
                it["pl"] = ""
        if it["pn"]:
            it["hf"] = 1
            if not hf:
                del it["hf"]
        items.append(it)
    # 공개 전 편: 대기열 앞의 TEASE 편만 남기고 나머지는 개수로만
    pending = sorted((i for i in items if not i["u"]), key=lambda i: (i.get("o") is None, i.get("o") or 0))
    tease = {id(i) for i in pending[:TEASE] if i.get("o") is not None}
    soon = SOON_TOTAL[0] + len(pending)
    items = [i for i in items if i["u"] or id(i) in tease]
    published = sum(1 for i in items if i["u"])
    today = datetime.date.today().isoformat()
    reqs = []
    if reqs_path and os.path.exists(reqs_path):
        for r in json.load(open(reqs_path, encoding="utf-8")):
            if isinstance(r, dict) and r.get("s") in ("공개", "제작 예정") and str(r.get("q", "")).strip():
                reqs.append({"q": str(r["q"]).strip()[:80], "s": r["s"]})
    payload = json.dumps({"items": items, "updated": today, "reqs": reqs[:100], "soon": soon}, ensure_ascii=False)
    payload = payload.replace("</", "<\\/")
    cfgs = json.dumps(cfg, ensure_ascii=False).replace("</", "<\\/")
    html = open(tpl, encoding="utf-8").read().replace("/*DATA*/null", payload).replace("/*CFG*/null", cfgs)
    open(out, "w", encoding="utf-8").write(html)
    print(f"{len(items)} items, {published} published -> {out}")


if __name__ == "__main__":
    main(*sys.argv[1:7])
