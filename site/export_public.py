"""시트 전체(get_values JSON)에서 사이트 공개 열만 남겨 topics.json으로 저장한다.
공개 저장소에 올리는 파일이므로 내부 메모 열(연동 제품, 사슬 등)은 절대 넣지 않는다.
연동 구분 열은 '건강기능식품' 여부만 남긴다.
사용: python3 -I export_public.py sheet.json topics.json
"""
import json, sys
KEEP = ["번호", "분류", "주제", "English Title", "핵심 질문", "발행일", "한줄 설명",
        "Short Explanation", "릴스 링크", "제품 노출명", "제품 공식 문구", "제품 링크"]
d = json.load(open(sys.argv[1], encoding="utf-8"))
rows = d.get("content", d)["values"]
head = [h.strip() for h in rows[0]]
idx = [(i, h) for i, h in enumerate(head) if any(h.startswith(k) for k in KEEP)]
kind = next((i for i, h in enumerate(head) if h.startswith("연동 구분")), None)
out = [[h for _, h in idx] + ["연동 구분"]]
for r in rows[1:]:
    v = [r[i] if i < len(r) else "" for i, _ in idx]
    k = r[kind] if kind is not None and kind < len(r) else ""
    out.append(v + (["건강기능식품"] if "건강기능식품" in k else [""]))
json.dump({"values": out}, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
print(len(out) - 1, "rows,", len(out[0]), "public columns")
