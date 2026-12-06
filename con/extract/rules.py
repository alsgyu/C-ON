"""규칙 기반 단서 추출 (AI 키가 없거나 AI 호출이 실패했을 때의 대체 경로).

영상 설명의 '제품명(색상) 링크' 줄, 채널 주인의 답글, 제목·해시태그, 사용자 메모에서
사전(lexicon)에 있는 카테고리·색상·브랜드·소재를 찾아 검색 단서로 만든다.
"""

from __future__ import annotations

import re
from collections import Counter

from ..lexicon import find_brands, find_categories, find_colors, find_features, is_question
from ..origin import link_text
from ..textutil import URL_RE, bigrams, cosine, hashtags, shorten, squash
from . import MAX_PRODUCTS, normalize_product

LINE_NOISE_RE = re.compile(r"[#@]\S+|[\U0001F000-\U0001FAFF☀-➿️]+")
RANK_RE = re.compile(r"^\s*(\[?\d{1,2}\]?\s*위\.?|top\s*\d+\.?|no\.?\s*\d+\.?)\s*", re.IGNORECASE)
PRICE_RE = re.compile(r"[0-9][0-9,]*\s*원")
QTY_RE = re.compile(r",?\s*\d+(\.\d+)?\s*(개입|개|입|매|ml|g|p)(?![가-힣a-z])", re.IGNORECASE)
LINK_WORD_RE = re.compile(r"(링크|바로가기|더보기|클릭)")
GENERIC_LABEL_WORDS = {"링크", "정보", "착장", "홈페이지", "클릭", "구매", "바로가기", "제품", "보기", "상품", "확인"}


def _clean_line(line: str) -> str:
    line = URL_RE.sub(" ", line)
    line = LINE_NOISE_RE.sub(" ", line)
    line = re.sub(r"(<-|->|:|：|\|)", " ", line)
    line = re.sub(r"(입니다|이에요|예요|에요)[!.~ ]*.*$", "", line)
    line = RANK_RE.sub("", line)
    line = PRICE_RE.sub(" ", line)
    line = QTY_RE.sub(" ", line)
    line = re.sub(r"[\[\]【】]", " ", line)
    return re.sub(r"\s+", " ", line).strip(" -·•*,")


def _is_generic(label: str) -> bool:
    words = [w for w in re.split(r"[\s()]+", label) if w]
    if LINK_WORD_RE.search(label) and not find_brands(label):
        return True  # '영상 속 틴트 구매링크' 같은 안내 문구
    return not words or all(any(g in w for g in GENERIC_LABEL_WORDS) for w in words)


def _product_from_text(text: str, source: str, quote: str, links: list[dict], brand_hint: str = "") -> dict | None:
    cats = find_categories(text)
    q = squash(quote)
    attached = [lk for lk in links if any(lb and squash(lb) and (squash(lb) in q) for lb in lk["labels"])]
    weak = False
    if not cats:
        for lk in attached:
            cats = find_categories(link_text(lk))
            if cats:
                weak = True  # 카테고리가 본문이 아니라 링크 주소에서만 확인됨
                break
    if not cats:
        return None
    label = _clean_line(text)
    weak = weak or _is_generic(label)
    brands = find_brands(text)
    for lk in attached:
        brands = brands or find_brands(link_text(lk))
    name = next((lk.get("page_title") or lk.get("slug") for lk in attached if lk.get("page_title") or lk.get("slug")), "")
    if not name and not weak and source != "제목" and (brands or len(label.split()) >= 3):
        name = label  # '롬앤 더 쥬시 래스팅 틴트'처럼 줄 자체가 구체적인 제품명인 경우
    conf = 0.35 + (0.2 if attached else 0) + (0.15 if brands else 0) + (0.05 if source != "제목" else 0)
    return {
        "label": shorten(label, 40),
        "brand": brands[0] if brands else brand_hint,
        "product_name": shorten(name, 40) if name else "",
        "category": cats[0],
        "colors": find_colors(text) or [c for lk in attached for c in find_colors(link_text(lk))][:2],
        "features": find_features(text),
        "confidence": min(conf, 0.85) - (0.15 if weak else 0),
        "origin_link_ids": [lk["id"] for lk in attached],
        "strong_links": [] if weak else [lk["id"] for lk in attached],
        "evidence": [{"source": source, "quote": shorten(quote.strip(), 80)}]
        + [{"source": "크리에이터 링크", "quote": shorten(link_text(lk), 80)} for lk in attached[:1]],
        "weak": weak,
        "rank": _rank_of(text),
    }


def _rank_of(text: str) -> int | None:
    """'2위 :', 'TOP 3', 'No.1' 처럼 순위를 매긴 줄이면 그 순위."""
    m = RANK_RE.match(_clean_line_prefix(text))
    digits = re.sub(r"\D", "", m.group(1)) if m else ""
    return int(digits) if digits else None


def _clean_line_prefix(text: str) -> str:
    return LINE_NOISE_RE.sub(" ", text).strip()


def _same_product(a: dict, b: dict) -> bool:
    if set(a["strong_links"]) & set(b["strong_links"]) or set(a["origin_link_ids"]) & set(b["origin_link_ids"]) and (a["weak"] or b["weak"]):
        return True  # 같은 판매 페이지를 가리키면 같은 제품 (색상 옵션만 다른 경우 포함)
    if a["category"] != b["category"]:
        return False
    if a["brand"] and b["brand"] and a["brand"] != b["brand"]:
        return False
    if a["strong_links"] and b["strong_links"]:
        return False  # 서로 다른 판매 링크가 달린 제품
    if _specific_name(a) and _specific_name(b) and cosine(bigrams(_specific_name(a)), bigrams(_specific_name(b))) < 0.6:
        return False  # 같은 브랜드라도 제품명이 다르면 다른 제품 ('롬앤 베어 물 틴트' ≠ '롬앤 더 쥬시 래스팅 틴트')
    if a.get("vision_ref") and b.get("vision_ref") and a["vision_ref"] != b["vision_ref"]:
        return False  # 장면의 서로 다른 영역(상의·하의 등)에서 찾은 아이템
    if a["colors"] and b["colors"] and not (a["weak"] or b["weak"]):
        if a.get("visual") or b.get("visual"):
            return bool(set(a["colors"]) & set(b["colors"])) or _near(a["colors"][0], b["colors"][0])
        return a["colors"][0] == b["colors"][0]
    return True


NEAR_COLORS = [
    {"화이트", "아이보리", "베이지"}, {"베이지", "카멜", "브라운"}, {"블랙", "차콜"}, {"차콜", "그레이"},
    {"네이비", "블루"}, {"블루", "스카이블루"}, {"레드", "버건디"}, {"핑크", "코랄"}, {"그린", "카키"},
]


def _near(a: str, b: str) -> bool:
    return any(a in g and b in g for g in NEAR_COLORS)


def _specific_name(p: dict) -> str:
    """본문에서 직접 확인된 제품명 (링크에서만 추정했거나 약한 단서면 빈 문자열)."""
    return "" if p["weak"] or p.get("name_weak") else p["product_name"]


def _merge(m: dict, p: dict) -> None:
    if (m["weak"] or m.get("label_weak")) and not p["weak"] and not p.get("label_weak"):
        m["label"] = p["label"] or m["label"]
        m["label_weak"] = False
    if m["weak"] and not p["weak"]:
        m["product_name"] = p["product_name"] or m["product_name"]
        m["weak"] = False
    if not p["weak"]:
        m["strong_links"] += [i for i in p["strong_links"] if i not in m["strong_links"]]
    m["evidence"] += [e for e in p["evidence"] if e not in m["evidence"]]
    m["origin_link_ids"] += [i for i in p["origin_link_ids"] if i not in m["origin_link_ids"]]
    m["colors"] += [c for c in p["colors"] if c not in m["colors"]]
    m["features"] += [f for f in p["features"] if f not in m["features"]]
    m["confidence"] = min(0.9, max(m["confidence"], p["confidence"]) + 0.05)
    m["brand"] = m["brand"] or p["brand"]
    m["rank"] = m.get("rank") or p.get("rank")
    m["vision_ref"] = m.get("vision_ref") or p.get("vision_ref")
    m["visual"] = m.get("visual") or p.get("visual")
    # 제품명은 본문에서 직접 확인된 단서를 우선한다 (링크에서만 추정한 이름은 대체 가능)
    if p["product_name"] and not p["weak"] and (not m["product_name"] or m.get("name_weak")):
        m["product_name"], m["name_weak"] = p["product_name"], False
    elif p["product_name"] and not m["product_name"]:
        m["product_name"], m["name_weak"] = p["product_name"], True


REGION_ORDER = {"전체": 0, "상의": 1, "하의": 2, "신발": 3}


def _product_from_vision(item: dict, text_cats: set[str], frame_label: str) -> dict:
    """이미지 모델이 찾은 장면 아이템 → 제품 단서. 텍스트에 나온 카테고리가 후보 안에 있으면 그것을 택한다."""
    cat = item["category"]
    for alt, prob in item.get("alts", []):
        if alt in text_cats and prob >= 0.15:
            cat = alt
            break
    colors = list(item.get("colors") or [])
    src_frame = item.get("frame_label") or frame_label
    where = f"{src_frame} · {item['region']}" if item["region"] != "전체" else src_frame
    quote = f"{where}: {cat} {round(item['prob'] * 100)}%" + (f", 색상 {'/'.join(colors)}" if colors else "")
    return {
        "label": f"{colors[0]} {cat}" if colors else cat,
        "brand": "",
        "product_name": "",
        "category": cat,
        "colors": colors,
        "features": [],
        "confidence": round(min(0.6, 0.25 + 0.35 * item["prob"]), 3),
        "origin_link_ids": [],
        "strong_links": [],
        "evidence": [{"source": "이미지", "quote": quote}],
        "weak": False,
        "rank": None,
        "vision_ref": item["id"],
        "visual": True,
        "region_order": REGION_ORDER.get(item["region"], 9),
    }


