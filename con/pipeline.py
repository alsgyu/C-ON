"""처리 파이프라인 (Streamlit 에 의존하지 않는 순수 함수).

영상 수집 → 원본 링크 검증 → 단서 추출(생성형 AI / 규칙) → 쇼핑 검색 → 유사도 정렬 → 규칙 검증
각 단계는 실행 시간과 판단 근거를 함께 돌려주어 '기록·평가' 화면과 보고서 근거로 쓸 수 있다.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from . import imaging, rank, rerank, verify, vision
from .config import Settings
from .extract import llm, normalize_clues, rules
from .lexicon import category_synonyms, find_gender, find_malls, has_profile_link_hint
from .search import gemini_shop, naver, serper
from .textutil import shorten, squash

SOLD_OUT_WORDS = ("품절", "판매종료", "판매 종료", "일시품절")


def video_hints(video: dict, memo: str = "") -> dict:
    """영상 전체 텍스트에서 얻는 보조 단서: 성별, 언급된 쇼핑몰, '프로필 링크' 안내."""
    uploader = " ".join(c["text"] for c in video.get("comments") or [] if c.get("is_uploader"))
    own = " ".join([video.get("title") or "", video.get("description") or "", " ".join(video.get("tags") or []), uploader, memo])
    channel_id = video.get("channel_id") or ""
    # 화면에 근거로 보여 줄 원문 문장 (프로필 링크 안내·쇼핑몰 언급이 있는 줄)
    quotes = []
    for line in own.splitlines():
        line = line.strip(" *✅📩-·")
        if line and (has_profile_link_hint(line) or find_malls(line)) and line not in quotes:
            quotes.append(shorten(line, 90))
    return {
        "gender": find_gender(own),
        "malls": find_malls(own),
        "profile_link": has_profile_link_hint(own),
        "channel_url": f"https://www.youtube.com/channel/{channel_id}" if channel_id else "",
        "quotes": quotes[:3],
    }


def attach_vision_refs(products: list[dict], vision_items: list[dict]) -> None:
    """AI 가 찾은 제품을 같은 카테고리의 장면 영역과 연결한다 (후보 이미지 유사도 비교용)."""
    used: set[str] = set()
    for p in products:
        if p.get("vision_ref"):
            used.add(p["vision_ref"])
            continue
        syns = set(category_synonyms(p.get("category", "")))
        for it in vision_items:
            names = {it["category"], *(a for a, _ in it.get("alts", []))}
            if it["id"] not in used and syns & names:
                p["vision_ref"] = it["id"]
                used.add(it["id"])
                break


def extract_clues(
    video: dict,
    links: list[dict],
    memo: str,
    image_bytes: bytes | None,
    frame_label: str,
    settings: Settings,
    vision_items: list[dict] | None = None,
    extra_frames: list[tuple[str, bytes]] | None = None,
) -> dict:
    """단서 추출. AI 실패 시 규칙 기반으로 자동 대체하고 그 사유를 남긴다.

    vision_items: 이미지 모델이 장면에서 찾은 아이템 (이미지·임베딩을 뺀 형태). 없으면 텍스트만 사용.
    extra_frames: 추가로 함께 살펴볼 영상 장면 [(라벨, 이미지 바이트), ...].
    """
    t0 = time.perf_counter()
    engine = settings.ai_engine
    fallback_reason = None
    raw = None
    watched_video = False
    vision_items = vision_items or []
    hints = video_hints(video, memo)
    extra_b64: list[tuple[str, str]] = []
    if engine in ("claude", "gemini"):
        context = llm.build_context(video, links, memo, frame_label, vision_items, hints)
        jpeg = imaging.to_jpeg(image_bytes, max_side=1024) if image_bytes else None
        b64 = imaging.to_b64(jpeg) if jpeg else None
        for flabel, fbytes in (extra_frames or [])[:3]:
            fj = imaging.to_jpeg(fbytes, max_side=768) if fbytes else None
            if fj:
                extra_b64.append((flabel, imaging.to_b64(fj)))
        # 쇼츠 또는 3분 이하 공개 유튜브 영상이면 Gemini 가 영상 전체(화면·자막·음성)를 직접 시청한다
        dur = video.get("duration")
        can_watch = (
            video.get("platform") == "youtube"
            and bool(video.get("url"))
            and (video.get("is_short") or dur is None or dur <= 180)
        )
        # 65초 이하 쇼츠는 초당 2프레임으로 샘플링해 0.5초 스쳐 지나가는 자막·제품 정보 컷까지 포착한다
        fps = 2.0 if (can_watch and (video.get("is_short") or (dur is not None and dur <= 65))) else None
        try:
            if engine == "claude":
                raw = llm.extract_with_claude(
                    context,
                    b64,
                    api_key=settings.anthropic_api_key,
                    model=settings.claude_model,
                    effort=settings.claude_effort,
                    extra_images_b64=extra_b64 or None,
                )
            else:
                raw = llm.extract_with_gemini(
                    context,
                    b64,
                    api_key=settings.gemini_api_key,
                    model=settings.gemini_model,
                    video_url=video["url"] if can_watch else None,
                    video_fps=fps,
                    extra_images_b64=extra_b64 or None,
                )
                watched_video = bool(raw.pop("_watched_video", False))
            products = normalize_clues(raw, links, hints["gender"])
            attach_vision_refs(products, vision_items)
            if not products:
                fallback_reason = "AI 가 제품 단서를 찾지 못해 규칙 기반 결과를 함께 보여 드려요."
                raw = None
                watched_video = False
            else:
                raw["products"] = products
        except llm.ExtractionError as e:
            fallback_reason = f"{e} 규칙 기반 추출로 대체했어요."
            raw = None
            watched_video = False
    if raw is None:
        used = "rules"
        raw = rules.extract(video, links, memo, vision_items, frame_label, hints["gender"])
    else:
        used = engine
    n_frames = len(extra_b64) + (1 if image_bytes else 0)
    if used == "gemini" and watched_video:
        mode = "video"
        label = f"Gemini 영상 전체 분석 ({settings.gemini_model})"
    elif used in ("claude", "gemini") and extra_b64:
        mode = "multi_frame"
        base = f"Claude {settings.claude_model}" if used == "claude" else f"Gemini {settings.gemini_model}"
        label = f"{base} 다중 장면 {n_frames}컷"
    else:
        mode = "single_frame" if used != "rules" else "rules"
        label = {
            "claude": f"Claude {settings.claude_model}",
            "gemini": f"Gemini {settings.gemini_model}",
            "rules": "규칙 기반 추출",
        }[used]
    return {
        "summary": raw.get("summary", ""),
        "products": raw.get("products", []),
        "notes": raw.get("notes", ""),
        "engine": used,
        "engine_label": label,
        "analysis_mode": mode,
        "watched_video": watched_video,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "fallback_reason": fallback_reason,
        "hints": hints,
    }


def _fetch(url: str) -> bytes | None:
    return imaging.fetch_image(url, timeout=4) if url else None


def _image_sims(datas: list[bytes | None], ref_emb) -> list[float | None]:
    """장면 아이템 임베딩과 상품 이미지들의 유사도. 모델을 쓸 수 없으면 모두 None."""
    if ref_emb is None:
        return [None] * len(datas)
    try:
        embs = vision.embed_bytes(datas)
    except vision.VisionUnavailable:
        return [None] * len(datas)
    return [None if e is None else vision.similarity(ref_emb, e) for e in embs]


def find_candidates(
    clue: dict,
    query: str,
    settings: Settings,
    limit: int = 10,
    ref_emb=None,
    ref_image: bytes | None = None,
) -> dict:
    """쇼핑 후보 검색·필터·정렬.

    ref_emb: 장면에서 찾은 해당 아이템의 이미지 임베딩. 있으면 상품 이미지와의 유사도를 점수에 넣는다.
    ref_image: 장면 속 대상 의류(또는 장면 전체) 이미지 바이트. 있으면 2단계 Gemini 비전 리랭킹으로
               실제로 가장 비슷한 대체 상품 순으로 재정렬하고 오답을 걸러낸다.
    """
    t0 = time.perf_counter()
    stats = {"검색 결과": 0, "가격 정보 없음 제외": 0, "품절 표기 제외": 0, "중복 제외": 0, "차단 도메인 제외": 0, "접속 불가 제외": 0}
    provider = settings.shopping_provider
    if not provider:
        return {"query": query, "candidates": [], "stats": stats, "error": None, "enabled": False, "provider": None, "latency_ms": 0}

    extra_queries = [q for q in clue.get("queries", []) if q != query][:1]
    if not extra_queries and clue.get("category"):
        # 브랜드/제품명 검색어가 좁을 때를 대비해 스타일·색상 기반 유사 상품 검색어를 자동 생성
        alt_parts = [
            clue.get("gender") or "",
            (clue.get("colors") or [""])[0],
            (clue.get("features") or [""])[0],
            clue.get("category") or "",
        ]
        alt_q = " ".join(x for x in alt_parts if x).strip()
        if alt_q and alt_q != query:
            extra_queries = [alt_q]
    # 고유 제품명(2단어 이상 또는 영문 모델명/품번)이 브랜드와 함께 있으면 모델명 단독 검색어도 함께 준비
    pname = (clue.get("product_name") or "").strip()
    model_q = pname if (clue.get("brand") and pname and len(pname.split()) >= 2 and pname.lower() != query.lower()) else None
    try:
        if provider == "serper":
            items = serper.search(
                query,
                settings.serper_api_key,
                extra_query=extra_queries[0] if extra_queries else None,
                model_query=model_q,
                has_exact=bool(clue.get("brand") or clue.get("product_name")),
                num=12,
            )
        elif provider == "naver":
            items = naver.search(query, settings.naver_client_id, settings.naver_client_secret, display=35)
            if extra_queries:
                # 보조 스타일 검색어도 함께 조회해 동일 제품 + 여러 쇼핑몰의 비슷한 대체 상품을 폭넓게 확보
                items += naver.search(extra_queries[0], settings.naver_client_id, settings.naver_client_secret, display=20)
        else:
            items = gemini_shop.search(
                query,
                settings.gemini_api_key,
                settings.gemini_model,
                extra_query=extra_queries[0] if extra_queries else None,
                clue=clue,
                limit=max(limit + 4, 14),
            )
    except (serper.SearchError, naver.SearchError, gemini_shop.SearchError) as e:
        return {"query": query, "candidates": [], "stats": stats, "error": str(e), "enabled": True, "provider": provider, "latency_ms": 0}
    stats["검색 결과"] = len(items)

    # 1) 규칙 필터
    kept, seen = [], set()
    for p in items:
        if provider == "naver" and p["price"] <= 0:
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

    # 2) 텍스트 기반 1차 점수 → 상위 후보만 이미지 분석 (비용·지연 관리)
    #    이미지는 한 번만 내려받아 대표 색상과 (가능하면) 장면 아이템과의 이미지 유사도를 함께 계산한다.
    for p in kept:
        p.update(rank.score(clue, query, p))
    kept.sort(key=lambda p: p["score"], reverse=True)
    head = kept[: 20 if ref_emb is not None else 14]
    with ThreadPoolExecutor(max_workers=8) as pool:
        datas = list(pool.map(_fetch, [p["image"] for p in head]))
    sims = _image_sims(datas, ref_emb)
    img_map = {id(p): d for p, d in zip(head, datas)}
    for p, data, sim in zip(head, datas, sims):
        cols = imaging.dominant_colors(data, drop_background=True) if data else []
        p["image_colors"] = cols
        p.update(rank.score(clue, query, p, cols, sim))
    head.sort(key=lambda p: p["score"], reverse=True)

    # 2-b) 2단계 멀티모달 시각 리랭킹 (장면 이미지와 상위 후보 상품 사진을 Gemini 가 직접 비교)
    visual_reranked = False
    if ref_image and settings.gemini_api_key and len(head) >= 2:
        head_datas = [img_map.get(id(p)) for p in head]
        head, visual_reranked = rerank.rerank_visual(
            ref_image,
            clue,
            head,
            head_datas,
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
        )

    # 3) 상위 후보 링크 접속 확인 (HTTP 상태 규칙 — 이미 검증된 후보는 재요청하지 않는다)
    top = head[: max(limit, 6)]
    to_check = [p for p in top[:6] if not p.get("link_status")]
    if to_check:
        with ThreadPoolExecutor(max_workers=6) as pool:
            statuses = list(pool.map(verify.check_link, [p["link"] for p in to_check]))
        for p, s in zip(to_check, statuses):
            p["link_status"] = s
    for p in top:
        if not p.get("link_status"):
            p["link_status"] = "unchecked"
    alive = []
    for p in top:
        if p["link_status"] == "dead":
            stats["접속 불가 제외"] += 1
            continue
        p["trust"] = verify.classify(p["link"])
        p["domain"] = verify.host_of(p["link"])
        alive.append(p)

    mall_count = len({p["mall"] for p in kept if p.get("mall")})
    return {
        "query": query,
        "candidates": alive[:limit],
        "stats": stats,
        "mall_count": mall_count,
        "provider": provider,
        "error": None,
        "enabled": True,
        "image_ranked": any(s is not None for s in sims) or visual_reranked,
        "visual_reranked": visual_reranked,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }
