"""2단계 멀티모달 시각 리랭커 — 영상 속 옷과 쇼핑몰 후보 사진들을 AI가 직접 눈으로 비교한다.

FashionCLIP(1단계 임베딩)으로 추린 상위 최대 8개 상품 썸네일을 번호(#1~#8)가 붙은
한 장의 그리드 이미지로 합쳐, 영상 속 대상 의류 이미지와 함께 Gemini 비전 모델에 1회 전달한다.
- 1번 케이스(동일 제품): 동일 상품(same_item=true)을 최상단에 고정
- 2번 케이스(가장 비슷한 대체 옷): 실제 핏·소재·넥라인·색상·기장이 가장 비슷한 순으로 재정렬하고,
  전혀 다른 카테고리·성별·아동복·잡화(reject=true)는 탈락시킨다.

실패·시간초과·키 미설정 시에는 예외를 내지 않고 기존 순위를 그대로 유지한다.
"""

from __future__ import annotations

import io
import json
import math
import re

import requests
from PIL import Image, ImageDraw, ImageOps

from . import imaging

RERANK_MODEL = "gemini-3.5-flash-lite"

RERANK_PROMPT = """당신은 패션 상품 시각 비교 전문가입니다.
[이미지 1]은 유튜브 쇼츠 영상 속 찾으려는 옷(또는 착장 장면)이고,
[이미지 2]는 쇼핑몰 후보 상품 #1~#N 을 번호가 붙은 그리드로 모은 이미지입니다.

목표:
1. [이미지 1]과 [찾는 제품 정보]를 기준으로 각 후보(#1~#N)가 실제로 얼마나 같은 옷 또는 대체 구매 가능한 비슷한 옷인지 평가하세요.
2. **핏(오버핏/크롭/와이드/슬림), 넥라인/카라, 색상 톤, 소재/워싱(니트/피그먼트/울/데님 등), 기장, 성별**을 눈으로 직접 비교하세요.
3. 완전히 다른 종류의 옷, 아동복, 성별이 다른 옷, 옷이 아닌 잡화·화장품 등은 `reject: true` 로 표시하세요.
4. 브랜드·디자인·디테일이 사실상 같은 제품으로 보이면 `same_item: true`, 대체 가능한 비슷한 옷이면 `same_item: false` 로 두고 `visual_score`(0.0~1.0)를 정밀하게 매기세요.
   - 0.85~1.0: 사실상 동일 제품이거나 매우 흡사해 바로 대체 가능
   - 0.60~0.84: 색상·핏·스타일이 잘 맞는 괜찮은 대체 상품
   - 0.30~0.59: 같은 카테고리지만 핏·색감·디테일 차이가 큼
   - 0.0~0.29: 전혀 다른 상품 (reject: true)

반드시 아래 JSON 형식만 출력하세요:
{"results": [{"index": 1, "visual_score": 0.88, "same_item": false, "reject": false, "reason": "베이지 피그먼트 워싱과 라운드넥 오버핏이 매우 유사"}]}"""


