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
    monkeypatch.setattr(pipeline, "_fetch", lambda url: None)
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


# ------------------------------------------------------------------ Gemini 영상 전체 분석 · 다중 프레임
def test_extract_clues_gemini_watches_short_video_and_records_timestamp(monkeypatch, fashion_video, fashion_links):
    seen = {}

    def fake_gemini(context, image_b64, *, api_key, model, video_url=None, video_fps=None, extra_images_b64=None):
        seen["video_url"] = video_url
        seen["video_fps"] = video_fps
        seen["extra_count"] = len(extra_images_b64 or [])
        return {
            "summary": "쇼츠 속 아이보리 가디건",
            "notes": "",
            "_watched_video": True,
            "products": [
                {
                    "label": "하오칸 아이보리 가디건",
                    "brand": "하오칸",
                    "product_name": "브이넥 크롭 가디건",
                    "category": "가디건",
                    "colors": ["아이보리"],
                    "features": ["브이넥"],
                    "queries": ["하오칸 브이넥 가디건 아이보리", "남성 아이보리 브이넥 가디건"],
                    "confidence": 0.9,
                    "timestamp": "0:08",
                    "origin_link_ids": ["L1"],
                    "evidence": [{"source": "영상", "quote": "0:08 전신 착장 컷"}],
                }
            ],
        }

    video = {**fashion_video, "platform": "youtube", "url": "https://www.youtube.com/watch?v=Gx4xZ8arB_o", "is_short": True, "duration": 35}
    monkeypatch.setattr(llm, "extract_with_gemini", fake_gemini)
    res = pipeline.extract_clues(
        video, fashion_links, "", None, "대표 썸네일", make_settings(gemini_api_key="test"),
    )
    assert seen["video_url"] == "https://www.youtube.com/watch?v=Gx4xZ8arB_o"
    assert seen["video_fps"] == 2.0
    assert res["engine"] == "gemini"
    assert res["watched_video"] is True
    assert res["analysis_mode"] == "video"
    assert "영상 전체 분석" in res["engine_label"]
    assert res["products"][0]["timestamp"] == "0:08"
    assert res["products"][0]["evidence"][0]["source"] == "영상"


def test_gemini_falls_back_to_multiframe_when_video_uri_fails(monkeypatch):
    calls = []

    class FakeResp:
        def __init__(self, status_code, payload=None):
            self.status_code = status_code
            self.ok = 200 <= status_code < 300
            self._payload = payload or {}

        def json(self):
            return self._payload

    def fake_post(url, headers=None, json=None, timeout=90):
        parts = json["contents"][0]["parts"]
        calls.append(parts)
        if any("file_data" in p for p in parts):
            return FakeResp(400)
        return FakeResp(
            200,
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": '{"summary":"니트","notes":"","products":[{"label":"그린 니트","brand":"","product_name":"","category":"니트","colors":["그린"],"features":[],"queries":["남성 그린 니트"],"confidence":0.5,"timestamp":"","origin_link_ids":[],"evidence":[{"source":"이미지","quote":"초반 장면"}]}]}'
                                }
                            ]
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(llm.requests, "post", fake_post)
    out = llm.extract_with_gemini(
        "context",
        "MAIN_B64",
        api_key="key",
        model="gemini-flash-latest",
        video_url="https://www.youtube.com/watch?v=Gx4xZ8arB_o",
        extra_images_b64=[("초반 장면", "F1_B64"), ("중간 장면", "F2_B64")],
    )
    assert len(calls) == 2
    assert any("file_data" in p for p in calls[0])
    assert not any("file_data" in p for p in calls[1])
    assert sum(1 for p in calls[1] if "inline_data" in p) == 3
    assert out["_watched_video"] is False
    assert out["products"][0]["label"] == "그린 니트"


def test_detect_items_multi_picks_best_shot_per_region(monkeypatch):
    from con import vision

    per_frame = {
        b"cover": [{"id": "상의", "region": "상의", "category": "니트", "prob": 0.55, "colors": ["그린"], "thumb": b"t1", "emb": None}],
        b"hq2": [
            {"id": "상의", "region": "상의", "category": "니트", "prob": 0.88, "colors": ["그린"], "thumb": b"t2", "emb": None},
            {"id": "하의", "region": "하의", "category": "청바지", "prob": 0.72, "colors": ["블루"], "thumb": b"t3", "emb": None},
        ],
    }
    monkeypatch.setattr(vision, "detect_items", lambda data, is_short=False: [dict(x) for x in per_frame.get(data, [])])
    items = vision.detect_items_multi([("대표 썸네일", b"cover"), ("중간 장면", b"hq2")], is_short=True)
    assert [it["region"] for it in items] == ["상의", "하의"]
    assert items[0]["prob"] == 0.88 and items[0]["frame_label"] == "중간 장면"
    assert items[1]["frame_label"] == "중간 장면"


# ------------------------------------------------------------------ Gemini 멀티 쇼핑몰 검색 (네이버 키 없을 때)
def test_gemini_shop_parses_grounding_chunks_and_jsonld(monkeypatch):
    from con.search import gemini_shop

    class FakeResp:
        status_code = 200
        ok = True

        def json(self):
            return {
                "candidates": [
                    {
                        "groundingMetadata": {
                            "groundingChunks": [
                                {"web": {"uri": "https://redirect.test/1", "title": "하오칸 브이넥 가디건 - 무신사"}},
                                {"web": {"uri": "https://redirect.test/2", "title": "유튜브 후기"}},
                                {"web": {"uri": "https://redirect.test/3", "title": "미니멀 아이보리 가디건 - 29CM"}},
                                {"web": {"uri": "https://redirect.test/4", "title": "사라진 상품"}},
                            ]
                        }
                    }
                ]
            }

    html_musinsa = (
        '<html><head>'
        '<script type="application/ld+json">'
        '{"@type":"Product","name":"하오칸 미니멀 브이넥 크롭 가디건","brand":{"name":"하오칸"},'
        '"image":"https://img.musinsa.com/cardigan.jpg","offers":{"price":"59000"}}'
        "</script></head></html>"
    ).encode("utf-8")

    def fake_fetch(url, timeout=6, max_bytes=350_000):
        mapping = {
            "https://redirect.test/1": ("https://www.musinsa.com/products/1001", 200, html_musinsa, "text/html"),
            "https://redirect.test/2": ("https://www.youtube.com/watch?v=abc", 200, b"", "text/html"),
            "https://redirect.test/3": ("https://www.29cm.co.kr/product/2002", 403, None, ""),
            "https://redirect.test/4": ("https://www.wconcept.co.kr/Product/404", 404, b"", "text/html"),
        }
        return mapping[url]

    monkeypatch.setattr(gemini_shop.requests, "post", lambda *a, **k: FakeResp())
    monkeypatch.setattr(gemini_shop.verify, "safe_fetch", fake_fetch)

    items = gemini_shop.search("하오칸 브이넥 가디건", api_key="key")
    assert [it["mall"] for it in items] == ["무신사", "29CM"]
    assert items[0]["price"] == 59000
    assert items[0]["brand"] == "하오칸"
    assert items[0]["image"] == "https://img.musinsa.com/cardigan.jpg"
    assert items[0]["link_status"] == "ok"
    assert items[1]["price"] == 0 and items[1]["link_status"] == "unknown"


def test_find_candidates_uses_gemini_web_when_only_gemini_key(monkeypatch):
    web_items = [
        {
            "id": "web:1", "title": "남성 아이보리 브이넥 가디건", "link": "https://www.musinsa.com/products/1",
            "image": "", "price": 49000, "mall": "무신사", "brand": "무신사스탠다드", "maker": "",
            "category_path": "", "source": "멀티 쇼핑몰 검색", "link_status": "ok",
        },
        {
            "id": "web:2", "title": "미니멀 브이넥 니트 가디건", "link": "https://www.29cm.co.kr/product/2",
            "image": "", "price": 0, "mall": "29CM", "brand": "", "maker": "",
            "category_path": "", "source": "멀티 쇼핑몰 검색", "link_status": "unknown",
        },
    ]
    monkeypatch.setattr(pipeline.gemini_shop, "search", lambda *a, **k: [dict(x) for x in web_items])
    monkeypatch.setattr(pipeline, "_fetch", lambda url: None)

    clue = {"brand": "", "product_name": "", "category": "가디건", "colors": ["아이보리"], "queries": ["남성 아이보리 브이넥 가디건"]}
    res = pipeline.find_candidates(
        clue, "남성 아이보리 브이넥 가디건", make_settings(gemini_api_key="test", enable_gemini_search=True),
    )
    assert res["enabled"] is True
    assert res["provider"] == "gemini_web"
    assert res["mall_count"] == 2
    assert len(res["candidates"]) == 2
    assert {c["mall"] for c in res["candidates"]} == {"무신사", "29CM"}


