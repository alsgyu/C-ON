"""텍스트 정규화·매칭 유틸리티 (한국어 띄어쓰기 변이에 강하도록 설계)."""

from __future__ import annotations

import html
import math
import re
from collections import Counter
from urllib.parse import unquote, urlparse

URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
HASHTAG_RE = re.compile(r"#([0-9A-Za-z가-힣_]+)")
TAG_RE = re.compile(r"<[^>]+>")
HANGUL_RE = re.compile(r"[가-힣]")
NON_WORD_RE = re.compile(r"[^0-9a-z가-힣&]+")


def strip_tags(text: str) -> str:
    return html.unescape(TAG_RE.sub("", text or ""))


def norm(text: str) -> str:
    """소문자화 + 기호 제거 + 공백 정리."""
    text = strip_tags(text).lower()
    text = NON_WORD_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def squash(text: str) -> str:
    """띄어쓰기를 모두 제거한 비교용 문자열."""
    return norm(text).replace(" ", "")


def extract_urls(text: str) -> list[str]:
    urls = []
    for m in URL_RE.finditer(text or ""):
        url = m.group(0).rstrip(".,!?~)")
        if url not in urls:
            urls.append(url)
    return urls


def hashtags(text: str) -> list[str]:
    out: list[str] = []
    for tag in HASHTAG_RE.findall(text or ""):
        if tag not in out:
            out.append(tag)
    return out


# 짧은 한글 용어 앞에 붙어도 되는 수식어 (#남자니트, #겨울코트, 크롭니트, 블랙바지)
COMPOUND_PREFIXES = (
    "남자", "여자", "남성", "여성", "남친", "여친", "남녀", "공용", "커플", "키즈", "아동",
    "봄", "여름", "가을", "겨울", "간절기", "데일리", "기본", "오버핏", "크롭", "롱", "숏", "와이드", "니트",
    "블랙", "화이트", "그레이", "네이비", "베이지", "브라운", "카키", "아이보리", "차콜", "그린", "레드", "핑크",
    "검정", "흰", "회색", "남색", "갈색", "빨간", "파란",
)
# 짧은 한글 용어 뒤에 붙어도 되는 조사
PARTICLES = ("으로", "랑", "를", "을", "는", "은", "이", "가", "도", "와", "과", "로", "에", "의", "만")


def contains_term(haystack: str, term: str) -> bool:
    """term 이 haystack 에 등장하는지 검사.

    - 라틴 문자 용어는 단어 경계 기준으로 비교한다 (red ⊄ credit).
    - 2글자 이하 한글 용어는 앞뒤가 한글이 아닐 때 인정하되, 앞에 알려진 수식어(남자·겨울·크롭 등)가
      붙거나 뒤에 조사가 붙은 경우도 인정한다 (#남자니트 ⊃ 니트, 헤라 ⊄ 헤라클레스, 크림 ⊄ 아이스크림).
    - 그 외 한글 용어는 띄어쓰기를 무시하고 부분 문자열로 비교한다.
    """
    if not term:
        return False
    h = norm(haystack)
    t = norm(term)
    if not t:
        return False
    if not HANGUL_RE.search(t):
        return re.search(rf"(?<![0-9a-z]){re.escape(t)}(?![0-9a-z])", h) is not None
    if len(t.replace(" ", "")) <= 2:
        for m in re.finditer(re.escape(t), h):
            before, after = h[: m.start()], h[m.end():]
            left_ok = not before or not HANGUL_RE.match(before[-1]) or _ends_with_prefix(before)
            right_ok = not after or not HANGUL_RE.match(after[0]) or _starts_with_particle(after)
            if left_ok and right_ok:
                return True
        return False
    return t.replace(" ", "") in h.replace(" ", "")


def _ends_with_prefix(before: str) -> bool:
    word = re.split(r"[^가-힣]", before)[-1]
    return any(word.endswith(p) and (len(word) == len(p) or _ends_with_prefix(word[: -len(p)])) for p in COMPOUND_PREFIXES)


def _starts_with_particle(after: str) -> bool:
    return any(after.startswith(p) and (len(after) == len(p) or not HANGUL_RE.match(after[len(p)])) for p in PARTICLES)


def bigrams(text: str) -> Counter:
    s = squash(text)
    if len(s) < 2:
        return Counter([s]) if s else Counter()
    return Counter(s[i : i + 2] for i in range(len(s) - 1))


def cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(a[k] * b.get(k, 0) for k in a)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def url_slug_text(url: str) -> str:
    """상품 상세 URL 경로에 들어 있는 사람이 읽을 수 있는 상품명 조각을 뽑는다.

    예) /product/시니어-울-블루종-자켓-로즈/123 → '시니어 울 블루종 자켓 로즈'
    """
    try:
        path = unquote(urlparse(url).path)
    except Exception:
        return ""
    best = ""
    for seg in path.split("/"):
        seg = re.sub(r"\.(html?|php|asp|jsp)$", "", seg)
        words = re.sub(r"[-_+]+", " ", seg).strip()
        if HANGUL_RE.search(words) and len(words) > len(best):
            best = words
    return best[:80]


def shorten(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def dedupe_words(text: str) -> str:
    seen: list[str] = []
    for w in text.split():
        if w.lower() not in [s.lower() for s in seen]:
            seen.append(w)
    return " ".join(seen)
