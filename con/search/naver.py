"""네이버 쇼핑 검색 API (공식 Open API, 일 25,000회 무료).

문서: https://developers.naver.com/docs/serviceapi/search/shopping/shopping.md
"""

from __future__ import annotations

import requests

from ..textutil import strip_tags

ENDPOINT = "https://openapi.naver.com/v1/search/shop.json"


class SearchError(RuntimeError):
    pass


def search(query: str, client_id: str, client_secret: str, display: int = 40, sort: str = "sim") -> list[dict]:
    try:
        r = requests.get(
            ENDPOINT,
            params={
                "query": query,
                "display": max(1, min(display, 100)),
                "start": 1,
                "sort": sort,
                "exclude": "used:rental:cbshop",  # 중고·렌탈·해외직구 제외 (규칙)
            },
            headers={"X-Naver-Client-Id": client_id, "X-Naver-Client-Secret": client_secret},
            timeout=8,
        )
    except requests.RequestException as e:
        raise SearchError("쇼핑 검색 서버에 연결하지 못했어요.") from e
    if r.status_code == 401:
        raise SearchError("네이버 쇼핑 API 인증에 실패했어요 (키 확인 필요).")
    if r.status_code == 429:
        raise SearchError("쇼핑 검색 호출 한도를 넘었어요. 잠시 뒤 다시 시도해 주세요.")
    if not r.ok:
        raise SearchError(f"쇼핑 검색 오류 ({r.status_code}).")
    return [to_product(it) for it in r.json().get("items", [])]


def to_product(item: dict) -> dict:
    cats = [item.get(f"category{i}") or "" for i in range(1, 5)]
    try:
        price = int(item.get("lprice") or 0)
    except ValueError:
        price = 0
    return {
        "id": f"naver:{item.get('productId') or item.get('link')}",
        "title": strip_tags(item.get("title", "")),
        "link": item.get("link", ""),
        "image": item.get("image", ""),
        "price": price,
        "mall": item.get("mallName") or "",
        "brand": item.get("brand") or "",
        "maker": item.get("maker") or "",
        "category_path": " > ".join(c for c in cats if c),
        "source": "네이버 쇼핑",
    }
