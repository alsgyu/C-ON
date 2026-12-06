"""공용 테스트 데이터 — 네트워크 없이 재현 가능한 가상 영상·링크."""

from __future__ import annotations

import pytest

from con.config import Settings


@pytest.fixture
def ranked_video() -> dict:
    """'TOP 3' 형식의 뷰티 영상 (설명란에 순위·제품명·구매 링크)."""
    return {
        "platform": "youtube",
        "video_id": "abcdefghijk",
        "title": "요즘 제일 잘 나가는 틴트 TOP3 #틴트추천",
        "channel": "테스트채널",
        "description": (
            "영상 속 틴트 구매링크:\n"
            "1위 : 페리페라 잉크 더 에어리 벨벳 립틴트, 29 너지금무화과\n"
            "https://link.coupang.com/a/aaa\n"
            "2위 : 롬앤 더 쥬시 래스팅 틴트\n"
            "https://link.coupang.com/a/bbb\n"
            "3위 : 롬앤 베어 물 틴트\n"
            "https://link.coupang.com/a/ccc\n"
        ),
        "tags": [],
        "comments": [
            {"text": "2번째 틴트 색상 뭐예요?", "is_uploader": False, "likes": 3},
        ],
    }


@pytest.fixture
def ranked_links() -> list[dict]:
    """collect_links + analyze_links 를 거친 결과를 흉내 낸 링크 목록."""
    base = {"trust": "approved", "status": "ok", "domain": "coupang.com", "mall": "쿠팡", "source": "영상 설명",
            "page_title": "", "slug": "", "image": "", "price": ""}
    return [
        {**base, "id": "L1", "url": "https://link.coupang.com/a/aaa", "final_url": "https://www.coupang.com/vp/products/1",
         "labels": ["영상 속 틴트 구매링크", "1위 페리페라 잉크 더 에어리 벨벳 립틴트, 29 너지금무화과"]},
        {**base, "id": "L2", "url": "https://link.coupang.com/a/bbb", "final_url": "https://www.coupang.com/vp/products/2",
         "labels": ["2위 롬앤 더 쥬시 래스팅 틴트"]},
        {**base, "id": "L3", "url": "https://link.coupang.com/a/ccc", "final_url": "https://www.coupang.com/vp/products/3",
         "labels": ["3위 롬앤 베어 물 틴트"]},
    ]


@pytest.fixture
def fashion_video() -> dict:
    """한 브랜드 쇼핑몰 링크가 색상별로 달린 패션 쇼츠."""
    return {
        "platform": "youtube",
        "video_id": "Gx4xZ8arB_o",
        "title": "브이넥 가디건으로 4가지 코디! #남자코디",
        "channel": "하오칸",
        "description": (
            "착장 정보 링크 : https://vo.la/info\n"
            "가디건(아이보리) https://vo.la/cardigan\n"
            "가디건(레드) https://vo.la/cardigan\n"
            "첼시부츠(블랙) https://vo.la/boots\n"
        ),
        "tags": [],
        "comments": [],
    }


@pytest.fixture
def fashion_links() -> list[dict]:
    base = {"trust": "unlisted", "status": "ok", "domain": "haokan.co.kr", "mall": "", "source": "영상 설명",
            "image": "", "price": ""}
    return [
        {**base, "id": "L1", "url": "https://vo.la/info", "final_url": "https://haokan.co.kr/coordi/1",
         "labels": ["착장 정보 링크"], "page_title": "브이넥 가디건으로 4가지 코디", "slug": ""},
        {**base, "id": "L2", "url": "https://vo.la/cardigan", "final_url": "https://haokan.co.kr/product/2",
         "labels": ["가디건(아이보리)", "가디건(레드)"], "page_title": "미니멀 v넥 크롭 가디건", "slug": "", "status": "dead"},
        {**base, "id": "L3", "url": "https://vo.la/boots", "final_url": "https://haokan.co.kr/product/3",
         "labels": ["첼시부츠(블랙)"], "page_title": "RL 첼시 부츠", "slug": ""},
    ]


def make_settings(**over) -> Settings:
    values = dict(
        anthropic_api_key=None, claude_model="claude-opus-5-5", claude_effort="low",
        gemini_api_key=None, gemini_model="gemini-flash-latest", llm_provider="auto",
        naver_client_id=None, naver_client_secret=None, serper_api_key=None,
        enable_gemini_search=False, youtube_api_key=None,
        daily_ai_limit=300, session_ai_limit=30,
    )
    values.update(over)
    return Settings(**values)