def build_contact_sheet(images: list[tuple[int, bytes]], tile: int = 240, cols: int = 4) -> bytes | None:
    """(후보번호 1..N, 이미지 바이트) 목록을 번호 배지가 붙은 한 장의 JPEG 그리드로 합친다."""
    tiles: list[tuple[int, Image.Image]] = []
    for idx, data in images:
        try:
            im = Image.open(io.BytesIO(data))
            im = ImageOps.exif_transpose(im).convert("RGB")
            im = ImageOps.contain(im, (tile, tile))
            box = Image.new("RGB", (tile, tile), (255, 255, 255))
            box.paste(im, ((tile - im.width) // 2, (tile - im.height) // 2))
            draw = ImageDraw.Draw(box)
            # 좌측 상단 검정 번호 배지 (#1..#8)
            draw.rectangle([4, 4, 44, 30], fill=(17, 17, 17))
            draw.text((12, 10), f"#{idx}", fill=(255, 255, 255))
            tiles.append((idx, box))
        except Exception:
            continue
    if len(tiles) < 2:
        return None
    n = len(tiles)
    c = min(cols, n)
    r = math.ceil(n / c)
    pad = 8
    sheet = Image.new("RGB", (c * tile + (c + 1) * pad, r * tile + (r + 1) * pad), (242, 242, 242))
    for pos, (_, box) in enumerate(tiles):
        row, col = divmod(pos, c)
        sheet.paste(box, (pad + col * (tile + pad), pad + row * (tile + pad)))
    buf = io.BytesIO()
    sheet.save(buf, "JPEG", quality=84, optimize=True)
    return buf.getvalue()


def _parse_results(text: str) -> dict[int, dict]:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if not m:
            return {}
        data = json.loads(m.group(0))
    out: dict[int, dict] = {}
    for row in data.get("results") or []:
        try:
            idx = int(row.get("index"))
            vscore = max(0.0, min(1.0, float(row.get("visual_score", 0.5))))
        except (TypeError, ValueError):
            continue
        out[idx] = {
            "visual_score": vscore,
            "same_item": bool(row.get("same_item")),
            "reject": bool(row.get("reject")),
            "reason": str(row.get("reason") or "")[:80],
        }
    return out


def rerank_visual(
    scene_bytes: bytes | None,
    clue: dict,
    candidates: list[dict],
    img_datas: list[bytes | None],
    *,
    api_key: str | None,
    model: str | None = None,
    max_items: int = 8,
) -> tuple[list[dict], bool]:
    """상위 후보를 Gemini 비전 모델로 2단계 시각 비교·필터링한다. (정렬된 후보, 적용 여부)."""
    if not api_key or not scene_bytes or not candidates:
        return candidates, False

    indexed_imgs: list[tuple[int, bytes]] = []
    cand_lines: list[str] = []
    idx_to_pos: dict[int, int] = {}
    for pos, (p, data) in enumerate(zip(candidates[:max_items], img_datas[:max_items])):
        if not data:
            continue
        num = len(indexed_imgs) + 1
        indexed_imgs.append((num, data))
        idx_to_pos[num] = pos
        cand_lines.append(f"#{num} [{p.get('mall', '')}] {p.get('title', '')}")

    if len(indexed_imgs) < 2:
        return candidates, False

    sheet = build_contact_sheet(indexed_imgs)
    ref_jpeg = imaging.to_jpeg(scene_bytes, max_side=640)
    if not sheet or not ref_jpeg:
        return candidates, False

    target_desc = " / ".join(
        x
        for x in [
            clue.get("label") or "",
            f"브랜드: {clue['brand']}" if clue.get("brand") else "",
            f"제품명: {clue['product_name']}" if clue.get("product_name") else "",
            f"카테고리: {clue['category']}" if clue.get("category") else "",
            f"색상: {', '.join(clue.get('colors') or [])}" if clue.get("colors") else "",
            f"특징: {', '.join(clue.get('features') or [])}" if clue.get("features") else "",
        ]
        if x
    )
    user_text = f"[찾는 제품 정보]\n{target_desc}\n\n[후보 목록]\n" + "\n".join(cand_lines)
    body = {
        "system_instruction": {"parts": [{"text": RERANK_PROMPT}]},
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": "[이미지 1: 영상 속 찾는 옷]"},
                    {"inline_data": {"mime_type": "image/jpeg", "data": imaging.to_b64(ref_jpeg)}},
                    {"text": "[이미지 2: 쇼핑몰 후보 그리드]"},
                    {"inline_data": {"mime_type": "image/jpeg", "data": imaging.to_b64(sheet)}},
                    {"text": user_text},
                ],
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.1,
            "thinkingConfig": {"thinkingLevel": "MINIMAL"},
        },
    }

    parsed: dict[int, dict] = {}
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{RERANK_MODEL}:generateContent",
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=body,
            timeout=25,
        )
        if r.ok:
            cand = r.json()["candidates"][0]
            text = "".join(p.get("text", "") for p in cand["content"]["parts"])
            parsed = _parse_results(text)
    except Exception:
        parsed = {}

    if not parsed:
        return candidates, False

    has_specific = bool(clue.get("brand") or clue.get("product_name"))
    kept: list[dict] = []
    rejected: list[dict] = []
    scored_positions: set[int] = set()

    for num, info in parsed.items():
        pos = idx_to_pos.get(num)
        if pos is None:
            continue
        scored_positions.add(pos)
        p = candidates[pos]
        vscore = info["visual_score"]
        p["visual_rerank"] = round(vscore, 3)
        if info["reason"]:
            p["visual_reason"] = info["reason"]
        # Case 2(비슷한 옷 찾기)에서는 시각 비교 비중을 60%로 높여 진짜 닮은 옷을 최상단에 둔다
        w_vis = 0.42 if has_specific else 0.62
        blended = w_vis * vscore + (1.0 - w_vis) * p["score"]
        if info["same_item"]:
            blended = min(1.0, blended + 0.15)
            p["match_kind"] = "exact"
        p["score"] = round(blended, 4)
        if info["reject"] and vscore < 0.3:
            rejected.append(p)
        else:
            kept.append(p)

    # 리랭크 대상 밖 후보도 뒤에 유지
    for pos, p in enumerate(candidates):
        if pos not in scored_positions:
            kept.append(p)

    # 전부 탈락한 극단적 경우엔 점수가 가장 나은 후보들을 남겨 빈 화면을 막는다
    final = kept if kept else rejected
    final.sort(key=lambda p: p["score"], reverse=True)
    return final, True

