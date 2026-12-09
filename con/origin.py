"""See-Origin: 크리에이터가 영상 설명·자기 댓글에 직접 남긴 링크를 찾아 검증한다.

단축 URL 은 최종 목적지까지 따라가 도메인을 확인하고, 상품 페이지의 공개 메타
정보(og:title, og:image)를 읽어 '원본 출처' 카드로 보여 준다.
"""

from __future__ import annotations

import html
import re
from concurrent.futures import ThreadPoolExecutor

from . import verify
from .textutil import extract_urls, shorten, url_slug_text

LABEL_NOISE_RE = re.compile(r"(<-|->|👉|👈|⬇️|⬆️|▶|►|:|：|\|)+")
EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F900-\U0001F9FF⭐⬆↔-↪️]+"
)
META_RE = re.compile(r"<meta\s+[^>]*>", re.IGNORECASE)
ATTR_RE = re.compile(r'([a-zA-Z:_-]+)\s*=\s*("([^"]*)"|\'([^\']*)\')')
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
PRICE_LINE_RE = re.compile(r"^(가격|정가|판매가|할인가)?\s*[0-9,]+\s*원?$|^가격")
GENERIC_LINK_RE = re.compile(r"(영상 속 )?(제품 |상품 )?(구매|구입)?\s*(링크|바로가기|정보|클릭|보기)")
GENERIC_TITLES = {"쇼핑몰 제목", "쇼핑몰", "home", "index", "welcome", "untitled", "로그인", "login", "error", "404"}


def _clean_label(text: str) -> str:
    text = EMOJI_RE.sub(" ", text)
    text = LABEL_NOISE_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip(" -·•*")
    return shorten(text, 60)


def collect_links(video: dict, limit: int = 25) -> list[dict]:
    """설명란 각 줄과 댓글(채널 주인 우선, 승인 쇼핑몰 댓글 링크 포함)에서 URL 과 문맥(라벨)을 모은다."""
    found: dict[str, dict] = {}

    def add(url: str, context: str, source: str) -> None:
        before, _, after = context.partition(url)
        label = _clean_label(before) or _clean_label(after)
        if url in found:
            if label and label not in found[url]["labels"]:
                found[url]["labels"].append(label)
            return
        if len(found) >= limit:
            return
        found[url] = {"url": url, "labels": [label] if label else [], "source": source}

    def scan(text: str, source: str, approved_only: bool = False) -> None:
        context = ""  # 링크만 있는 줄이면 바로 앞의 설명 줄을 라벨로 쓴다 ("1위 제품명 / 링크 : https://…")
        for line in (text or "").splitlines():
            urls = extract_urls(line)
            if not urls:
                cleaned = _clean_label(line)
                if cleaned and not PRICE_LINE_RE.match(cleaned) and len(cleaned) > 2:
                    context = line
                continue
            for url in urls:
                if approved_only and verify.classify(url) != "approved":
                    continue
                before, _, after = line.partition(url)
                own = _clean_label(before) or _clean_label(after)
                if not own or GENERIC_LINK_RE.fullmatch(own):
                    add(url, f"{context} {url}" if context else line, source)
                else:
                    add(url, line, source)

    scan(video.get("description") or "", "영상 설명")
    for c in video.get("comments") or []:
        if c.get("is_uploader"):
            scan(c["text"], "채널 주인 댓글")
    for c in video.get("comments") or []:
        if not c.get("is_uploader"):
            scan(c["text"], "댓글 링크", approved_only=True)
    return list(found.values())


def _parse_meta(body: bytes) -> dict:
    text = body.decode("utf-8", errors="ignore")
    meta: dict[str, str] = {}
    for tag in META_RE.findall(text):
        attrs = {m.group(1).lower(): (m.group(3) if m.group(3) is not None else m.group(4)) for m in ATTR_RE.finditer(tag)}
        key = attrs.get("property") or attrs.get("name")
        if key and "content" in attrs and key.lower() not in meta:
            meta[key.lower()] = html.unescape(attrs["content"]).strip()
    if "og:title" not in meta:
        m = TITLE_RE.search(text)
        if m:
            meta["og:title"] = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
    return meta


def _inspect(item: dict) -> dict | None:
    final, status, body, ctype = verify.safe_fetch(item["url"], timeout=6, max_bytes=400_000)
    if verify.is_non_shop(final) or (verify.is_shortener(final) and status is None):
        return None
    trust = verify.classify(final)
    meta = _parse_meta(body) if body and "html" in (ctype or "html") else {}
    image = meta.get("og:image") or ""
    if image and not image.startswith("http"):
        image = ""
    price = meta.get("product:price:amount") or meta.get("og:price:amount") or ""
    return {
        **item,
        "id": "",
        "final_url": final,
        "domain": verify.host_of(final),
        "mall": verify.mall_label(final),
        "trust": trust,
        "status": "ok" if status and status < 400 else ("dead" if status in (404, 410) else "unknown"),
        "page_title": shorten(meta.get("og:title", ""), 90),
        "image": image if trust != "blocked" else "",
        "price": (lambda d: d if d.strip("0") else "")(re.sub(r"[^0-9]", "", price)),
        "slug": url_slug_text(final),
    }


def analyze_links(video: dict) -> list[dict]:
    items = collect_links(video)
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_inspect, items))
    out = [r for r in results if r]
    # 같은 최종 페이지로 가는 단축 링크는 하나로 합친다
    merged: dict[str, dict] = {}
    for r in out:
        key = r["final_url"].split("?")[0]
        if key in merged:
            for lb in r["labels"]:
                if lb not in merged[key]["labels"]:
                    merged[key]["labels"].append(lb)
        else:
            merged[key] = r
    links = list(merged.values())
    # 여러 페이지가 같은 제목을 쓰면(쇼핑몰 기본 제목 등) 상품 정보로 보지 않는다
    title_count: dict[str, int] = {}
    for lk in links:
        title_count[lk["page_title"]] = title_count.get(lk["page_title"], 0) + 1
    for lk in links:
        t = lk["page_title"]
        if t and (title_count[t] >= 3 or t.lower() in GENERIC_TITLES or len(t) < 3):
            lk["page_title"] = ""
    for i, link in enumerate(links, 1):
        link["id"] = f"L{i}"
    return links


LINK_GUIDE_RE = re.compile(r"(링크|바로가기|더보기|클릭)")


def display_title(link: dict) -> str:
    """카드 제목: 판매 페이지 제목 → 주소 속 상품명 → 안내 문구가 아닌 영상 속 표기 → 도메인 순."""
    if link.get("page_title") or link.get("slug"):
        return link.get("page_title") or link.get("slug")
    labels = link.get("labels") or []
    specific = [lb for lb in labels if not LINK_GUIDE_RE.search(lb)]
    return (specific or labels or [link.get("domain", "")])[0]


def link_text(link: dict) -> str:
    """추출·매칭에 쓰일 링크의 텍스트 요약."""
    parts = [" / ".join(link["labels"]), link.get("page_title", ""), link.get("slug", "")]
    return " | ".join(p for p in parts if p)
