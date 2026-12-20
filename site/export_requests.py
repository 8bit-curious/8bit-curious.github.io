"""구글 폼 응답 탭(get_values JSON)에서 사용자가 상태를 '공개'·'제작 예정'·'제작 완료'로 고른 신청만 뽑는다.
체크 안 된 신청은 절대 내보내지 않는다. 질문 글 말고 다른 열(타임스탬프, 이메일 등)도 내보내지 않는다.
사용: python3 -I export_requests.py responses.json site/requests.json
"""
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
rows = d.get("content", d).get("values", [])
out = []
if rows:
    head = [h.strip() for h in rows[0]]
    qi = next((i for i, h in enumerate(head) if "궁금" in h or "주제" in h), None)
    si = next((i for i, h in enumerate(head) if h.startswith("상태")), None)
    if qi is not None and si is not None:
        for r in rows[1:]:
            s = r[si].strip() if si < len(r) else ""
            q = r[qi].strip() if qi < len(r) else ""
            if s in ("공개", "제작 예정", "제작 완료") and q:
                out.append({"q": q[:80], "s": s})
out.reverse()  # 최근 신청이 위로
json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print(len(out), "requests exported")
