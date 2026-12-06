"""단서 추출 계층 공통 유틸리티.

추출 결과(clues) 형식
{
  "summary": str,
  "products": [ProductClue, ...],   # 최대 5개, 첫 번째가 기본 선택
  "engine": "claude" | "gemini" | "rules",
  "engine_label": str,
  "notes": str,
  "latency_ms": int,
  "fallback_reason": str | None,
}
ProductClue = {label, brand, product_name, category, colors[], features[], queries[],
               confidence, origin_link_ids[], evidence[{source, quote}],
               gender,       # '남성' | '여성' | '' — 패션 검색어 앞에 붙인다
               vision_ref}   # 이미지 모델이 찾은 장면 영역 ID ('상의' 등) — 후보 이미지 유사도 비교에 사용
"""

from __future__ import annotations

from ..lexicon import (
    SLANG_STOPWORDS, canonical_color, category_group, category_synonyms, find_categories, find_colors,
)
from ..textutil import contains_term, dedupe_words, shorten, squash

EVIDENCE_SOURCES = ["제목", "설명", "태그", "댓글", "채널 주인 댓글", "크리에이터 링크", "영상", "음성·자막", "이미지", "사용자 메모"]
MAX_PRODUCTS = 5


def _clean_list(values, limit: int = 6) -> list[str]:
    out: list[str] = []
    for v in values or []:
        v = str(v).strip()
        if v and v not in out:
            out.append(v)
    return out[:limit]


def strip_slang(text: str) -> str:
    words = [w for w in (text or "").split() if not any(contains_term(w, s) for s in SLANG_STOPWORDS)]
    return " ".join(words)


def build_query(p: dict) -> str:
    """브랜드 + 제품명 + 색상 + 카테고리 순으로 쇼핑 검색어를 만든다."""
    name = strip_slang(p.get("product_name") or "")
    color = (p.get("colors") or [""])[0]
    category = p.get("category") or ""
    if name and squash(name) in {squash(s) for s in category_synonyms(category)}:
        name = ""  # 제품명이 카테고리 이름뿐이면 '색상 + 카테고리' 순서로 만든다 ("그린 니트")
    parts = [p.get("brand") or "", name]
    if color and not find_colors(name):
        parts.append(canonical_color(color) or color)
    if category and not any(contains_term(name, c) for c in category_synonyms(category)):
        parts.append(category)
    if not name:
        parts[1:1] = (p.get("features") or [])[:1]
    if p.get("gender") and not p.get("brand") and category_group(category) == "패션":
        parts.insert(0, p["gender"])  # 브랜드가 없는 패션 검색어는 성별로 범위를 좁힌다 ("남성 그린 니트")
    q = dedupe_words(" ".join(x for x in parts if x).strip())
    return shorten(q, 40) if q else ""


def normalize_product(p: dict, valid_link_ids: set[str], gender: str | None = None) -> dict | None:
    prod = {
        "label": str(p.get("label") or "").strip(),
        "brand": str(p.get("brand") or "").strip(),
        "product_name": str(p.get("product_name") or "").strip(),
        "category": str(p.get("category") or "").strip(),
        "colors": _clean_list(p.get("colors"), 4),
        "features": _clean_list([*(p.get("features") or []), *(p.get("materials") or [])], 6),
        "queries": [],
        "confidence": 0.0,
        "origin_link_ids": [i for i in _clean_list(p.get("origin_link_ids"), 5) if i in valid_link_ids],
        "evidence": [],
        "gender": "",
        "vision_ref": str(p.get("vision_ref") or ""),
        "timestamp": shorten(str(p.get("timestamp") or "").strip(), 20),
    }
    try:
        prod["confidence"] = max(0.0, min(1.0, float(p.get("confidence") or 0)))
    except (TypeError, ValueError):
        prod["confidence"] = 0.3
    if not prod["category"]:
        cats = find_categories(" ".join([prod["label"], prod["product_name"]]))
        prod["category"] = cats[0] if cats else ""
    if gender and category_group(prod["category"]) == "패션":
        prod["gender"] = gender
    for ev in p.get("evidence") or []:
        src = str(ev.get("source") or "").strip()
        quote = shorten(str(ev.get("quote") or "").strip(), 90)
        if quote:
            prod["evidence"].append({"source": src if src in EVIDENCE_SOURCES else "기타", "quote": quote})
    queries = [shorten(strip_slang(q), 40) for q in _clean_list(p.get("queries"), 3)]
    queries = [q for q in queries if q]
    auto = build_query(prod)
    if auto and auto not in queries:
        queries.append(auto)
    prod["queries"] = queries[:3]
    if not prod["label"]:
        prod["label"] = shorten(
            " ".join(x for x in [prod["brand"], prod["product_name"] or prod["category"]] if x)
            or (queries[0] if queries else ""),
            40,
        )
    if not prod["queries"] or not prod["label"]:
        return None
    return prod


def normalize_clues(raw: dict, links: list[dict], gender: str | None = None) -> list[dict]:
    valid = {lk["id"] for lk in links}
    out: list[dict] = []
    for p in raw.get("products") or []:
        prod = normalize_product(p, valid, gender)
        if prod and prod["queries"][0] not in [o["queries"][0] for o in out]:
            out.append(prod)
        if len(out) >= MAX_PRODUCTS:
            break
    return out
