"""멀티 쇼핑몰 직접 검색 — Serper.dev Google Search + Google Images 썸네일 결합.

무신사·29CM·W컨셉·SSF샵·롯데ON·하이버·KREAM·지그재그·에이블리·올리브영·브랜드 공식몰 등
여러 쇼핑몰의 **실제 상품 상세 페이지 URL**을 직접 찾아내고,
1) 웹 검색(/search) + 이미지 검색(/images)을 병렬 실행해 해외 클라우드 IP에서 쇼핑몰이 HTML을
   차단하더라도 Google CDN(gstatic.com) 실제 상품 썸네일을 100% 확보한다.
2) 각 페이지의 JSON-LD / OpenGraph 메타(상품명·가격·대표 이미지·접속 상태)를 검증해 후보로 만든다.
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
IMAGES_ENDPOINT = "https://google.serper.dev/images"

NON_PRODUCT_PATH_RE = re.compile(
    r"(/article/|/board/|/review/|/community/|/magazine/|/news/|/event/|/snap/|/product/list\.html|/category/|/search\?)",
    re.IGNORECASE,
)
GENERIC_OG_TITLES = {
    "w concept", "[w concept]", "w컨셉", "무신사", "musinsa", "29cm", "쿠팡", "올리브영",
    "ssg.com", "롯데온", "lotteon", "지그재그", "에이블리", "쇼핑몰", "쇼핑몰 제목", "home", "로그인",
}


class SearchError(RuntimeError):
    pass


def _is_generic_title(title: str) -> bool:
    t = (title or "").strip().lower()
    return len(t) < 3 or t in GENERIC_OG_TITLES


def _norm_url(url: str) -> str:
    return str(url or "").split("?")[0].rstrip("/")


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


def _search_images(query: str, api_key: str, num: int = 12) -> list[dict]:
    """Google 이미지 검색으로 실제 쇼핑몰 상품 링크와 gstatic.com 썸네일을 함께 확보한다."""
    try:
        r = requests.post(
            IMAGES_ENDPOINT,
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "gl": "kr", "hl": "ko", "num": max(1, min(num, 20))},
            timeout=10,
        )
        if not r.ok:
            return []
        return r.json().get("images") or []
    except requests.RequestException:
        return []


def _inspect_organic(item: dict) -> dict | None:
    url = str(item.get("link") or "").strip()
    raw_title = str(item.get("title") or "").strip()
    snippet = str(item.get("snippet") or "").strip()
    fallback_thumb = str(item.get("_thumb") or "").strip()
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

    # 해외 클라우드 IP에서 쇼핑몰이 403 차단하면 og:image 가 비므로 Google CDN 썸네일로 보강한다
    image = parsed.get("image") or fallback_thumb

    domain = verify.host_of(final)
    mall = verify.mall_label(final) or domain
    link_status = "ok" if status and status < 400 else "unknown"
    pid = hashlib.sha1(_norm_url(final).encode("utf-8", errors="ignore")).hexdigest()[:12]
    return {
        "id": f"serper:{pid}",
        "title": title,
        "link": final,
        "image": image,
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
    model_query: str | None = None,
    has_exact: bool = False,
    num: int = 12,
) -> list[dict]:
    """여러 국내 쇼핑몰의 실제 상품 페이지와 실제 상품 썸네일을 병렬로 확보하고 검증한다."""
    query_plan: list[tuple[str, bool]] = [(query, True)]
    if model_query and model_query.lower() != query.lower():
        # 브랜드 표기 불일치·혼동 시에도 고유 모델명·품번으로 동일 제품을 놓치지 않는다
        query_plan.append((model_query, True))
    if extra_query and extra_query.lower() not in {q.lower() for q, _ in query_plan}:
        query_plan.append((f"{extra_query} 구매", False))
    elif not has_exact and len(query_plan) == 1:
        query_plan.append((f"{query} 구매", True))

    img_queries = [query]
    if extra_query and extra_query.lower() != query.lower():
        img_queries.append(extra_query)

    # 웹 검색 + 이미지 검색을 병렬 실행해 속도와 썸네일 확보율을 동시에 끌어올린다
    organic_batches: list[tuple[bool, list[dict]]] = []
    image_batches: list[tuple[bool, list[dict]]] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        org_futs = [(is_ex, pool.submit(_search_organic, q, api_key, num)) for q, is_ex in query_plan[:2]]
        img_futs = [(i == 0 and has_exact, pool.submit(_search_images, q, api_key, num)) for i, q in enumerate(img_queries[:2])]
        for is_ex, f in org_futs:
            organic_batches.append((is_ex, f.result()))
        for is_ex, f in img_futs:
            image_batches.append((is_ex, f.result()))

    # URL 기준 Google CDN 썸네일 맵 구성 + 이미지 검색에서 새로 발견한 쇼핑몰 상품 페이지도 합친다
    thumb_by_url: dict[str, str] = {}
    img_extras: list[dict] = []
    for is_ex, imgs in image_batches:
        for it in imgs:
            link = str(it.get("link") or "").strip()
            thumb = str(it.get("thumbnailUrl") or it.get("imageUrl") or "").strip()
            if not link or not thumb:
                continue
            key = _norm_url(link)
            if key not in thumb_by_url:
                thumb_by_url[key] = thumb
            if not _is_non_shop_host(link) and not NON_PRODUCT_PATH_RE.search(link) and verify.classify(link) != "blocked":
                img_extras.append(
                    {
                        "link": link,
                        "title": str(it.get("title") or "").strip(),
                        "snippet": "",
                        "_thumb": thumb,
                        "_from_exact": is_ex,
                    }
                )

    raw_items: list[dict] = []
    seen_link: set[str] = set()
    for is_ex, items in organic_batches:
        for it in items:
            link = str(it.get("link") or "").strip()
            key = _norm_url(link)
            if key and key not in seen_link:
                seen_link.add(key)
                raw_items.append({**it, "_from_exact": is_ex, "_thumb": thumb_by_url.get(key, "")})

    # 이미지 검색에서만 잡힌 실제 쇼핑몰 상품 페이지(무신사·하이버·공식몰 등) 보강
    for it in img_extras:
        key = _norm_url(it["link"])
        if key and key not in seen_link:
            seen_link.add(key)
            raw_items.append(it)

    if not raw_items:
        return []

    with ThreadPoolExecutor(max_workers=8) as pool:
        inspected = list(pool.map(_inspect_organic, raw_items[:20]))

    out: list[dict] = []
    seen_final: set[str] = set()
    for p in inspected:
        if not p:
            continue
        key = _norm_url(p["link"])
        if key in seen_final:
            continue
        seen_final.add(key)
        out.append(p)
    return out
