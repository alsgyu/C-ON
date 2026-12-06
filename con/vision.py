"""패션 이미지 모델 — 장면 속 아이템 인식과 후보 이미지 유사도 (제안서 '전통 AI + 유사도' 계층).

Marqo-FashionCLIP(Apache-2.0)의 이미지 인코더(ONNX 8비트 양자화, 약 87MB)를 CPU 로 실행한다.
- 아이템 인식: 장면을 상의·하의·신발 영역으로 나눠 카테고리·색상을 제로샷 분류한다.
  텍스트에 제품 정보가 전혀 없는 영상도 "그린 니트", "베이지 와이드 팬츠" 같은 검색 단서를 얻는다.
- 이미지 유사도: 장면의 해당 영역과 쇼핑 후보 상품 이미지를 같은 공간에 놓고 코사인 유사도를 잰다.

API 키가 필요 없다. 모델을 내려받지 못하거나 실행할 수 없으면 이 단계만 건너뛰고
나머지(텍스트 단서·검색·규칙 검증)는 그대로 동작한다.
"""

from __future__ import annotations

import io
import os
import threading
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageOps

from .vision_labels import CATEGORY_LABELS, COLOR_LABELS, label_signature

REPO_URL = "https://huggingface.co/Marqo/marqo-fashionCLIP/resolve/main"
MODEL_FILE = "vision_model_quantized.onnx"
MODEL_DIR = Path(os.environ.get("CON_MODEL_DIR") or Path.home() / ".cache" / "con-models" / "marqo-fashionCLIP")
LABELS_PATH = Path(__file__).parent / "data" / "clip_labels.npz"
MODEL_NAME = "Marqo-FashionCLIP"

MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
LOGIT_SCALE = 100.0
RETRY_AFTER = 600  # 다운로드·로딩 실패 후 다시 시도하기까지 (초)

# (영역 이름, 상대 좌표 x0, y0, x1, y1, 허용 그룹) — 세로 전신 장면 기준
REGIONS: list[tuple[str, tuple[float, float, float, float], set[str]]] = [
    ("상의", (0.05, 0.14, 0.95, 0.56), {"top", "outer", "dress"}),
    ("하의", (0.05, 0.46, 0.95, 0.90), {"bottom", "dress"}),
    ("신발", (0.00, 0.80, 1.00, 1.00), {"shoes"}),
]
SINGLE_GROUPS = {"beauty", "bag", "hat", "acc"}  # 제품 단독 컷이면 장면 전체를 한 아이템으로 본다
MIN_GROUP_MASS = 0.45  # 영역이 그 그룹(예: 신발)을 담고 있을 확률 합의 하한
MIN_TOP_PROB = 0.2

CAT_KEYS = [k for k, _, _ in CATEGORY_LABELS]
CAT_GROUP = {k: g for k, _, g in CATEGORY_LABELS}
COLOR_KEYS = [k for k, _ in COLOR_LABELS]


class VisionUnavailable(RuntimeError):
    """이미지 모델을 쓸 수 없음 (설치·다운로드·로딩 실패)."""


_lock = threading.Lock()
_state: dict = {"session": None, "error": None, "failed_at": 0.0}


def _download(dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    with requests.get(f"{REPO_URL}/onnx/{MODEL_FILE}", stream=True, timeout=(10, 120)) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    if tmp.stat().st_size < 10_000_000:
        tmp.unlink(missing_ok=True)
        raise VisionUnavailable("이미지 모델 파일이 올바르지 않아요.")
    tmp.replace(dest)


def _session():
    with _lock:
        if _state["session"] is not None:
            return _state["session"]
        if _state["error"] and time.time() - _state["failed_at"] < RETRY_AFTER:
            raise VisionUnavailable(_state["error"])
        try:
            import onnxruntime as ort

            path = MODEL_DIR / MODEL_FILE
            if not path.exists():
                _download(path)
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = min(4, os.cpu_count() or 2)
            _state["session"] = ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])
            _state["error"] = None
            return _state["session"]
        except ImportError:
            _state["error"] = "이미지 모델 실행 환경(onnxruntime)이 설치되지 않았어요."
        except (requests.RequestException, OSError):
            _state["error"] = "이미지 모델을 내려받지 못했어요."
        except VisionUnavailable as e:
            _state["error"] = str(e)
        except Exception:  # 손상된 모델 파일 등
            _state["error"] = "이미지 모델을 불러오지 못했어요."
        _state["failed_at"] = time.time()
        raise VisionUnavailable(_state["error"])


