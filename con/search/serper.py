"""멀티 쇼핑몰 직접 검색 — Serper.dev Google Search + 판매 페이지 검증 (이메일 무료 2,500회, 카드 불필요).

무신사·29CM·W컨셉·SSF샵·롯데ON·하이버·KREAM·지그재그·에이블리·올리브영·브랜드 공식몰 등
여러 쇼핑몰의 **실제 상품 상세 페이지 URL**을 직접 찾아내고,
각 페이지의 JSON-LD / OpenGraph 메타(상품명·가격·대표 이미지·접속 상태)를 검증해 후보로 만든다.
문서: https://serper.dev
"""

from __future__ import annotations

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor

import requests

from .. import verify
from ..textutil import shorten
from .gemini_shop import PRICE_KRW_RE, _clean_title, _is_non_shop_host, _parse_page, _to_int

ENDPOINT = "https://google.serper.dev/search"
# 상품 상세가 아닌 게시판·리뷰·카테고리 목록 경로 제외
NON_PRODUCT_PATH_RE = re.compile(
    r"(/article/|/board/|/review/|/community/|/magazine/|/news/|/event/|/product/list\.html|/category/|/search\?)",
    re.IGNORECASE,
)
GENERIC_OG_TITLES = {
    "w concept", "[w concept]", "w컨셉", "무신사", "musinsa", "29cm", "쿠팡", "올리브영",
    "ssg.com", "롯데온", "lotteon", "지그재그", "에이블리", "쇼핑몰", "home", "로그인",
}


class SearchError(RuntimeError):
    pass


def _is_generic_title(title: str) -> bool:
    t = (title or "").strip().lower()
    return len(t) < 3 or t in GENERIC_OG_TITLES


def _search_organic(query: str, api_key: str, num: int = 12) -> list[dict]:
    try:
        r = requests.post(
            ENDPOINT,
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "gl": "kr", "hl": "ko", "num": max(1, min(num, 20))},
            timeout=10,
        )
    except requests.RequestException as e:
        raise SearchError("쇼핑 검색 서버에 연결하지 못했어요.") from e
    if r.status_code in (401, 403):
        raise SearchError("Serper 쇼핑 API 키 인증에 실패했어요 (키 확인 필요).")
    if r.status_code == 429:
        raise SearchError("쇼핑 검색 호출 한도를 넘었어요. 잠시 뒤 다시 시도해 주세요.")
    if not r.ok:
        raise SearchError(f"쇼핑 검색 오류 ({r.status_code}).")
    return r.json().get("organic") or []


def _inspect_organic(item: dict) -> dict | None:
    url = str(item.get("link") or "").strip()
    raw_title = str(item.get("title") or "").strip()
    snippet = str(item.get("snippet") or "").strip()
    from_exact = bool(item.get("_from_exact", True))
    if not url or not raw_title:
        return None
    if _is_non_shop_host(url) or NON_PRODUCT_PATH_RE.search(url):
        return None
    if verify.classify(url) == "blocked":
        return None

    final, status, body, ctype = verify.safe_fetch(url, timeout=5, max_bytes=320_000)
    if _is_non_shop_host(final) or NON_PRODUCT_PATH_RE.search(final):
        return None
    trust = verify.classify(final)
    if trust == "blocked" or status in (404, 410):
        return None

    parsed = _parse_page(body, final) if body and "html" in (ctype or "html").lower() else {}
    og_title = _clean_title(parsed.get("title") or "")
    serp_title = _clean_title(re.sub(r"\s*-\s*사이즈\s*&\s*후기.*$", "", raw_title))
    title = serp_title if _is_generic_title(og_title) else og_title
    if not title:
        title = shorten(raw_title, 90)

    price = parsed.get("price") or 0
    if not price:
        m = PRICE_KRW_RE.search(f"{raw_title} {snippet}")
        if m:
            price = _to_int(m.group(1))

    domain = verify.host_of(final)
    mall = verify.mall_label(final) or domain
    link_status = "ok" if status and status < 400 else "unknown"
    pid = hashlib.sha1(final.split("?")[0].encode("utf-8", errors="ignore")).hexdigest()[:12]
    return {
        "id": f"serper:{pid}",
        "title": title,
        "link": final,
        "image": parsed.get("image") or "",
        "price": price,
        "mall": mall,
        "brand": parsed.get("brand") or "",
        "maker": "",
        "category_path": "",
        "source": "멀티 쇼핑몰 검색",
        "link_status": link_status,
        "trust": trust,
        "domain": domain,
        "from_exact": from_exact,
        "search_context": f"{raw_title} {snippet} {domain}",
    }


def search(
    query: str,
    api_key: str,
    *,
    extra_query: str | None = None,
    has_exact: bool = False,
    num: int = 12,
) -> list[dict]:
    """여러 국내 쇼핑몰의 실제 상품 페이지를 검색하고 메타(이미지·가격·접속 상태)를 검증한다."""
    query_plan: list[tuple[str, bool]] = [(query, True)]
    if extra_query and extra_query != query:
        query_plan.append((f"{extra_query} 구매", False))
    elif not has_exact:
        query_plan.append((f"{query} 구매", True))

    raw_items: list[dict] = []
    seen_link: set[str] = set()
    for q, is_exact in query_plan[:2]:
        for it in _search_organic(q, api_key, num=num):
            link = str(it.get("link") or "").split("?")[0]
            if link and link not in seen_link:
                seen_link.add(link)
                raw_items.append({**it, "_from_exact": is_exact})

    if not raw_items:
        return []

    with ThreadPoolExecutor(max_workers=8) as pool:
        inspected = list(pool.map(_inspect_organic, raw_items[:18]))

    out: list[dict] = []
    seen_final: set[str] = set()
    for p in inspected:
        if not p:
            continue
        key = p["link"].split("?")[0]
        if key in seen_final:
            continue
        seen_final.add(key)
        out.append(p)
    return out
