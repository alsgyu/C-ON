"""생성형 AI 단서 추출 (제안서 3번 '생성형 AI: 비정형 단서 추출').

캡처 1장 + 제목·설명·태그·댓글·크리에이터 링크 요약 + 사용자 메모를 비전 모델에 주고,
줄임말·은어·해시태그·모호한 묘사를 쇼핑 검색용 키워드로 정제한 JSON 을 받는다.
모델은 URL 을 만들 수 없다: 링크는 입력에 주어진 [L1] 같은 ID 로만 참조할 수 있다.
"""

from __future__ import annotations

import json
import re

import requests

from ..origin import link_text
from ..textutil import shorten
from . import EVIDENCE_SOURCES

SYSTEM_PROMPT = """당신은 숏폼 영상 속 패션·뷰티 제품을 찾아 주는 서비스 'C-ON'의 단서 추출기입니다.
입력으로 영상 캡처 1장, 영상 제목·설명·태그·댓글, 크리에이터가 남긴 링크 요약, 사용자 메모가 주어집니다.
영상에 등장하거나 사용자가 찾는 제품을 최대 5개 식별하고, 각 제품을 쇼핑 검색에 바로 넣을 수 있는 키워드로 정제하세요.

규칙
1. URL 을 절대 만들지 마세요. 링크는 입력의 [L1] 같은 ID 로만 origin_link_ids 에 적습니다. 관련 링크가 없으면 빈 배열.
2. 근거 없는 브랜드·제품명을 지어내지 마세요. 텍스트 근거가 없으면 brand, product_name 은 빈 문자열로 둡니다.
   이미지만 보고 판단한 내용(색상·소재·핏·카테고리)은 evidence.source 를 "이미지"로 표시합니다.
3. 줄임말·은어·해시태그(예: 꾸안꾸, 존예템, #데일리룩)는 검색 키워드로 바꾸거나 버립니다.
4. queries 는 네이버 쇼핑 검색어 1~3개, 가장 구체적인 것부터. 형식: "브랜드 제품명 색상" 또는 브랜드가 없으면 "색상 소재/핏 카테고리".
   각 검색어는 2~6단어, 감탄사·코디 설명·광고 문구는 넣지 않습니다.
5. 사용자 메모가 있으면 그 제품을 products 의 첫 번째에 둡니다. 없으면 캡처에서 가장 눈에 띄는 제품,
   또는 댓글에서 가장 많이 묻는 제품을 먼저 둡니다. 영상과 무관한 상품(협찬 배너, 다른 영상 홍보)은 제외합니다.
6. evidence.quote 는 입력 텍스트를 그대로 인용(60자 이내)하거나, 이미지라면 관찰 내용을 짧게 씁니다.
7. confidence(0~1): 브랜드·제품명이 텍스트로 확인되면 0.8 이상, 텍스트 일부+이미지면 0.5~0.7, 이미지 추정만이면 0.4 이하.
8. label 은 화면에 표시할 짧은 이름(예: "아이보리 브이넥 가디건"), category 는 한 단어 대표 분류(예: 가디건, 립틴트).
9. summary 는 무엇을 찾았는지 한 문장, notes 에는 사용자가 알아야 할 한계(예: 브랜드 미확인)를 한 문장으로 씁니다."""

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
                    "queries", "confidence", "origin_link_ids", "evidence",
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


def build_context(video: dict, links: list[dict], memo: str, frame_label: str) -> str:
    lines = [
        "[영상 정보]",
        f"- 제목: {video.get('title', '')}",
        f"- 채널: {video.get('channel', '')}",
        f"- 태그: {', '.join(video.get('tags') or []) or '(없음)'}",
        "",
        "[영상 설명]",
        # 설명이 매우 긴 경우 비용 관리를 위해 앞부분 3,000자만 사용 (대부분의 설명은 이보다 짧다)
        shorten(video.get("description") or "(없음)", 3000),
        "",
        "[댓글] (★ = 채널 주인, ↳ = 답글)",
    ]
    comments = video.get("comments") or []
    if not comments:
        lines.append("(수집된 댓글 없음)")
    for c in comments[:40]:
        mark = ("★" if c.get("is_uploader") else "") + ("↳" if c.get("is_reply") else "")
        lines.append(f"- {mark}{shorten(c['text'].replace(chr(10), ' '), 200)} (좋아요 {c.get('likes', 0)})")
    lines += ["", "[크리에이터 링크]"]
    if not links:
        lines.append("(없음)")
    for lk in links:
        lines.append(f"- [{lk['id']}] 도메인={lk['domain']} | {shorten(link_text(lk), 160)}")
    lines += ["", "[사용자 메모]", memo.strip() or "(없음)", "", f"[캡처] 첨부 이미지는 사용자가 고른 장면입니다: {frame_label}"]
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
    context: str, image_b64: str | None, *, api_key: str, model: str, effort: str
) -> dict:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key, timeout=90.0, max_retries=1)
    content: list[dict] = []
    if image_b64:
        content.append(
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64}}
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


# ------------------------------------------------------------------ Gemini (무료 등급 대안)
def extract_with_gemini(context: str, image_b64: str | None, *, api_key: str, model: str) -> dict:
    parts: list[dict] = []
    if image_b64:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": image_b64}})
    parts.append({"text": context + "\n\n아래 JSON 스키마를 정확히 따르는 JSON 만 출력하세요:\n" + json.dumps(SCHEMA, ensure_ascii=False)})
    body = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
    }
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=body,
            timeout=90,
        )
    except requests.RequestException as e:
        raise ExtractionError("Gemini API 에 연결하지 못했어요.") from e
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
    return _parse_json(text)