def extract(
    video: dict, links: list[dict], memo: str = "", vision_items: list[dict] | None = None,
    frame_label: str = "장면", gender: str | None = None,
) -> dict:
    candidates: list[dict] = []
    desc = video.get("description") or ""
    title = video.get("title") or ""

    # 설명 전체에 한 브랜드만 등장하면 브랜드 단서로 활용
    desc_brands = Counter(find_brands(desc))
    brand_hint = desc_brands.most_common(1)[0][0] if len(desc_brands) == 1 else ""

    if memo.strip():
        p = _product_from_text(memo, "사용자 메모", memo, links, brand_hint)
        if p:
            p["confidence"] = max(p["confidence"], 0.5)
            p["memo"] = True
            candidates.append(p)

    title_tags = " ".join([title, " ".join(hashtags(title))])
    p = _product_from_text(title_tags, "제목", title, links, brand_hint)
    if p:
        p["label"] = shorten(" ".join(x for x in [*p["features"][:1], *p["colors"][:1], p["category"]] if x), 40)
        p["product_name"] = ""
        p["label_weak"] = True  # 제목은 영상 주제일 뿐 구체적인 제품명은 아님
        candidates.append(p)

    for c in video.get("comments") or []:
        if c.get("is_uploader"):
            for line in c["text"].splitlines():
                p = _product_from_text(line, "채널 주인 댓글", line, links, brand_hint)
                if p:
                    candidates.append(p)

    for line in desc.splitlines():
        if 2 < len(line) < 160:
            p = _product_from_text(line, "설명", line, links, brand_hint)
            if p:
                candidates.append(p)

    # 링크 페이지 정보에서만 확인되는 제품
    for lk in links:
        if not any(lk["id"] in c["origin_link_ids"] for c in candidates):
            text = link_text(lk)
            p = _product_from_text(text, "크리에이터 링크", text, [], brand_hint)
            if p:
                p["origin_link_ids"] = [lk["id"]]
                p["product_name"] = shorten(lk.get("page_title") or lk.get("slug") or "", 40)
                candidates.append(p)

    # 장면 이미지에서 찾은 아이템 (텍스트에 제품 정보가 없는 영상의 핵심 단서)
    text_blob = " ".join(
        [title_tags, desc, " ".join(video.get("tags") or []), " ".join(c["text"] for c in video.get("comments") or []), memo]
    )
    text_cats = set(find_categories(text_blob))
    for item in vision_items or []:
        candidates.append(_product_from_vision(item, text_cats, frame_label))

    merged: list[dict] = []
    for p in candidates:
        target = next((m for m in merged if _same_product(m, p)), None)
        if target:
            _merge(target, p)
        else:
            merged.append(p)

    # 질문 댓글에서 많이 묻는 카테고리·색상, 제목에 나온 카테고리를 앞으로
    asked = Counter()
    for c in video.get("comments") or []:
        if not c.get("is_uploader") and is_question(c["text"]):
            asked.update(find_categories(c["text"]))
            asked.update(f"color:{x}" for x in find_colors(c["text"]))
    title_cats = set(find_categories(title_tags))

    def score(p: dict) -> float:
        s = p["confidence"] + 0.05 * len(p["evidence"])
        s += 0.3 if p["category"] in title_cats else 0
        s += 0.15 * asked.get(p["category"], 0)
        s += 0.1 * sum(asked.get(f"color:{c}", 0) for c in p["colors"])
        s += 0.15 if p.get("visual") else 0  # 장면에 실제로 보이는 아이템
        s -= 0.01 * p.get("region_order", 0)  # 같은 점수면 상의 → 하의 → 신발 순
        return s + (10 if p.get("memo") else 0)

    # '영상 속 틴트 구매링크:' 같은 안내 문구는 다른 근거가 있으면 근거 목록에서 뺀다
    for m in merged:
        kept = [
            e for e in m["evidence"]
            if e["source"] in ("제목", "크리에이터 링크", "사용자 메모") or not _is_generic(_clean_line(e["quote"]))
        ]
        m["evidence"] = kept or m["evidence"]

    ordered = sorted(merged, key=score, reverse=True)
    if sum(1 for m in merged if m.get("rank")) >= 3:
        # 'TOP 5'처럼 순위를 매긴 영상은 영상 속 순위를 그대로 따른다 (메모로 지정한 제품은 맨 앞)
        ordered.sort(key=lambda m: (not m.get("memo"), m.get("rank") or 99))
    valid = {lk["id"] for lk in links}
    products = [q for q in (normalize_product(p, valid, gender) for p in ordered) if q][:MAX_PRODUCTS]

    n_visual = sum(1 for p in ordered[:MAX_PRODUCTS] if p.get("visual") and all(e["source"] == "이미지" for e in p["evidence"]))
    if not products:
        summary = "텍스트와 장면에서 제품 단서를 찾지 못했어요. 메모나 캡처로 찾는 제품을 알려 주세요."
    elif n_visual == len(products):
        summary = f"텍스트에는 제품 정보가 없어 장면 이미지에서 아이템 {len(products)}개를 찾았어요."
    elif n_visual:
        summary = f"설명·댓글·제목과 장면 이미지에서 제품 단서 {len(products)}개를 찾았어요."
    else:
        summary = f"설명·댓글·제목에서 제품 단서 {len(products)}개를 찾았어요."
    notes = "규칙 기반 추출은 사전에 있는 단어만 인식하고, 장면 아이템은 패션 이미지 모델이 추정한 결과예요."
    return {"summary": summary, "products": products, "notes": notes}