def test_serper_shopping_parses_krw_and_ranks_multimall(monkeypatch):
    from con.search import serper

    class FakeResp:
        status_code = 200
        ok = True

        def json(self):
            return {
                "organic": [
                    {
                        "title": "하오칸 미니멀 브이넥 크롭 가디건 아이보리 - 사이즈 & 후기",
                        "link": "https://www.musinsa.com/products/111",
                        "snippet": "할인가 59,000원",
                    },
                    {
                        "title": "[맨온더분] 브이넥 가디건 아이보리",
                        "link": "https://m.wconcept.co.kr/Product/222",
                        "snippet": "판매가 49,000원",
                    },
                    {
                        "title": "리뷰 게시판",
                        "link": "https://haokan.co.kr/article/review/4/123/",
                        "snippet": "후기",
                    },
                ]
            }

    html_musinsa = (
        '<html><head><meta property="og:title" content="하오칸 미니멀 브이넥 크롭 가디건">'
        '<meta property="og:image" content="https://img.musinsa.com/a.jpg">'
        '<meta property="product:price:amount" content="59000"></head></html>'
    ).encode("utf-8")
    html_wconcept = (
        '<html><head><meta property="og:title" content="[W CONCEPT]">'
        '<meta property="og:image" content="https://img.wconcept.co.kr/b.jpg"></head></html>'
    ).encode("utf-8")

    def fake_fetch(url, timeout=5, max_bytes=320_000):
        if "musinsa.com" in url:
            return url, 200, html_musinsa, "text/html"
        return url, 200, html_wconcept, "text/html"

    monkeypatch.setattr(serper.requests, "post", lambda *a, **k: FakeResp())
    monkeypatch.setattr(serper.verify, "safe_fetch", fake_fetch)
    monkeypatch.setattr(pipeline, "_fetch", lambda url: None)

    clue = {
        "brand": "하오칸",
        "product_name": "미니멀 브이넥 크롭 가디건",
        "category": "가디건",
        "colors": ["아이보리"],
        "queries": ["하오칸 미니멀 브이넥 크롭 가디건"],
    }
    res = pipeline.find_candidates(clue, "하오칸 미니멀 브이넥 크롭 가디건", make_settings(serper_api_key="serper-test"))
    assert res["enabled"] is True
    assert res["provider"] == "serper"
    assert res["mall_count"] == 2
    assert [c["mall"] for c in res["candidates"]] == ["무신사", "W컨셉"]
    assert res["candidates"][0]["price"] == 59000
    assert res["candidates"][1]["price"] == 49000  # snippet 가격 추출 + 제네릭 [W CONCEPT] 제목 대체
    assert res["candidates"][1]["title"] == "[맨온더분] 브이넥 가디건 아이보리"


# ------------------------------------------------------------------ 정확도 고도화 (댓글 전체 보존 · 이미지 보강 · 2단계 시각 리랭킹)
def test_build_context_preserves_full_uploader_comment_newlines():
    long_pinned = "\n".join(
        [
            "[착장 정보]",
            "Look 1 상의: 디스이즈네버댓 피그먼트 반팔티",
            "Look 1 하의: 모드나인 셀비지 스트레이트 데님",
            "Look 2 상의: 아웃스탠딩 MOT SERIES TEE PIGMENT BEIGE",
            "Look 3 아우터: " + ("상세설명 " * 60) + "킨치 808 슈즈",
        ]
    )
    video = {
        "title": "남자 코디",
        "channel": "취향대로",
        "description": "하단 설명",
        "tags": [],
        "comments": [{"text": long_pinned, "is_uploader": True, "is_reply": False, "likes": 120}],
    }
    ctx = llm.build_context(video, [], "", "대표 썸네일")
    assert "아웃스탠딩 MOT SERIES TEE PIGMENT BEIGE" in ctx
    assert "킨치 808 슈즈" in ctx  # 200자 이후 내용도 잘리지 않고 보존된다
    assert "Look 1 상의: 디스이즈네버댓 피그먼트 반팔티\nLook 1 하의:" in ctx  # 줄바꿈 유지


