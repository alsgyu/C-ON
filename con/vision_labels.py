"""패션 이미지 모델(제로샷 분류)에 쓰는 라벨 정의.

한국어 키는 `lexicon.CATEGORIES` / `lexicon.COLORS` 의 대표 이름과 같아야 한다
(검색어·점수 계산에 그대로 쓰이기 때문). 영어 문구는 모델이 학습한 표현에 맞춘 프롬프트다.
라벨을 바꾸면 `python scripts/build_clip_labels.py` 로 텍스트 임베딩을 다시 만든다.
"""

from __future__ import annotations

# (카테고리, 영어 프롬프트 명사, 그룹)
CATEGORY_LABELS: list[tuple[str, str, str]] = [
    ("티셔츠", "t-shirt", "top"),
    ("셔츠", "button-up shirt", "top"),
    ("니트", "knit sweater", "top"),
    ("가디건", "cardigan", "top"),
    ("후드티", "hoodie", "top"),
    ("맨투맨", "crewneck sweatshirt", "top"),
    ("블라우스", "blouse", "top"),
    ("조끼", "vest", "top"),
    ("자켓", "jacket", "outer"),
    ("블레이저", "blazer", "outer"),
    ("코트", "long coat", "outer"),
    ("패딩", "puffer jacket", "outer"),
    ("점퍼", "windbreaker jacket", "outer"),
    ("청바지", "denim jeans", "bottom"),
    ("슬랙스", "tailored slacks", "bottom"),
    ("팬츠", "wide chino pants", "bottom"),
    ("카고팬츠", "cargo pants", "bottom"),
    ("트레이닝복", "jogger track pants", "bottom"),
    ("반바지", "shorts", "bottom"),
    ("스커트", "skirt", "bottom"),
    ("원피스", "dress", "dress"),
    ("스니커즈", "sneakers", "shoes"),
    ("로퍼", "leather loafers", "shoes"),
    ("부츠", "boots", "shoes"),
    ("구두", "dress shoes", "shoes"),
    ("샌들", "sandals", "shoes"),
    ("가방", "handbag", "bag"),
    ("모자", "hat", "hat"),
    ("안경", "eyeglasses", "acc"),
    ("시계", "wrist watch", "acc"),
    ("목걸이", "necklace", "acc"),
    ("립틴트", "lip tint", "beauty"),
    ("립스틱", "lipstick", "beauty"),
    ("쿠션", "cushion foundation compact", "beauty"),
    ("아이섀도우", "eyeshadow palette", "beauty"),
    ("향수", "perfume bottle", "beauty"),
    ("세럼", "skincare serum bottle", "beauty"),
]

# (색상, 영어 프롬프트 형용사)
COLOR_LABELS: list[tuple[str, str]] = [
    ("블랙", "black"),
    ("화이트", "white"),
    ("아이보리", "ivory"),
    ("베이지", "beige"),
    ("카멜", "camel"),
    ("브라운", "brown"),
    ("그레이", "grey"),
    ("차콜", "charcoal"),
    ("네이비", "navy"),
    ("블루", "blue"),
    ("스카이블루", "light blue"),
    ("그린", "green"),
    ("카키", "olive khaki"),
    ("옐로우", "yellow"),
    ("오렌지", "orange"),
    ("레드", "red"),
    ("버건디", "burgundy"),
    ("핑크", "pink"),
    ("퍼플", "purple"),
]

CATEGORY_PROMPT = "a photo of a {noun}"
COLOR_PROMPT = "a photo of a {color} {noun}"


def label_signature() -> str:
    """라벨 정의가 임베딩 파일과 일치하는지 확인하는 서명."""
    parts = [f"{k}|{n}|{g}" for k, n, g in CATEGORY_LABELS] + [f"{k}|{c}" for k, c in COLOR_LABELS]
    return "\n".join(parts + [CATEGORY_PROMPT, COLOR_PROMPT])
