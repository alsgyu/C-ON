"""규칙 기반 추출 · AI 대체 경로 · 쇼핑 후보 규칙 필터 테스트 (외부 API 는 가짜 함수로 대체)."""

from __future__ import annotations

from con import pipeline
from con.extract import llm, rules

from .conftest import make_settings


# ------------------------------------------------------------------ 규칙 기반 추출
def test_rules_keeps_ranked_products_separate_and_in_order(ranked_video, ranked_links):
    out = rules.extract(ranked_video, ranked_links)
    labels = [p["label"] for p in out["products"]]
    assert labels[:3] == [
        "페리페라 잉크 더 에어리 벨벳 립틴트, 29 너지금무화과",
        "롬앤 더 쥬시 래스팅 틴트",
        "롬앤 베어 물 틴트",
    ]
    # 같은 브랜드(롬앤)라도 제품명이 다르면 합치지 않는다
    assert out["products"][1]["origin_link_ids"] == ["L2"]
    assert out["products"][2]["origin_link_ids"] == ["L3"]


def test_rules_drops_link_guide_lines_from_evidence(ranked_video, ranked_links):
    out = rules.extract(ranked_video, ranked_links)
    quotes = [e["quote"] for e in out["products"][0]["evidence"] if e["source"] == "설명"]
    assert all(q.strip(" :") != "영상 속 틴트 구매링크" for q in quotes)


def test_rules_memo_product_comes_first_and_merges(ranked_video, ranked_links):
    out = rules.extract(ranked_video, ranked_links, memo="롬앤 베어 물 틴트")
    first = out["products"][0]
    assert first["label"] == "롬앤 베어 물 틴트"
    assert "L3" in first["origin_link_ids"]  # 메모와 같은 제품의 원본 링크가 붙는다
    assert any(e["source"] == "사용자 메모" for e in first["evidence"])
    # 메모 때문에 다른 롬앤 제품이 사라지지 않는다
    assert "롬앤 더 쥬시 래스팅 틴트" in [p["label"] for p in out["products"]]


def test_rules_fashion_title_category_first_and_color_memo(fashion_video, fashion_links):
    out = rules.extract(fashion_video, fashion_links)
    assert out["products"][0]["category"] == "가디건"
    red = rules.extract(fashion_video, fashion_links, memo="빨간 가디건")["products"][0]
    assert red["category"] == "가디건" and red["colors"][0] == "레드"
    assert "레드" in red["queries"][0]


def test_rules_no_clues_message():
    video = {"title": "오늘의 브이로그", "description": "산책했어요", "comments": []}
    out = rules.extract(video, [])
    assert out["products"] == []
    assert "메모" in out["summary"]


# ------------------------------------------------------------------ AI 실패 시 규칙 기반 대체
def test_extract_clues_falls_back_when_ai_fails(monkeypatch, ranked_video, ranked_links):
    def boom(*args, **kwargs):
        raise llm.ExtractionError("AI 서비스 응답이 늦어요.")

    monkeypatch.setattr(llm, "extract_with_claude", boom)
    res = pipeline.extract_clues(ranked_video, ranked_links, "", None, "대표 썸네일", make_settings(anthropic_api_key="test"))
    assert res["engine"] == "rules"
    assert "규칙 기반" in res["fallback_reason"]
    assert res["products"]


def test_extract_clues_uses_ai_result_and_filters_links(monkeypatch, ranked_video, ranked_links):
    raw = {
        "summary": "틴트 3종",
        "notes": "",
        "products": [
            {"label": "롬앤 베어 물 틴트", "brand": "롬앤", "product_name": "베어 물 틴트", "category": "틴트",
             "colors": [], "features": ["물광"], "materials": [], "queries": ["롬앤 베어 물 틴트"],
             "confidence": 0.8, "origin_link_ids": ["L3", "L404"], "evidence": [{"source": "설명", "quote": "3위"}]},
        ],
    }
    monkeypatch.setattr(llm, "extract_with_claude", lambda *a, **k: raw)
    res = pipeline.extract_clues(ranked_video, ranked_links, "", None, "대표 썸네일", make_settings(anthropic_api_key="test"))
    assert res["engine"] == "claude"
    assert res["products"][0]["origin_link_ids"] == ["L3"]
    assert res["fallback_reason"] is None


def test_rules_engine_when_no_keys(ranked_video, ranked_links):
    res = pipeline.extract_clues(ranked_video, ranked_links, "", None, "대표 썸네일", make_settings())
    assert res["engine"] == "rules" and res["fallback_reason"] is None


# ------------------------------------------------------------------ 쇼핑 후보 규칙 필터
def _item(pid, title, price, link="https://smartstore.naver.com/s/products/1", mall="공식몰", brand="롬앤"):
    return {"id": f"naver:{pid}", "title": title, "link": link, "image": "", "price": price, "mall": mall,
            "brand": brand, "maker": "", "category_path": "화장품/미용 > 립틴트", "source": "네이버 쇼핑"}


def test_find_candidates_rule_filters(monkeypatch):
    items = [
        _item(1, "롬앤 더 쥬시 래스팅 틴트", 9900),
        _item(2, "롬앤 더 쥬시 래스팅 틴트", 9900),  # 같은 몰·같은 제목 → 중복
        _item(3, "롬앤 쥬시 틴트 품절", 8000),  # 품절 표기
        _item(4, "롬앤 쥬시 틴트 가격문의", 0),  # 가격 정보 없음
        _item(5, "롬앤 쥬시 틴트", 9000, link="http://10.0.0.8/a"),  # IP 직접 링크
        _item(6, "롬앤 더 쥬시 래스팅 틴트 리뉴얼", 11000, mall="다른몰", link="https://www.oliveyoung.co.kr/x"),
        _item(7, "롬앤 쥬시 틴트", 7000, mall="사라진몰", link="https://gone.example.com/x"),
    ]
    calls = []

    def fake_search(query, *args, **kwargs):
        calls.append(query)  # 결과가 8개 미만이면 보조 검색어로 한 번 더 찾는다
        return [dict(i) for i in items] if len(calls) == 1 else []

    monkeypatch.setattr(pipeline.naver, "search", fake_search)
    monkeypatch.setattr(pipeline, "_image_colors", lambda url: [])
    monkeypatch.setattr(pipeline.verify, "check_link", lambda url: "dead" if "gone" in url else "ok")

    clue = {"brand": "롬앤", "product_name": "더 쥬시 래스팅 틴트", "category": "틴트", "colors": [], "queries": ["롬앤 쥬시"]}
    res = pipeline.find_candidates(clue, "롬앤 더 쥬시 래스팅 틴트", make_settings(naver_client_id="i", naver_client_secret="s"))

    ids = [c["id"] for c in res["candidates"]]
    assert ids[0] == "naver:1"  # 일치도 1위
    assert set(ids) == {"naver:1", "naver:6"}
    st = res["stats"]
    assert (st["중복 제외"], st["품절 표기 제외"], st["가격 정보 없음 제외"], st["차단 도메인 제외"], st["접속 불가 제외"]) == (1, 1, 1, 1, 1)
    assert all(c["trust"] == "approved" for c in res["candidates"])
    assert calls == ["롬앤 더 쥬시 래스팅 틴트", "롬앤 쥬시"]


def test_find_candidates_disabled_without_keys():
    res = pipeline.find_candidates({"queries": []}, "q", make_settings())
    assert res["enabled"] is False and res["candidates"] == []
