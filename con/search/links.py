"""쇼핑몰 검색 바로가기 (제안서 4번 '사용자 승인, 대체 경로: 수동 검색 유지').

AI 가 URL 을 만드는 것이 아니라, 승인된 쇼핑몰의 공식 검색 주소에 검색어만 넣는다.
쇼핑몰 내부 API 를 호출하거나 페이지를 긁어 오지 않는다: 사용자가 누르면 그 쇼핑몰의 검색 결과가 열릴 뿐이다.
"""

from __future__ import annotations

from urllib.parse import quote

# (이름, 검색 주소, 분야, 주 고객층) — 분야: all/패션/뷰티, 고객층: None(전체)/여성
SHORTCUTS: list[tuple[str, str, str, str | None]] = [
    ("무신사", "https://www.musinsa.com/search/goods?keyword={q}", "패션", None),
    ("KREAM", "https://kream.co.kr/search?keyword={q}", "패션", None),
    ("29CM", "https://www.29cm.co.kr/search?keyword={q}", "패션", None),
    ("W컨셉", "https://display.wconcept.co.kr/search?keyword={q}", "패션", None),
    ("에이블리", "https://mobile.a-bly.com/search/search-result?query={q}&search_type=DIRECT", "패션", "여성"),
    ("지그재그", "https://zigzag.kr/search?keyword={q}", "패션", "여성"),
    ("올리브영", "https://www.oliveyoung.co.kr/store/search/getSearchMain.do?query={q}", "뷰티", None),
    ("네이버쇼핑", "https://search.shopping.naver.com/search/all?query={q}", "all", None),
    ("쿠팡", "https://www.coupang.com/np/search?q={q}", "all", None),
]
MALL_NAMES = [name for name, *_ in SHORTCUTS]


def shortcuts(
    query: str,
    group: str | None = None,
    mentioned: list[str] | None = None,
    gender: str | None = None,
) -> list[dict]:
    """검색어를 넣은 쇼핑몰 검색 주소 목록.

    group: 제품 분야(패션/뷰티). 해당 분야 쇼핑몰과 종합몰만 남긴다.
    mentioned: 영상에서 언급된 쇼핑몰 — 맨 앞에 두고 '영상 언급' 표시를 붙인다.
    gender: '남성' 이면 여성 고객 중심 쇼핑몰(에이블리·지그재그)을 뒤로 보낸다.
    """
    q = quote(query, safe="")
    mentioned = mentioned or []
    out = []
    for order, (name, tpl, g, audience) in enumerate(SHORTCUTS):
        if not (g == "all" or group is None or g == group or name in mentioned):
            continue
        rank = 0 if name in mentioned else (2 if gender == "남성" and audience == "여성" else 1)
        out.append({"name": name, "url": tpl.format(q=q), "mentioned": name in mentioned, "_rank": (rank, order)})
    out.sort(key=lambda s: s.pop("_rank"))
    return out


def lens_url(image_url: str) -> str:
    """공개 이미지 주소로 Google 렌즈 이미지 검색을 연다 (업로드 이미지는 지원 안 함)."""
    return "https://lens.google.com/uploadbyurl?url=" + quote(image_url, safe="")
