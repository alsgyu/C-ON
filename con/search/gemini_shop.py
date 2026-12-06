"""멀티 쇼핑몰 검색 — Gemini Google Search Grounding + 판매 페이지 메타 검증.

네이버 쇼핑 API 키가 없을 때 GEMINI_API_KEY 하나로 무신사·29CM·W컨셉·KREAM·지그재그·
에이블리·올리브영·쿠팡·브랜드 공식몰 등 여러 쇼핑몰의 실제 판매 페이지를 찾는다.

환각 방지 원칙:
- AI 텍스트에 적힌 URL 은 절대 사용하지 않는다.
- Google 검색 엔진이 직접 돌려준 `groundingMetadata.groundingChunks[].web.uri` 만 사용한다.
- 각 링크는 `verify.safe_fetch` 로 리다이렉트·공인 IP·HTTP 상태를 검증하고,
  실제 상품 페이지의 JSON-LD / OpenGraph 메타(제목·가격·대표 이미지)를 읽어 후보로 만든다.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin

import requests

from .. import verify
from ..textutil import shorten

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
FALLBACK_MODEL = "gemini-2.5-flash"

META_RE = re.compile(r"<meta\s+[^>]*>", re.IGNORECASE)
ATTR_RE = re.compile(r'([a-zA-Z:_-]+)\s*=\s*("([^"]*)"|\'([^\']*)\')')
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
JSONLD_RE = re.compile(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.IGNORECASE | re.DOTALL)
PRICE_KRW_RE = re.compile(r"([1-9][0-9]{0,2}(?:,[0-9]{3})+)\s*원")

# 상품이 아닌 일반 정보/커뮤니티/위키 도메인 제외
EXTRA_NON_SHOP = {
    "namu.wiki", "wikipedia.org", "tistory.com", "velog.io", "brunch.co.kr",
    "dcinside.com", "fmkorea.com", "theqoo.net", "instiz.net", "ppomppu.co.kr",
    "clien.net", "ruliweb.com", "reddit.com", "pinterest.com", "naver.me",
    "kin.naver.com", "news.naver.com", "post.naver.com", "m.blog.naver.com",
    "search.naver.com", "google.com", "google.co.kr", "vertexaisearch.cloud.google.com",
}
MALL_SUFFIX_RE = re.compile(
    r"\s*[-|·:]\s*(무신사|MUSINSA|29CM|W컨셉|W\s*CONCEPT|KREAM|크림|쿠팡|올리브영|지그재그|에이블리|SSG|네이버\s*쇼핑|스마트스토어).*$",
    re.IGNORECASE,
)


class SearchError(RuntimeError):
    pass


def _is_non_shop_host(url: str) -> bool:
    if verify.is_non_shop(url):
        return True
    host = verify.host_of(url)
    return any(host == d or host.endswith("." + d) for d in EXTRA_NON_SHOP)


def _to_int(value) -> int:
    if isinstance(value, (int, float)):
        return int(value) if value > 0 else 0
    digits = re.sub(r"[^0-9]", "", str(value or ""))
    if not digits:
        return 0
    try:
        n = int(digits)
        return n if 500 <= n <= 50_000_000 else 0
    except ValueError:
        return 0


def _extract_jsonld_product(text: str) -> dict:
    """HTML 의 JSON-LD 에서 Product 스키마(상품명·브랜드·가격·이미지)를 추출한다."""
    for raw in JSONLD_RE.findall(text):
        try:
            data = json.loads(raw.strip())
        except Exception:
            continue
        nodes = data if isinstance(data, list) else [data]
        expanded: list[dict] = []
        for node in nodes:
            if isinstance(node, dict):
                if isinstance(node.get("@graph"), list):
                    expanded.extend(x for x in node["@graph"] if isinstance(x, dict))
                else:
                    expanded.append(node)
        for node in expanded:
            t = node.get("@type")
            types = t if isinstance(t, list) else [t]
            if not any(str(x).lower() == "product" for x in types if x):
                continue
            brand = node.get("brand")
            if isinstance(brand, dict):
                brand = brand.get("name") or ""
            image = node.get("image")
            if isinstance(image, list):
                image = image[0] if image else ""
            if isinstance(image, dict):
                image = image.get("url") or ""
            offers = node.get("offers")
            if isinstance(offers, list):
                offers = offers[0] if offers else {}
            price = 0
            if isinstance(offers, dict):
                price = _to_int(offers.get("price") or offers.get("lowPrice") or offers.get("highPrice"))
            return {
                "title": html.unescape(str(node.get("name") or "")).strip(),
                "brand": html.unescape(str(brand or "")).strip(),
                "image": str(image or "").strip(),
                "price": price,
            }
    return {}


def _parse_page(body: bytes, base_url: str) -> dict:
    text = body.decode("utf-8", errors="ignore")
    meta: dict[str, str] = {}
    for tag in META_RE.findall(text):
        attrs = {
            m.group(1).lower(): (m.group(3) if m.group(3) is not None else m.group(4))
            for m in ATTR_RE.finditer(tag)
        }
        key = attrs.get("property") or attrs.get("name")
        if key and "content" in attrs and key.lower() not in meta:
            meta[key.lower()] = html.unescape(attrs["content"]).strip()

    ld = _extract_jsonld_product(text)
    title = ld.get("title") or meta.get("og:title") or ""
    if not title:
        m = TITLE_RE.search(text)
        if m:
            title = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()

    image = ld.get("image") or meta.get("og:image") or meta.get("twitter:image") or ""
    if image:
        image = urljoin(base_url, image)
        if not image.startswith(("http://", "https://")):
            image = ""

    price = (
        ld.get("price")
        or _to_int(meta.get("product:price:amount") or meta.get("og:price:amount"))
    )
    if not price:
        desc = " ".join([title, meta.get("og:description", ""), meta.get("description", "")])
        m = PRICE_KRW_RE.search(desc)
        if m:
            price = _to_int(m.group(1))

    return {
        "title": title,
        "brand": ld.get("brand") or meta.get("product:brand") or "",
        "image": image,
        "price": price,
    }


def _clean_title(title: str) -> str:
    title = MALL_SUFFIX_RE.sub("", (title or "").strip()).strip(" -|·:")
    return shorten(re.sub(r"\s+", " ", title), 90)


def _inspect_chunk(chunk: dict) -> dict | None:
    uri = chunk.get("uri") or ""
    raw_title = (chunk.get("title") or "").strip()
    if not uri:
        return None
    final, status, body, ctype = verify.safe_fetch(uri, timeout=6, max_bytes=350_000)
    if _is_non_shop_host(final):
        return None
    trust = verify.classify(final)
    if trust == "blocked":
        return None
    if status in (404, 410):
        return None

    parsed = _parse_page(body, final) if body and "html" in (ctype or "html").lower() else {}
    title = _clean_title(parsed.get("title") or raw_title)
    if not title or len(title) < 2:
        return None

    mall = verify.mall_label(final) or verify.host_of(final)
    link_status = "ok" if status and status < 400 else "unknown"
    pid = hashlib.sha1(final.encode("utf-8", errors="ignore")).hexdigest()[:12]
    return {
        "id": f"web:{pid}",
        "title": title,
        "link": final,
        "image": parsed.get("image") or "",
        "price": parsed.get("price") or 0,
        "mall": mall,
        "brand": parsed.get("brand") or "",
        "maker": "",
        "category_path": "",
        "source": "멀티 쇼핑몰 검색",
        "link_status": link_status,
        "trust": trust,
        "domain": verify.host_of(final),
    }


def _request_grounding(prompt: str, api_key: str, model: str) -> requests.Response:
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.1},
    }
    try:
        return requests.post(
            ENDPOINT.format(model=model),
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=body,
            timeout=30,
        )
    except requests.RequestException as e:
        raise SearchError("멀티 쇼핑몰 검색 서버에 연결하지 못했어요.") from e


def search(
    query: str,
    api_key: str,
    model: str = "gemini-flash-latest",
    *,
    extra_query: str | None = None,
    clue: dict | None = None,
    limit: int = 15,
) -> list[dict]:
    """Google Search Grounding 으로 여러 국내 쇼핑몰의 실제 판매 페이지를 찾고 검증한다."""
    clue = clue or {}
    cat = clue.get("category") or ""
    brand = clue.get("brand") or ""
    colors = ", ".join(clue.get("colors") or [])
    extra_line = f"\n- 유사 스타일 보조 검색어: {extra_query}" if extra_query and extra_query != query else ""
    detail = " / ".join(x for x in [brand, cat, colors] if x)
    prompt = (
        f"한국 온라인 쇼핑몰에서 아래 제품을 실제로 구매할 수 있는 상품 상세 페이지를 최대한 다양하게 찾아 주세요.\n"
        f"- 핵심 검색어: {query}{extra_line}\n"
        + (f"- 제품 정보: {detail}\n" if detail else "")
        + "무신사, 29CM, W컨셉, KREAM, 지그재그, 에이블리, 올리브영, 쿠팡, 네이버 스마트스토어, 공식 브랜드몰 등에서 "
        "같거나 가장 비슷한 실제 판매 상품을 여러 쇼핑몰에 걸쳐 찾아 상품명·쇼핑몰·가격을 정리해 주세요. "
        "블로그·유튜브·뉴스 글은 제외하고 실제 구매 가능한 상품 페이지를 우선 검색하세요."
    )

    r = _request_grounding(prompt, api_key, model)
    if not r.ok and r.status_code in (400, 404) and model != FALLBACK_MODEL:
        r = _request_grounding(prompt, api_key, FALLBACK_MODEL)

    if r.status_code in (401, 403):
        raise SearchError("Gemini API 키 인증에 실패했어요 (키 확인 필요).")
    if r.status_code == 429:
        raise SearchError("쇼핑 검색 호출 한도를 넘었어요. 잠시 뒤 다시 시도해 주세요.")
    if not r.ok:
        raise SearchError(f"멀티 쇼핑몰 검색 오류 ({r.status_code}).")

    data = r.json()
    cand = (data.get("candidates") or [{}])[0]
    meta = cand.get("groundingMetadata") or {}
    raw_chunks = meta.get("groundingChunks") or []

    chunks: list[dict] = []
    seen_uri: set[str] = set()
    for ch in raw_chunks:
        web = ch.get("web") or {}
        uri = web.get("uri") or ""
        if uri and uri not in seen_uri:
            seen_uri.add(uri)
            chunks.append({"uri": uri, "title": web.get("title") or ""})

    if not chunks:
        return []

    with ThreadPoolExecutor(max_workers=8) as pool:
        inspected = list(pool.map(_inspect_chunk, chunks[: max(limit * 2, 20)]))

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
        if len(out) >= limit:
            break
    return out
