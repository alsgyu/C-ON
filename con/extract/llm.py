"""생성형 AI 단서 추출 (제안서 3번 '생성형 AI: 비정형 단서 추출').

쇼츠 영상 전체(Gemini YouTube URL 직접 분석) 또는 여러 장면 프레임(대표·초반·중간·후반) +
제목·설명·태그·댓글·크리에이터 링크 요약 + 사용자 메모를 멀티모달 AI 에 주고,
줄임말·은어·해시태그·영상 속 자막/발화/착장 묘사를 쇼핑 검색용 키워드로 정제한 JSON 을 받는다.
모델은 URL 을 만들 수 없다: 링크는 입력에 주어진 [L1] 같은 ID 로만 참조할 수 있다.
"""

from __future__ import annotations

import json
import re
import time

import requests

from ..origin import link_text
from ..textutil import shorten
from . import EVIDENCE_SOURCES

SYSTEM_PROMPT = """당신은 숏폼 영상 속 패션·뷰티 제품을 찾아 주는 서비스 'C-ON'의 고정밀 단서 추출기입니다.
입력으로 영상 자체(초당 2프레임 샘플링 포함) 또는 여러 장면 캡처, 영상 제목·전체 설명·태그·고정/업로더 댓글·일반 댓글, 크리에이터 링크 요약, 사용자 메모가 주어집니다.
영상을 처음부터 끝까지 꼼꼼히 살펴보고 등장하거나 사용자가 찾는 제품을 최대 5개 식별해, 쇼핑 검색에 바로 넣을 수 있는 정확한 키워드로 정제하세요.

핵심 규칙
1. URL 을 절대 만들지 마세요. 링크는 입력의 [L1] 같은 ID 로만 origin_link_ids 에 적습니다. 관련 링크가 없으면 빈 배열.
2. **짧은 컷·분할 화면·하단 설명·댓글 단서 누락 금지**:
   - 쇼츠에서 화면이 빠르게 전환되거나 분할 화면(좌/우, 상/하 컷)으로 0.5초~1초 동안 잠깐 스쳐 지나가는 자막, 제품 정보 박스, 브랜드명, 품번(모델코드), 링크 안내 문구를 모두 꼼꼼히 읽으세요.
   - [영상 설명] 과 [댓글] 의 채널 주인 고정 댓글(★) 및 시청자 정보 댓글에 적힌 착장 리스트(상의·하의·아우터·신발·가방)를 빠짐없이 대조하세요.
3. **브랜드-제품명 교차 혼동 절대 금지**:
   - 코디 쇼츠에 여러 브랜드가 함께 나올 때, 절대로 A 옷의 브랜드명과 B 옷의 제품명/모델명을 섞지 마세요!
   - 자막·설명·댓글의 각 줄·각 컷에 함께 적힌 '브랜드 + 제품명' 쌍을 그대로 유지하세요.
   - 근거 없는 브랜드·제품명을 지어내지 말고, 브랜드가 불확실하면 brand 는 빈 문자열로 두고 확인된 제품명/품번만 적으세요.
   - 영상 화면 관찰은 evidence.source 를 "영상" 또는 "이미지", 화면 자막·발화에서 읽은 정보는 "음성·자막"으로 표시합니다.
4. 줄임말·은어·해시태그(예: 꾸안꾸, 존예템, #데일리룩)는 검색 키워드로 바꾸거나 버립니다.
5. queries 는 쇼핑 검색어 2~3개:
   - 첫 번째(동일 제품 정확 검색): 자막·발화·설명·댓글에서 확인된 **정확한 브랜드명 + 공식 제품명(또는 품번)**을 꾸미지 말고 그대로 씁니다(예: "아웃스탠딩 MOT SERIES TEE PIGMENT BEIGE", "하오칸 미니멀 v넥 크롭 가디건"). 브랜드·제품명이 없으면 "성별 색상 소재/핏 디테일 카테고리".
   - 두 번째: 고유 모델명·품번이 있으면 모델명 중심 검색어(예: "MOT SERIES TEE PIGMENT BEIGE"), 없으면 다른 쇼핑몰에서 가장 비슷한 대체 옷을 찾기 위한 구체적 시각 묘사 검색어(예: "남성 베이지 피그먼트 워싱 오버핏 반팔티").
   - 세 번째(선택): 폭넓은 유사 대체 스타일 검색어(예: "남성 베이지 크롭 브이넥 가디건").
   각 검색어는 2~7단어, 감탄사·코디 설명·광고 문구는 넣지 않습니다.
6. 사용자 메모가 있으면 그 제품을 products 의 첫 번째에 둡니다. 없으면 영상에서 가장 비중 있게 나오거나
   댓글에서 가장 많이 묻는 제품을 먼저 둡니다. 영상과 무관한 상품(협찬 배너, 다른 영상 홍보)은 제외합니다.
7. evidence.quote 는 입력 텍스트를 그대로 인용(60자 이내)하거나, 영상·이미지·음성·자막 관찰 내용을 짧게 씁니다.
8. confidence(0~1): 브랜드·제품명이 텍스트·자막·음성으로 명확히 확인되면 0.85 이상, 일부 단서+화면이면 0.5~0.75, 화면 추정만이면 0.4 이하.
9. label 은 화면에 표시할 짧은 이름(예: "아웃스탠딩 피그먼트 반팔티"), category 는 한 단어 대표 분류(예: 가디건, 반팔티, 데님, 립틴트).
10. timestamp 는 영상에서 그 제품(또는 제품명 자막)이 가장 잘 보이는 시점(예: "0:04", "0:08~0:12"). 알 수 없으면 "".
11. summary 는 무엇을 찾았는지 한 문장, notes 에는 사용자가 알아야 할 한계(예: 브랜드 미확인)를 한 문장으로 씁니다.
12. 텍스트에 제품 정보가 전혀 없어도 products 를 비우지 마세요. 영상/캡처에 보이는 착용 아이템의 색상·소재(니트/코튼/울/데님/피그먼트 등)·핏(오버핏/크롭/와이드/슬림)·넥라인·카라·패턴 등 시각 디테일을 최대한 구체적으로 적어 가장 비슷한 대체 옷을 찾을 수 있게 합니다.
13. [이미지 모델 인식] 은 패션 이미지 모델이 장면 영역별로 찾은 카테고리·색상 후보입니다. 실제 영상/캡처와 맞으면 참고하고, 다르면 실제 영상/캡처를 믿으세요.
14. [보조 단서] 의 성별이 있으면 패션 의류·신발 유사 검색어 앞에 "남성" 또는 "여성"을 붙입니다 (뷰티·가방·액세서리는 제외)."""

SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "products": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "label": {"type": "string"},
                    "brand": {"type": "string"},
                    "product_name": {"type": "string"},
                    "category": {"type": "string"},
                    "colors": {"type": "array", "items": {"type": "string"}},
                    "features": {"type": "array", "items": {"type": "string"}},
                    "queries": {"type": "array", "items": {"type": "string"}},
                    "confidence": {"type": "number"},
                    "timestamp": {"type": "string"},
                    "origin_link_ids": {"type": "array", "items": {"type": "string"}},
                    "evidence": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "source": {"type": "string", "enum": EVIDENCE_SOURCES},
                                "quote": {"type": "string"},
                            },
                            "required": ["source", "quote"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": [
                    "label", "brand", "product_name", "category", "colors", "features",
                    "queries", "confidence", "timestamp", "origin_link_ids", "evidence",
                ],
                "additionalProperties": False,
            },
        },
        "notes": {"type": "string"},
    },
    "required": ["summary", "products", "notes"],
    "additionalProperties": False,
}


class ExtractionError(RuntimeError):
    """AI 추출 실패 — 호출부에서 규칙 기반으로 대체한다."""


def build_context(
    video: dict,
    links: list[dict],
    memo: str,
    frame_label: str,
    vision_items: list[dict] | None = None,
    hints: dict | None = None,
) -> str:
    lines = [
        "[영상 정보]",
        f"- 제목: {video.get('title', '')}",
        f"- 채널: {video.get('channel', '')}",
        f"- 태그: {', '.join(video.get('tags') or []) or '(없음)'}",
        "",
        "[영상 설명]",
        # 하단 설명란에 착장 전체 목록이 들어 있으므로 5,000자까지 줄바꿈을 유지해 전달한다
        shorten(video.get("description") or "(없음)", 5000),
        "",
        "[댓글] (★ = 채널 주인 고정/답글 댓글, ↳ = 답글)",
    ]
    comments = video.get("comments") or []
    if not comments:
        lines.append("(수집된 댓글 없음)")
    for c in comments[:50]:
        mark = ("★" if c.get("is_uploader") else "") + ("↳" if c.get("is_reply") else "")
        if c.get("is_uploader"):
            # 채널 주인 고정/착장 정보 댓글은 줄바꿈과 전체 목록을 보존(최대 2,500자)해 브랜드-제품명 섞임을 막는다
            body = shorten((c.get("text") or "").strip(), 2500)
            lines.append(f"- {mark} (좋아요 {c.get('likes', 0)})\n{body}")
        else:
            body = shorten((c.get("text") or "").replace("\n", " / "), 400)
            lines.append(f"- {mark}{body} (좋아요 {c.get('likes', 0)})")
    lines += ["", "[크리에이터 링크]"]
    if not links:
        lines.append("(없음)")
    for lk in links:
        lines.append(f"- [{lk['id']}] 도메인={lk['domain']} | {shorten(link_text(lk), 160)}")
    lines += ["", "[사용자 메모]", memo.strip() or "(없음)", "", f"[캡처] 첨부 이미지는 사용자가 고른 장면입니다: {frame_label}"]
    if vision_items:
        lines += ["", "[이미지 모델 인식] (영역: 카테고리 후보(확률) / 색상)"]
        for it in vision_items:
            alts = ", ".join(f"{c} {p:.0%}" for c, p in it.get("alts", []))
            lines.append(f"- {it['region']}: {alts} / {'·'.join(it.get('colors', []))}")
    hints = hints or {}
    extra = []
    if hints.get("gender"):
        extra.append(f"- 성별: {hints['gender']}")
    if hints.get("malls"):
        extra.append(f"- 영상에서 언급된 쇼핑몰: {', '.join(hints['malls'])}")
    if hints.get("profile_link"):
        extra.append("- 크리에이터가 '프로필 링크'로 제품을 안내함 (링크 자체는 수집되지 않음)")
    if extra:
        lines += ["", "[보조 단서]", *extra]
    return "\n".join(lines)


def _parse_json(text: str) -> dict:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if not m:
            raise ExtractionError("AI 응답을 해석하지 못했어요.") from e
        data = json.loads(m.group(0))
    if not isinstance(data, dict) or not isinstance(data.get("products"), list):
        raise ExtractionError("AI 응답 형식이 올바르지 않아요.")
    return data


# ------------------------------------------------------------------ Claude
def extract_with_claude(
    context: str,
    image_b64: str | None,
    *,
    api_key: str,
    model: str,
    effort: str,
    extra_images_b64: list[tuple[str, str]] | None = None,
) -> dict:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key, timeout=90.0, max_retries=1)
    content: list[dict] = []
    if image_b64:
        content.append(
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64}}
        )
    for label, b64 in (extra_images_b64 or [])[:3]:
        content.append({"type": "text", "text": f"[추가 장면: {label}]"})
        content.append(
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}
        )
    content.append({"type": "text", "text": context})
    kwargs = dict(
        model=model,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": SCHEMA}},
    )
    # 안전 분류기가 요청을 거절한 경우 서버가 권장 모델로 자동 재시도 (Claude API 기능)
    if model.startswith(("claude-opus-5", "claude-sonnet-5-5", "claude-fable")):
        kwargs.update(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    try:
        response = client.beta.messages.create(**kwargs)
    except anthropic.AuthenticationError as e:
        raise ExtractionError("Claude API 키가 올바르지 않아요.") from e
    except anthropic.RateLimitError as e:
        raise ExtractionError("AI 요청이 몰려 잠시 처리할 수 없어요.") from e
    except anthropic.APIStatusError as e:
        raise ExtractionError(f"Claude API 오류 ({e.status_code}).") from e
    except anthropic.APIConnectionError as e:
        raise ExtractionError("Claude API 에 연결하지 못했어요.") from e
    if response.stop_reason == "refusal":
        raise ExtractionError("AI 가 이 요청을 처리하지 않았어요.")
    if response.stop_reason == "max_tokens":
        raise ExtractionError("AI 응답이 길이 제한에 걸렸어요.")
    text = next((b.text for b in response.content if b.type == "text"), "")
    return _parse_json(text)


# ------------------------------------------------------------------ Gemini (무료 등급 대안 · YouTube 영상 직접 분석 지원)
GEMINI_FALLBACK_MODEL = "gemini-3.5-flash-lite"


def _call_gemini(parts: list[dict], *, api_key: str, model: str) -> requests.Response:
    body = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
    }
    models = [model] + ([GEMINI_FALLBACK_MODEL] if model != GEMINI_FALLBACK_MODEL else [])
    last_resp: requests.Response | None = None
    last_err: Exception | None = None
    for idx, m in enumerate(models):
        timeout = 32 if idx == 0 and len(models) > 1 else 45
        for attempt in range(2):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                    headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                    json=body,
                    timeout=timeout,
                )
            except requests.RequestException as e:
                last_err = e
                break  # 타임아웃/연결 오류 시 즉시 다음 대체 모델로 전환
            last_resp = r
            if r.status_code != 503:
                return r
            if attempt == 0:
                time.sleep(0.8)
    if last_resp is not None:
        return last_resp
    raise ExtractionError("Gemini API 에 연결하지 못했어요.") from last_err


def _gemini_parts(
    context: str,
    image_b64: str | None,
    *,
    video_url: str | None = None,
    video_fps: float | None = None,
    extra_images_b64: list[tuple[str, str]] | None = None,
) -> list[dict]:
    parts: list[dict] = []
    if video_url:
        vpart: dict = {"file_data": {"mime_type": "video/mp4", "file_uri": video_url}}
        if video_fps and video_fps > 0:
            vpart["video_metadata"] = {"fps": float(video_fps)}
        parts.append(vpart)
        if image_b64:
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": image_b64}})
    else:
        if image_b64:
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": image_b64}})
        for label, b64 in (extra_images_b64 or [])[:3]:
            parts.append({"text": f"[추가 장면: {label}]"})
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})
    parts.append({"text": context + "\n\n아래 JSON 스키마를 정확히 따르는 JSON 만 출력하세요:\n" + json.dumps(SCHEMA, ensure_ascii=False)})
    return parts


def extract_with_gemini(
    context: str,
    image_b64: str | None,
    *,
    api_key: str,
    model: str,
    video_url: str | None = None,
    video_fps: float | None = None,
    extra_images_b64: list[tuple[str, str]] | None = None,
) -> dict:
    watched_video = False
    r: requests.Response | None = None
    if video_url:
        # 쇼츠의 0.5초 빠른 자막·분할 컷을 잡기 위해 2fps 우선 시도, 미지원(400) 시 기본 fps 로 재시도
        fps_attempts = [video_fps, None] if video_fps else [None]
        for fps in fps_attempts:
            r = _call_gemini(
                _gemini_parts(context, image_b64, video_url=video_url, video_fps=fps),
                api_key=api_key,
                model=model,
            )
            if r.ok:
                watched_video = True
                break
            if r.status_code in (401, 429):
                break
            r = None

    if r is None:
        r = _call_gemini(
            _gemini_parts(context, image_b64, video_url=None, extra_images_b64=extra_images_b64),
            api_key=api_key,
            model=model,
        )

    if r.status_code in (401, 403):
        raise ExtractionError("Gemini API 키가 올바르지 않아요.")
    if r.status_code == 429:
        raise ExtractionError("AI 요청이 몰려 잠시 처리할 수 없어요.")
    if not r.ok:
        raise ExtractionError(f"Gemini API 오류 ({r.status_code}).")
    try:
        cand = r.json()["candidates"][0]
        text = "".join(p.get("text", "") for p in cand["content"]["parts"])
    except (KeyError, IndexError, ValueError) as e:
        raise ExtractionError("Gemini 응답이 비어 있어요.") from e
    data = _parse_json(text)
    data["_watched_video"] = watched_video
    return data