def test_serper_fills_gstatic_thumbnail_when_mall_blocks_html(monkeypatch):
    from con.search import serper

    def fake_post(url, headers=None, json=None, timeout=10):
        class FakeResp:
            status_code = 200
            ok = True

            def json(self):
                if url.endswith("/images"):
                    return {
                        "images": [
                            {
                                "link": "https://www.musinsa.com/products/3997977",
                                "title": "아웃스탠딩 MOT SERIES TEE",
                                "thumbnailUrl": "https://encrypted-tbn0.gstatic.com/images?q=abc",
                            }
                        ]
                    }
                return {
                    "organic": [
                        {
                            "title": "아웃스탠딩 MOT SERIES TEE(SOUTH DAKOTA)_PIGMENT BEIGE",
                            "link": "https://www.musinsa.com/products/3997977",
                            "snippet": "58,000원",
                        }
                    ]
                }

        return FakeResp()

    monkeypatch.setattr(serper.requests, "post", fake_post)
    # 클라우드 IP에서 무신사가 403 차단해 body=None 이 돌아오는 상황 시뮬레이션
    monkeypatch.setattr(serper.verify, "safe_fetch", lambda u, **k: (u, 403, None, ""))

    items = serper.search("아웃스탠딩 MOT SERIES TEE", api_key="key")
    assert len(items) == 1
    assert items[0]["mall"] == "무신사"
    assert items[0]["image"] == "https://encrypted-tbn0.gstatic.com/images?q=abc"
    assert items[0]["price"] == 58000


def test_rerank_visual_reorders_similar_and_rejects_mismatch(monkeypatch):
    import io
    from PIL import Image
    from con import rerank

    def make_jpg(color):
        buf = io.BytesIO()
        Image.new("RGB", (80, 80), color).save(buf, "JPEG")
        return buf.getvalue()

    scene = make_jpg((210, 195, 170))
    imgs = [make_jpg((20, 20, 20)), make_jpg((205, 190, 165)), make_jpg((220, 40, 40))]
    cands = [
        {"id": "1", "mall": "몰A", "title": "아동용 블랙 반팔티", "score": 0.72, "match_kind": "similar"},
        {"id": "2", "mall": "무신사", "title": "피그먼트 베이지 오버핏 반팔티", "score": 0.65, "match_kind": "similar"},
        {"id": "3", "mall": "몰C", "title": "레드 카라 반팔티", "score": 0.60, "match_kind": "similar"},
    ]

    class FakeResp:
        ok = True

        def json(self):
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": '{"results":[{"index":1,"visual_score":0.12,"same_item":false,"reject":true,"reason":"아동복 및 색상 불일치"},{"index":2,"visual_score":0.93,"same_item":false,"reject":false,"reason":"베이지 피그먼트 핏 매우 유사"},{"index":3,"visual_score":0.45,"same_item":false,"reject":false,"reason":"색상 다름"}]}'
                                }
                            ]
                        }
                    }
                ]
            }

    monkeypatch.setattr(rerank.requests, "post", lambda *a, **k: FakeResp())
    out, ok = rerank.rerank_visual(
        scene, {"label": "베이지 피그먼트 반팔티", "category": "반팔티", "colors": ["베이지"]}, cands, imgs, api_key="key"
    )
    assert ok is True
    assert [c["id"] for c in out] == ["2", "3"]  # 아동복 오답(#1) 탈락, 가장 비슷한 #2가 1위!
    assert out[0]["visual_rerank"] == 0.93
