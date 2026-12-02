"""이미지 처리: 안전한 다운로드, LLM 입력용 축소, 대표 색상(전통적 색상 양자화) 추출."""

from __future__ import annotations

import base64
import io

import numpy as np
from PIL import Image, ImageOps

from . import verify
from .lexicon import COLORS

MAX_IMAGE_BYTES = 6_000_000
_NAMES = list(COLORS.keys())
_PALETTE = np.array([COLORS[n][1] for n in _NAMES], dtype=np.float32)


def fetch_image(url: str, timeout: float = 6.0) -> bytes | None:
    _, status, body, ctype = verify.safe_fetch(url, timeout=timeout, max_bytes=MAX_IMAGE_BYTES)
    if not body or not status or status >= 400:
        return None
    if ctype and "image" not in ctype and "octet-stream" not in ctype:
        return None
    return body


def open_image(data: bytes) -> Image.Image | None:
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)
        return img.convert("RGB")
    except Exception:
        return None


def to_jpeg(data: bytes, max_side: int = 1024, quality: int = 85) -> bytes | None:
    img = open_image(data)
    if img is None:
        return None
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def to_b64(data: bytes) -> str:
    return base64.standard_b64encode(data).decode("ascii")


def data_url(data: bytes, max_side: int = 320) -> str | None:
    """보관함(브라우저 저장소)에 넣을 수 있는 작은 미리보기 이미지."""
    small = to_jpeg(data, max_side=max_side, quality=70)
    return "data:image/jpeg;base64," + to_b64(small) if small else None


def _rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB(0~255) → CIE Lab. 사람 눈의 색 차이에 가까운 거리를 쓰기 위함."""
    c = rgb / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


_PALETTE_LAB = _rgb_to_lab(_PALETTE)


def dominant_colors(data: bytes, top: int = 3, drop_background: bool = True, center_crop: float = 1.0) -> list[dict]:
    """이미지의 대표 색상 이름과 비율.

    drop_background=True 이면 상품 사진의 흰 배경(밝고 채도가 낮은 픽셀)을 제외한다.
    center_crop<1 이면 가운데 영역만 본다 (영상 캡처에서 인물·배경 영향을 줄임).
    """
    img = open_image(data)
    if img is None:
        return []
    if center_crop < 1.0:
        w, h = img.size
        cw, ch = int(w * center_crop), int(h * center_crop)
        img = img.crop(((w - cw) // 2, (h - ch) // 2, (w + cw) // 2, (h + ch) // 2))
    img.thumbnail((72, 72))
    px = np.asarray(img, dtype=np.float32).reshape(-1, 3)
    if drop_background and len(px):
        bright = px.min(axis=1) > 232
        if bright.mean() < 0.9:  # 거의 흰 제품이면 배경 제거를 하지 않는다
            px = px[~bright]
    if not len(px):
        return [{"name": "화이트", "share": 1.0, "rgb": COLORS["화이트"][1]}]
    lab = _rgb_to_lab(px)
    d = ((lab[:, None, :] - _PALETTE_LAB[None, :, :]) ** 2).sum(axis=2)
    idx = d.argmin(axis=1)
    counts = np.bincount(idx, minlength=len(_NAMES))
    order = counts.argsort()[::-1]
    out = []
    for i in order[:top]:
        if counts[i] == 0:
            break
        share = float(counts[i] / counts.sum())
        if share < 0.08 and out:
            break
        out.append({"name": _NAMES[i], "share": round(share, 3), "rgb": COLORS[_NAMES[i]][1]})
    return out
