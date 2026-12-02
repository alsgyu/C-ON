"""처리 파이프라인 (Streamlit 에 의존하지 않는 순수 함수).

영상 수집 → 원본 링크 검증 → 단서 추출(생성형 AI / 규칙) → 쇼핑 검색 → 유사도 정렬 → 규칙 검증
각 단계는 실행 시간과 판단 근거를 함께 돌려주어 '기록·평가' 화면과 보고서 근거로 쓸 수 있다.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from . import imaging, rank, verify
from .config import Settings
from .extract import llm, normalize_clues, rules
from .search import naver
from .textutil import squash

SOLD_OUT_WORDS = ("품절", "판매종료", "판매 종료", "일시품절")


def extract_clues(
    video: dict,
    links: list[dict],
    memo: str,
    image_bytes: bytes | None,
    frame_label: str,
    settings: Settings,
) -> dict:
    """단서 추출. AI 실패 시 규칙 기반으로 자동 대체하고 그 사유를 남긴다."""
    t0 = time.perf_counter()
    engine = settings.ai_engine
    fallback_reason = None
    raw = None
    if engine in ("claude", "gemini"):
        context = llm.build_context(video, links, memo, frame_label)
        jpeg = imaging.to_jpeg(image_bytes, max_side=1024) if image_bytes else None
        b64 = imaging.to_b64(jpeg) if jpeg else None
        try:
            if engine == "claude":
                raw = llm.extract_with_claude(
                    context, b64, api_key=settings.anthropic_api_key, model=settings.claude_model,
                    effort=settings.claude_effort,
                )
            else:
                raw = llm.extract_with_gemini(
                    context, b64, api_key=settings.gemini_api_key, model=settings.gemini_model
                )
            products = normalize_clues(raw, links)
            if not products:
                fallback_reason = "AI 가 제품 단서를 찾지 못해 규칙 기반 결과를 함께 보여 드려요."
                raw = None
            else:
                raw["products"] = products
        except llm.ExtractionError as e:
            fallback_reason = f"{e} 규칙 기반 추출로 대체했어요."
            raw = None
    if raw is None:
        used = "rules"
        raw = rules.extract(video, links, memo)
    else:
        used = engine
    label = {
        "claude": f"Claude · {settings.claude_model}",
        "gemini": f"Gemini · {settings.gemini_model}",
        "rules": "규칙 기반 추출",
    }[used]
    return {
        "summary": raw.get("summary", ""),
        "products": raw.get("products", []),
        "notes": raw.get("notes", ""),
        "engine": used,
        "engine_label": label,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "fallback_reason": fallback_reason,
    }


def _image_colors(url: str) -> list[dict]:
    data = imaging.fetch_image(url, timeout=4) if url else None
    return imaging.dominant_colors(data, drop_background=True) if data else []


def find_candidates(clue: dict, query: str, settings: Settings, limit: int = 10) -> dict:
    t0 = time.perf_counter()
    stats = {"검색 결과": 0, "가격 정보 없음 제외": 0, "품절 표기 제외": 0, "중복 제외": 0, "차단 도메인 제외": 0, "접속 불가 제외": 0}
    if not settings.shopping_enabled:
        return {"query": query, "candidates": [], "stats": stats, "error": None, "enabled": False, "latency_ms": 0}

    try:
        items = naver.search(query, settings.naver_client_id, settings.naver_client_secret, display=40)
        extra_queries = [q for q in clue.get("queries", []) if q != query][:1]
        if len(items) < 8 and extra_queries:
            items += naver.search(extra_queries[0], settings.naver_client_id, settings.naver_client_secret, display=20)
    except naver.SearchError as e:
        return {"query": query, "candidates": [], "stats": stats, "error": str(e), "enabled": True, "latency_ms": 0}
    stats["검색 결과"] = len(items)

    # 1) 규칙 필터
    kept, seen = [], set()
    for p in items:
        if p["price"] <= 0:
            stats["가격 정보 없음 제외"] += 1
            continue
        if any(w in p["title"] for w in SOLD_OUT_WORDS):
            stats["품절 표기 제외"] += 1
            continue
        if verify.classify(p["link"]) == "blocked":
            stats["차단 도메인 제외"] += 1
            continue
        key = (squash(p["title"])[:40], p["mall"])
        if key in seen or p["id"] in seen:
            stats["중복 제외"] += 1
            continue
        seen.update([key, p["id"]])
        kept.append(p)

    # 2) 텍스트 기반 1차 점수 → 상위 후보만 이미지 색상 분석 (비용·지연 관리)
    for p in kept:
        p.update(rank.score(clue, query, p))
    kept.sort(key=lambda p: p["score"], reverse=True)
    head = kept[:14]
    with ThreadPoolExecutor(max_workers=8) as pool:
        colors = list(pool.map(_image_colors, [p["image"] for p in head]))
    for p, cols in zip(head, colors):
        p["image_colors"] = cols
        p.update(rank.score(clue, query, p, cols))
    head.sort(key=lambda p: p["score"], reverse=True)

    # 3) 상위 후보 링크 접속 확인 (HTTP 상태 규칙)
    top = head[: max(limit, 6)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(verify.check_link, [p["link"] for p in top[:6]]))
    for p, s in zip(top, statuses):
        p["link_status"] = s
    for p in top[6:]:
        p["link_status"] = "unchecked"
    alive = []
    for p in top:
        if p["link_status"] == "dead":
            stats["접속 불가 제외"] += 1
            continue
        p["trust"] = verify.classify(p["link"])
        p["domain"] = verify.host_of(p["link"])
        alive.append(p)

    return {
        "query": query,
        "candidates": alive[:limit],
        "stats": stats,
        "error": None,
        "enabled": True,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }
