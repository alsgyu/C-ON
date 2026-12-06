"""입력 파싱 · 링크 검증 · 텍스트 매칭 · 검색어 생성 · 점수 계산 단위 테스트 (네트워크 불필요)."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from con import imaging, rank, verify
from con.extract import build_query, normalize_clues
from con.lexicon import find_categories, find_colors, find_gender, find_malls, has_profile_link_hint
from con.origin import collect_links, display_title
from con.search import links as shortcut_links
from con.search.naver import to_product
from con.sources import detect_platform
from con.sources.youtube import parse_video_id
from con.textutil import contains_term, url_slug_text


# ------------------------------------------------------------------ 입력: 플랫폼 · 영상 ID
@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://www.youtube.com/watch?v=qmWAIDv9__8", ("qmWAIDv9__8", False)),
        ("https://youtu.be/qmWAIDv9__8?si=xyz", ("qmWAIDv9__8", False)),
        ("https://youtube.com/shorts/Gx4xZ8arB_o?si=abc", ("Gx4xZ8arB_o", True)),
        ("https://m.youtube.com/watch?v=qmWAIDv9__8&t=12s", ("qmWAIDv9__8", False)),
        ("https://www.youtube.com/embed/qmWAIDv9__8", ("qmWAIDv9__8", False)),
        ("youtube.com/shorts/Gx4xZ8arB_o", ("Gx4xZ8arB_o", True)),
        ("https://example.com/watch?v=qmWAIDv9__8", (None, False)),
        ("그냥 텍스트", (None, False)),
    ],
)
def test_parse_video_id(url, expected):
    assert parse_video_id(url) == expected


def test_detect_platform_marks_future_sources():
    assert detect_platform("https://youtu.be/qmWAIDv9__8") == "youtube"
    assert detect_platform("https://www.instagram.com/reel/abc/") == "instagram"
    assert detect_platform("https://www.tiktok.com/@a/video/1") == "tiktok"
    assert detect_platform("https://example.com") is None


# ------------------------------------------------------------------ 링크 검증 규칙
@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://smartstore.naver.com/abc/products/1", "approved"),
        ("https://www.musinsa.com/products/1", "approved"),
        ("https://www.oliveyoung.co.kr/store/goods/1", "approved"),
        ("https://haokan.co.kr/product/1", "unlisted"),
        ("http://192.168.0.1/shop", "blocked"),  # IP 직접 연결
        ("https://xn--80ak6aa92e.com/", "blocked"),  # 퓨니코드(유사 문자) 도메인
        ("javascript:alert(1)", "blocked"),
        ("ftp://shop.example.com/a", "blocked"),
        ("https://localhost/a", "blocked"),
    ],
)
def test_classify(url, expected):
    assert verify.classify(url) == expected


def test_safe_fetch_refuses_private_hosts(monkeypatch):
    """SSRF 방지: 사설·루프백·메타데이터 주소는 HTTP 요청 자체를 보내지 않는다."""
    def no_request(*args, **kwargs):
        raise AssertionError("내부망 주소로 요청을 보내면 안 됩니다")

    monkeypatch.setattr(verify.requests, "get", no_request)
    for url in ("http://127.0.0.1:8501/", "http://10.0.0.1/", "http://169.254.169.254/latest/meta-data/", "file:///etc/passwd"):
        final, status, body, _ = verify.safe_fetch(url, timeout=1)
        assert status is None and body is None
    assert verify.check_link("http://127.0.0.1/") == "unknown"


# ------------------------------------------------------------------ 텍스트 매칭
def test_contains_term_korean_boundaries():
    assert contains_term("빨간 가디건 코디", "가디건")
    assert contains_term("크롭가디건 추천", "가디건")  # 3글자 이상 한글은 붙여 써도 인정
    assert not contains_term("베스트 5", "베스")
    assert contains_term("Nike Air Force", "nike")
    assert not contains_term("snikers", "nike")  # 영문은 단어 경계
    assert not contains_term("트렌치코트를", "코트")
    assert contains_term("트렌치 코트", "코트")


@pytest.mark.parametrize(
    "text, term, expected",
    [
        ("#남자니트 #남자코디", "니트", True),  # 성별·계절 수식어가 붙은 해시태그
        ("겨울코트 추천", "코트", True),
        ("크롭니트를 샀어요", "니트", True),  # 조사
        ("블랙니트", "니트", True),  # 색상 수식어
        ("아이스크림 먹방", "크림", False),
        ("반바지 코디", "바지", False),
        ("카고팬츠 추천", "팬츠", False),
    ],
)
def test_contains_term_compound_hashtags(text, term, expected):
    assert contains_term(text, term) is expected


def test_gender_malls_and_profile_hint():
    assert find_gender("#남자가을코디 #남자니트") == "남성"
    assert find_gender("여친룩 데일리") == "여성"
    assert find_gender("가을 코디") is None
    assert find_malls("*큐레이터샵은 무신사 큐레이터 활동의 일환으로") == ["무신사"]
    assert find_malls("This is probably fine") == []  # 'ably' 는 단어 경계로만
    assert find_malls("KREAM 발매가") == ["KREAM"]
    assert has_profile_link_hint("소개드린 제품들은 프로필 링크에서 확인 가능합니다")


def test_shortcuts_put_mentioned_mall_first_and_encode_query():
    out = shortcut_links.shortcuts("남성 그린 니트", "패션", mentioned=["무신사"], gender="남성")
    names = [s["name"] for s in out]
    assert names[0] == "무신사" and out[0]["mentioned"]
    assert "올리브영" not in names  # 뷰티 전용몰 제외
    assert names.index("에이블리") > names.index("KREAM")  # 남성 검색이면 여성 중심몰은 뒤로
    assert "%EB%82%A8%EC%84%B1%20" in out[0]["url"]  # 공백은 %20
    beauty = [s["name"] for s in shortcut_links.shortcuts("롬앤 틴트", "뷰티")]
    assert beauty[0] == "올리브영" and "무신사" not in beauty


def test_lexicon_does_not_confuse_best_with_vest():
    assert "조끼" not in find_categories("인기상품 Best5 베스트 모음")
    assert "조끼" in find_categories("니트 조끼 코디")


def test_colors_and_slug():
    assert "레드" in find_colors("빨간 가디건")
    assert url_slug_text("https://shop.com/product/%EB%B8%8C%EC%9D%B4%EB%84%A5-%EA%B0%80%EB%94%94%EA%B1%B4/11690/")


# ------------------------------------------------------------------ 원본 링크 수집
def test_collect_links_uses_previous_line_as_label(ranked_video):
    links = collect_links(ranked_video)
    assert [lk["url"] for lk in links] == [
        "https://link.coupang.com/a/aaa", "https://link.coupang.com/a/bbb", "https://link.coupang.com/a/ccc",
    ]
    assert any("롬앤 더 쥬시" in lb for lb in links[1]["labels"])


def test_collect_links_merges_same_url(fashion_video):
    links = collect_links(fashion_video)
    cardigan = next(lk for lk in links if lk["url"].endswith("cardigan"))
    assert cardigan["labels"] == ["가디건(아이보리)", "가디건(레드)"]


def test_display_title_skips_link_guide_words(ranked_links):
    assert display_title(ranked_links[0]).startswith("1위 페리페라")
    assert display_title({"labels": ["구매링크"], "domain": "a.com"}) == "구매링크"
    assert display_title({"labels": [], "domain": "a.com", "page_title": "상품명"}) == "상품명"


# ------------------------------------------------------------------ 생성형 AI 결과 정규화 (환각 방지)
def test_normalize_clues_drops_unknown_link_ids_and_dedupes():
    raw = {
        "products": [
            {"label": "롬앤 쥬시 틴트", "brand": "롬앤", "product_name": "더 쥬시 래스팅 틴트", "category": "틴트",
             "colors": ["코랄"], "features": [], "materials": [], "queries": ["롬앤 쥬시 래스팅 틴트"],
             "confidence": 1.7, "origin_link_ids": ["L2", "L99"], "evidence": [{"source": "설명", "quote": "2위 롬앤"}]},
            {"label": "중복", "brand": "롬앤", "product_name": "", "category": "틴트", "colors": [], "features": [],
             "materials": [], "queries": ["롬앤 쥬시 래스팅 틴트"], "confidence": 0.4, "origin_link_ids": [], "evidence": []},
        ]
    }
    out = normalize_clues(raw, [{"id": "L1"}, {"id": "L2"}])
    assert len(out) == 1
    assert out[0]["origin_link_ids"] == ["L2"]  # 존재하지 않는 링크 ID 는 버린다
    assert out[0]["confidence"] == 1.0  # 범위 밖 값은 잘라낸다


@pytest.mark.parametrize(
    "product, expected",
    [
        ({"brand": "하오칸", "product_name": "미니멀 v넥 크롭 가디건", "colors": ["레드"], "category": "가디건"},
         "하오칸 미니멀 v넥 크롭 가디건 레드"),
        ({"brand": "", "product_name": "", "colors": ["빨간"], "category": "가디건", "features": ["브이넥"]},
         "브이넥 레드 가디건"),
        ({"brand": "롬앤", "product_name": "더 쥬시 래스팅 틴트", "colors": [], "category": "틴트"},
         "롬앤 더 쥬시 래스팅 틴트"),
        ({"brand": "", "product_name": "니트", "colors": ["그린"], "category": "니트", "gender": "남성"},
         "남성 그린 니트"),  # 제품명이 카테고리뿐이면 색상 + 카테고리, 성별은 앞에
        ({"brand": "", "product_name": "", "colors": ["핑크"], "category": "립틴트", "gender": "여성"},
         "핑크 립틴트"),  # 성별은 패션 의류·신발에만
    ],
)
def test_build_query(product, expected):
    assert build_query(product) == expected


# ------------------------------------------------------------------ 쇼핑 검색 결과 · 점수
NAVER_ITEM = {
    "title": "<b>롬앤</b> 더 쥬시 래스팅 <b>틴트</b> 5.5g",
    "link": "https://smartstore.naver.com/romand/products/1",
    "image": "https://shopping-phinf.pstatic.net/a.jpg",
    "lprice": "9900",
    "mallName": "롬앤 공식스토어",
    "productId": "123",
    "brand": "롬앤",
    "maker": "",
    "category1": "화장품/미용", "category2": "색조메이크업", "category3": "립메이크업", "category4": "립틴트",
}


def test_to_product_strips_tags():
    p = to_product(NAVER_ITEM)
    assert p["title"] == "롬앤 더 쥬시 래스팅 틴트 5.5g"
    assert p["price"] == 9900
    assert p["id"] == "naver:123"
    assert "립틴트" in p["category_path"]


def test_score_prefers_matching_brand_and_explains():
    clue = {"brand": "롬앤", "product_name": "더 쥬시 래스팅 틴트", "category": "틴트", "colors": [], "label": "롬앤 쥬시"}
    good = rank.score(clue, "롬앤 더 쥬시 래스팅 틴트", to_product(NAVER_ITEM))
    other = rank.score(clue, "롬앤 더 쥬시 래스팅 틴트", to_product({**NAVER_ITEM, "title": "페리페라 잉크 벨벳 틴트", "brand": "페리페라"}))
    assert good["score"] > other["score"]
    assert "브랜드 일치" in good["badges"]
    assert {b["signal"] for b in good["breakdown"]} == {"text", "brand", "category", "color", "image"}
    color = next(b for b in good["breakdown"] if b["signal"] == "color")
    assert color["value"] is None  # 단서에 색상이 없으면 색상 점수는 계산에서 빠진다
    image = next(b for b in good["breakdown"] if b["signal"] == "image")
    assert image["value"] is None  # 장면 이미지 비교를 안 하면 이미지 점수도 빠진다


def test_image_similarity_signal_reorders_visual_lookalikes():
    clue = {"brand": "", "product_name": "", "category": "니트", "colors": ["그린"], "label": "그린 니트"}
    a = to_product({**NAVER_ITEM, "title": "남성 그린 니트 스웨터", "brand": ""})
    b = to_product({**NAVER_ITEM, "title": "남성 그린 니트 스웨터 오버핏", "brand": ""})
    near = rank.score(clue, "남성 그린 니트", a, None, 0.82)
    far = rank.score(clue, "남성 그린 니트", b, None, 0.45)
    assert near["score"] > far["score"]
    assert "장면과 비슷한 모양" in near["badges"] and "장면과 비슷한 모양" not in far["badges"]
    assert near["image_sim"] == 0.82
    assert rank.image_score(0.45)[0] == 0.0 and rank.image_score(0.9)[0] == 1.0
    assert abs(sum(rank.WEIGHTS.values()) - 1.0) < 1e-9
    assert "이미지 유사 20%" in rank.weights_caption()


# ------------------------------------------------------------------ 이미지 색상
def _png(color, size=(60, 60), border=(255, 255, 255)) -> bytes:
    img = Image.new("RGB", size, border)
    img.paste(Image.new("RGB", (40, 40), color), (10, 10))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def test_dominant_colors_ignores_white_background():
    cols = imaging.dominant_colors(_png((200, 20, 30)), drop_background=True)
    assert cols and cols[0]["name"] == "레드"


def test_won_hides_zero_price():
    from con.ui import won

    assert won(12900) == "12,900원"
    assert won("0") == ""
    assert won(None) == ""


def test_rank_identifies_exact_product_via_search_context_and_prioritizes():
    clue = {"brand": "하오칸", "product_name": "미니멀 V넥 크롭 가디건", "category": "가디건", "colors": ["아이보리"], "label": "미니멀 V넥 크롭 가디건"}
    exact = {
        "id": "serper:1", "title": "미니멀 V넥 크롭 가디건 (winter ver.)", "link": "https://www.hiver.co.kr/products/1",
        "image": "", "price": 66900, "mall": "하이버", "brand": "", "maker": "", "category_path": "",
        "domain": "hiver.co.kr", "from_exact": True, "search_context": "하오칸 미니멀 V넥 크롭 가디건 hiver.co.kr",
    }
    similar = {
        "id": "serper:2", "title": "남성 아이보리 브이넥 크롭 니트 가디건", "link": "https://www.musinsa.com/products/2",
        "image": "", "price": 49000, "mall": "무신사", "brand": "타브랜드", "maker": "", "category_path": "",
        "domain": "musinsa.com", "from_exact": False, "search_context": "무신사 아이보리 가디건 musinsa.com",
    }
    r_exact = rank.score(clue, "하오칸 미니멀 v넥 크롭 가디건", exact)
    r_sim = rank.score(clue, "하오칸 미니멀 v넥 크롭 가디건", similar)
    assert r_exact["match_kind"] == "exact"
    assert r_sim["match_kind"] == "similar"
    assert r_exact["score"] > r_sim["score"]
