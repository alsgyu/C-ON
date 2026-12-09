"""후보 유사도 점수 (제안서 3번 '전통 AI: 유사도 매칭').

확률 모델의 '느낌'이 아니라, 설명 가능한 다섯 가지 신호의 가중 평균으로 순위를 정한다.
- 텍스트: 검색 단서 단어의 상품명 포함 비율 + 글자 2-gram 코사인 유사도
- 브랜드: 단서 브랜드(별칭 포함)가 상품 브랜드·제조사·상품명에 있는가
- 카테고리: 단서 카테고리(동의어 포함)가 상품명·카테고리 경로에 있는가
- 색상: 단서 색상이 상품명에 있는가, 없으면 상품 이미지 대표 색상과 비교
- 이미지: 영상 장면의 해당 아이템 영역과 상품 이미지의 패션 이미지 모델 임베딩 코사인 유사도
단서에 해당 정보가 없으면(예: 이미지 모델 미사용) 그 신호는 빼고 나머지 가중치로 다시 정규화한다.
"""

from __future__ import annotations

from .lexicon import brand_aliases, canonical_color, category_synonyms, find_colors
from .textutil import bigrams, contains_term, cosine

WEIGHTS = {"text": 0.35, "brand": 0.2, "category": 0.15, "color": 0.1, "image": 0.2}
SIGNAL_LABEL = {"text": "상품명 일치", "brand": "브랜드", "category": "카테고리", "color": "색상", "image": "이미지 유사"}

# 이미지 임베딩 코사인 → 0~1 점수. 같은 종류·비슷한 옷이면 대략 0.75 이상, 다른 종류면 0.5 안팎이다.
IMAGE_SIM_LOW, IMAGE_SIM_HIGH = 0.5, 0.85


def weights_caption() -> str:
    """화면에 보여 줄 가중치 설명 (예: '상품명 일치 35% · 브랜드 20% · …')."""
    return " · ".join(f"{SIGNAL_LABEL[k]} {round(v * 100)}%" for k, v in WEIGHTS.items())


def image_score(image_sim: float | None) -> tuple[float | None, str]:
    if image_sim is None:
        return None, "장면 이미지 비교 안 함"
    v = (image_sim - IMAGE_SIM_LOW) / (IMAGE_SIM_HIGH - IMAGE_SIM_LOW)
    v = min(1.0, max(0.0, v))
    return v, f"장면 속 아이템과 이미지 유사도 {image_sim:.2f}"

NEAR_COLORS = [
    {"화이트", "아이보리", "베이지"},
    {"베이지", "카멜", "브라운"},
    {"블랙", "차콜"},
    {"차콜", "그레이"},
    {"네이비", "블루"},
    {"블루", "스카이블루"},
    {"레드", "버건디"},
    {"핑크", "코랄"},
    {"퍼플", "라벤더"},
    {"그린", "카키"},
    {"옐로우", "오렌지"},
]


def _near(a: str, b: str) -> bool:
    return any(a in g and b in g for g in NEAR_COLORS)


def _query_terms(clue: dict, query: str) -> list[str]:
    terms: list[str] = []
    for w in query.split():
        if len(w) >= 1 and w not in terms:
            terms.append(w)
    return terms


def text_score(clue: dict, query: str, product: dict) -> tuple[float, str]:
    title = product["title"]
    hay = " ".join([title, product.get("brand", ""), product.get("maker", "")])
    terms = _query_terms(clue, query)
    hit = [t for t in terms if contains_term(hay, t)]
    coverage = len(hit) / len(terms) if terms else 0.0
    ref = " ".join(x for x in [query, clue.get("product_name", "")] if x)
    cos = cosine(bigrams(ref), bigrams(title))
    score = 0.65 * coverage + 0.35 * min(1.0, cos * 1.4)
    return score, f"검색어 {len(terms)}단어 중 {len(hit)}개 포함"


def brand_score(clue: dict, product: dict) -> tuple[float | None, str]:
    brand = clue.get("brand")
    if not brand:
        return None, "단서에 브랜드 없음"
    hay = " ".join(
        [
            product["title"],
            product.get("brand", ""),
            product.get("maker", ""),
            product.get("mall", ""),
            product.get("domain", ""),
            product.get("search_context", ""),
        ]
    )
    if any(contains_term(hay, a) for a in brand_aliases(brand)):
        return 1.0, f"'{brand}' 일치"
    return 0.0, f"'{brand}' 미확인"