def is_ready() -> bool:
    return _state["session"] is not None


def warmup() -> bool:
    """모델을 미리 내려받고 불러온다 (첫 분석 지연을 줄이기 위해 앱 시작 시 백그라운드 호출)."""
    try:
        _session()
        _labels()
        return True
    except VisionUnavailable:
        return False


@lru_cache(maxsize=1)
def _labels() -> tuple[np.ndarray, np.ndarray]:
    try:
        data = np.load(LABELS_PATH)
    except OSError as e:
        raise VisionUnavailable("라벨 임베딩 파일이 없어요.") from e
    if str(data["signature"]) != label_signature():
        raise VisionUnavailable("라벨 임베딩이 라벨 정의와 맞지 않아요. scripts/build_clip_labels.py 를 실행하세요.")
    return data["cat"].astype(np.float32), data["color"].astype(np.float32)


# ------------------------------------------------------------------ 전처리
def open_image(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def shorts_center(img: Image.Image) -> Image.Image:
    """가로 썸네일 안에 세로 쇼츠가 가운데 들어 있는 경우(양옆 흐림 배경) 가운데 9:16 만 남긴다."""
    w, h = img.size
    if w > h * 1.05:
        cw = int(h * 9 / 16)
        return img.crop(((w - cw) // 2, 0, (w + cw) // 2, h))
    return img


def _prep(img: Image.Image) -> np.ndarray:
    w, h = img.size
    s = 224 / min(w, h)
    img = img.resize((max(224, round(w * s)), max(224, round(h * s))), Image.Resampling.BICUBIC)
    w, h = img.size
    left, top = (w - 224) // 2, (h - 224) // 2
    img = img.crop((left, top, left + 224, top + 224))
    arr = (np.asarray(img, dtype=np.float32) / 255.0 - MEAN) / STD
    return arr.transpose(2, 0, 1)


def _pad_square(img: Image.Image) -> Image.Image:
    """가운데 자르기로 아이템이 잘리지 않도록 정사각형 흰 배경에 얹는다 (상품 이미지와 같은 구도)."""
    w, h = img.size
    side = max(w, h)
    canvas = Image.new("RGB", (side, side), (255, 255, 255))
    canvas.paste(img, ((side - w) // 2, (side - h) // 2))
    return canvas


def embed(images: list[Image.Image]) -> np.ndarray:
    if not images:
        return np.zeros((0, 512), dtype=np.float32)
    sess = _session()
    batch = np.stack([_prep(_pad_square(i)) for i in images])
    out = sess.run(None, {"pixel_values": batch})[0].astype(np.float32)
    return out / np.linalg.norm(out, axis=1, keepdims=True)


def embed_bytes(datas: list[bytes | None]) -> list[np.ndarray | None]:
    """상품 이미지 여러 장을 한 번에 임베딩한다. 열 수 없는 이미지는 None."""
    imgs, idx = [], []
    for i, d in enumerate(datas):
        if not d:
            continue
        try:
            imgs.append(open_image(d))
            idx.append(i)
        except Exception:
            continue
    out: list[np.ndarray | None] = [None] * len(datas)
    if imgs:
        for i, e in zip(idx, embed(imgs)):
            out[i] = e
    return out


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b))


def _softmax(logits: np.ndarray) -> np.ndarray:
    z = np.exp(logits - logits.max())
    return z / z.sum()


def _thumb(img: Image.Image, max_side: int = 320) -> bytes:
    img = img.copy()
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


# ------------------------------------------------------------------ 아이템 인식
def _pick(region: str, probs: np.ndarray, emb: np.ndarray, groups: set[str], crop: Image.Image, color_emb: np.ndarray) -> dict | None:
    allowed = [i for i, k in enumerate(CAT_KEYS) if CAT_GROUP[k] in groups]
    mass = float(probs[allowed].sum())
    if mass < MIN_GROUP_MASS:
        return None
    ranked = sorted(allowed, key=lambda i: -probs[i])
    best = ranked[0]
    if probs[best] < MIN_TOP_PROB:
        return None
    color_p = _softmax(LOGIT_SCALE * (color_emb[best] @ emb))
    corder = np.argsort(-color_p)
    colors = [COLOR_KEYS[corder[0]]]
    if color_p[corder[1]] >= 0.25:
        colors.append(COLOR_KEYS[corder[1]])
    return {
        "id": region,
        "region": region,
        "category": CAT_KEYS[best],
        "group": CAT_GROUP[CAT_KEYS[best]],
        "prob": round(float(probs[best] / mass), 3),
        "alts": [(CAT_KEYS[i], round(float(probs[i] / mass), 3)) for i in ranked[:3]],
        "colors": colors,
        "color_prob": round(float(color_p[corder[0]]), 3),
        "thumb": _thumb(crop),
        "emb": emb,
    }


def detect_items(data: bytes, is_short: bool = False) -> list[dict]:
    """장면 이미지에서 아이템(카테고리·색상·영역 이미지·임베딩)을 찾는다."""
    cat_emb, color_emb = _labels()
    img = open_image(data)
    if is_short:
        img = shorts_center(img)
    w, h = img.size
    crops = [("전체", img)] + [
        (name, img.crop((int(w * x0), int(h * y0), int(w * x1), int(h * y1)))) for name, (x0, y0, x1, y1), _ in REGIONS
    ]
    embs = embed([c for _, c in crops])
    full_p = _softmax(LOGIT_SCALE * (cat_emb @ embs[0]))
    top = int(np.argmax(full_p))
    if CAT_GROUP[CAT_KEYS[top]] in SINGLE_GROUPS and full_p[top] >= 0.4:
        item = _pick("전체", full_p, embs[0], {CAT_GROUP[CAT_KEYS[top]]}, img, color_emb)
        return [item] if item else []

    items: list[dict] = []
    for (name, crop), emb, (_, _, groups) in zip(crops[1:], embs[1:], REGIONS):
        item = _pick(name, _softmax(LOGIT_SCALE * (cat_emb @ emb)), emb, groups, crop, color_emb)
        if item and not any(it["category"] == item["category"] == "원피스" for it in items):
            items.append(item)
    return items


def detect_items_multi(frames: list[tuple[str, bytes]], is_short: bool = False) -> list[dict]:
    """여러 장면(대표·초반·중간·후반)에서 아이템을 찾고, 영역별 가장 선명한 결과를 모은다."""
    best_by_region: dict[str, dict] = {}
    for label, data in frames:
        if not data:
            continue
        try:
            found = detect_items(data, is_short=is_short)
        except VisionUnavailable:
            raise
        except Exception:
            continue
        for it in found:
            it["frame_label"] = label
            prev = best_by_region.get(it["region"])
            if prev is None or it["prob"] > prev["prob"]:
                best_by_region[it["region"]] = it
    # 전신 코디(상의·하의·신발)가 잡혔으면 단독 컷('전체')보다 우선하고, 아니면 '전체'를 쓴다
    outfit = [best_by_region[r] for r in ("상의", "하의", "신발") if r in best_by_region]
    if outfit:
        return outfit
    return [best_by_region["전체"]] if "전체" in best_by_region else []


def public_items(items: list[dict]) -> list[dict]:
    """추출·기록에 넘길 때 이미지·임베딩을 뺀 가벼운 형태."""
    return [{k: v for k, v in it.items() if k not in ("thumb", "emb")} for it in items]
