"""수동 검색 바로가기 (제안서 4번 '사용자 승인, 대체 경로: 수동 검색 유지').

AI 가 URL 을 만드는 것이 아니라, 승인된 쇼핑몰의 공식 검색 주소에 검색어만 넣는다.
"""

from __future__ import annotations

from urllib.parse import quote, quote_plus

SHORTCUTS = [
    ("네이버쇼핑", "https://search.shopping.naver.com/search/all?query={q}", "all"),
    ("무신사", "https://www.musinsa.com/search/goods?keyword={q}", "패션"),
    ("29CM", "https://www.29cm.co.kr/search?keyword={q}", "패션"),
    ("W컨셉", "https://display.wconcept.co.kr/search?keyword={q}", "패션"),
    ("올리브영", "https://www.oliveyoung.co.kr/store/search/getSearchMain.do?query={q}", "뷰티"),
    ("쿠팡", "https://www.coupang.com/np/search?q={q}", "all"),
]


def shortcuts(query: str, group: str | None = None) -> list[dict]:
    q = quote_plus(query)
    out = []
    for name, tpl, g in SHORTCUTS:
        if g == "all" or group is None or g == group:
            out.append({"name": name, "url": tpl.format(q=q)})
    return out


def lens_url(image_url: str) -> str:
    """공개 이미지 주소로 Google 렌즈 이미지 검색을 연다 (업로드 이미지는 지원 안 함)."""
    return "https://lens.google.com/uploadbyurl?url=" + quote(image_url, safe="")