def category_score(clue: dict, product: dict) -> tuple[float | None, str]:
    cat = clue.get("category")
    if not cat:
        return None, "단서에 카테고리 없음"
    hay = product["title"] + " " + product.get("category_path", "")
    if any(contains_term(hay, s) for s in category_synonyms(cat)):
        return 1.0, f"'{cat}' 일치"
    return 0.0, f"'{cat}' 아님"


def color_score(clue: dict, product: dict, image_colors: list[dict] | None) -> tuple[float | None, str, str | None]:
    wanted = {canonical_color(c) or c for c in clue.get("colors") or []}
    wanted.discard(None)
    if not wanted:
        return None, "단서에 색상 없음", None
    title_colors = set(find_colors(product["title"]))
    if title_colors & wanted:
        return 1.0, f"상품명에 '{', '.join(title_colors & wanted)}'", "title"
    if image_colors:
        top = image_colors[0]["name"]
        others = [c["name"] for c in image_colors[1:] if c["share"] >= 0.25]
        if top in wanted:
            return 0.9, f"상품 이미지 주요 색 '{top}'", "image"
        if any(o in wanted for o in others):
            return 0.7, "상품 이미지에 비슷한 색 포함", "image"
        if any(_near(top, w) for w in wanted):
            return 0.55, f"이미지 색 '{top}' (유사 계열)", "image"
    if title_colors:
        if any(_near(t, w) for t in title_colors for w in wanted):
            return 0.5, f"상품명 색 '{', '.join(title_colors)}' (유사 계열)", "title"
        return 0.0, f"상품명 색 '{', '.join(title_colors)}'", "title"
    if image_colors:
        return 0.15, f"이미지 색 '{image_colors[0]['name']}'", "image"
    return 0.4, "색상 정보 부족", None


def score(
    clue: dict,
    query: str,
    product: dict,
    image_colors: list[dict] | None = None,
    image_sim: float | None = None,
) -> dict:
    t, t_why = text_score(clue, query, product)
    b, b_why = brand_score(clue, product)
    c, c_why = category_score(clue, product)
    k, k_why, k_via = color_score(clue, product, image_colors)
    m, m_why = image_score(image_sim)
    parts = {"text": (t, t_why), "brand": (b, b_why), "category": (c, c_why), "color": (k, k_why), "image": (m, m_why)}
    used = {n: v for n, (v, _) in parts.items() if v is not None}
    # 브랜드·제품명 단서가 없는 2번 케이스(가장 비슷한 옷 찾기)에서는 이미지 유사도·색상 가중치를 대폭 높인다
    has_specific = bool(clue.get("brand") or clue.get("product_name"))
    active_w = (
        {"text": 0.2, "brand": 0.0, "category": 0.15, "color": 0.2, "image": 0.45}
        if (not has_specific and m is not None)
        else WEIGHTS
    )
    total_w = sum(active_w[n] for n in used)
    total = sum(active_w[n] * v for n, v in used.items()) / total_w if total_w else 0.0
    # 영상에 브랜드·제품명 단서가 있고 실제로 일치하면 동일 제품으로 우선 배치
    from_exact = product.get("from_exact", True)
    is_exact = has_specific and (
        (b == 1.0 and t >= 0.45)
        or (bool(clue.get("product_name")) and from_exact and t >= 0.65 and (b is None or b == 1.0))
    )
    if is_exact:
        total = min(1.0, total + 0.12)
    badges = []
    if b == 1.0:
        badges.append("브랜드 일치")
    if c == 1.0:
        badges.append("카테고리 일치")
    if k is not None and k >= 0.7:
        badges.append("색상 일치" if k_via == "title" else "이미지 색상 유사")
    if m is not None and m >= 0.6:
        badges.append("장면과 비슷한 모양")
    return {
        "score": round(total, 4),
        "match_kind": "exact" if is_exact else "similar",
        "breakdown": [
            {"signal": n, "label": SIGNAL_LABEL[n], "value": (None if v is None else round(v, 3)), "why": why}
            for n, (v, why) in parts.items()
        ],
        "badges": badges,
        "image_sim": None if image_sim is None else round(image_sim, 3),
    }
