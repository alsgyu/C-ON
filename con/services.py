"""Streamlit 캐시·호출 한도를 씌운 서비스 계층.

- 같은 영상·같은 검색어는 캐시로 재사용해 외부 API 호출량(비용)을 줄인다.
- AI 호출은 세션별·서버 전체 일일 한도를 둔다 (14주차 '이용량에 따른 비용과 관리 부담').
"""

from __future__ import annotations

import datetime as dt
import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

from . import imaging, origin, pipeline, vision
from .config import Settings, load_settings
from .sources import youtube


@st.cache_resource
def settings() -> Settings:
    return load_settings()


@st.cache_data(ttl=3600, show_spinner=False, max_entries=300)
def load_video(video_id: str, url_hint_short: bool) -> dict:
    return youtube.fetch_video(video_id, url_hint_short, api_key=settings().youtube_api_key)


@st.cache_data(ttl=3600, show_spinner=False, max_entries=300)
def load_links(video_id: str, _video: dict) -> list[dict]:
    return origin.analyze_links(_video)


@st.cache_data(ttl=3600, show_spinner=False, max_entries=500)
def load_image(url: str) -> bytes | None:
    return imaging.fetch_image(url)


def load_frames(video: dict) -> list[tuple[str, bytes]]:
    """영상의 대표 썸네일 + 초반·중간·후반 자동 프레임을 병렬로 내려받는다."""
    frames = video.get("frames") or []
    with ThreadPoolExecutor(max_workers=4) as pool:
        datas = list(pool.map(lambda f: load_image(f["url"]), frames))
    return [(f["label"], d) for f, d in zip(frames, datas) if d]


@st.cache_data(ttl=3600, show_spinner=False, max_entries=500)
def image_colors(data_key: str, _data: bytes, center_crop: float = 1.0, drop_background: bool = True) -> list[dict]:
    return imaging.dominant_colors(_data, drop_background=drop_background, center_crop=center_crop)


def digest(data: bytes | None) -> str:
    return hashlib.sha1(data or b"").hexdigest()[:16]


# ------------------------------------------------------------- 패션 이미지 모델
@st.cache_resource(show_spinner=False)
def _vision_warmup() -> threading.Thread:
    t = threading.Thread(target=vision.warmup, name="con-vision-warmup", daemon=True)
    t.start()
    return t


def start_vision_warmup() -> None:
    """앱이 열리면 모델을 백그라운드로 내려받아 둔다 (서버당 한 번, 첫 분석 대기 시간 단축)."""
    _vision_warmup()


@st.cache_data(ttl=3600, show_spinner=False, max_entries=200)
def _detect_cached(image_key: str, _image: bytes, is_short: bool) -> list[dict]:
    return vision.detect_items(_image, is_short)


@st.cache_data(ttl=3600, show_spinner=False, max_entries=200)
def _detect_multi_cached(frames_key: str, _frames: list[tuple[str, bytes]], is_short: bool) -> list[dict]:
    return vision.detect_items_multi(_frames, is_short)


def detect_items(image: bytes | None, is_short: bool) -> tuple[list[dict], str | None]:
    """장면 속 아이템 인식. (아이템 목록, 사용할 수 없을 때의 안내 문구)."""
    if not image:
        return [], None
    try:
        return _detect_cached(digest(image), image, is_short), None
    except vision.VisionUnavailable as e:
        return [], str(e)
    except Exception:
        return [], "장면 이미지를 분석하지 못했어요."


def detect_items_multi(frames: list[tuple[str, bytes]], is_short: bool) -> tuple[list[dict], str | None]:
    """영상 여러 장면(대표·초반·중간·후반)에서 아이템을 인식해 가장 선명한 결과를 모은다."""
    if not frames:
        return [], None
    key = "|".join(f"{lb}:{digest(d)}" for lb, d in frames)
    try:
        return _detect_multi_cached(key, frames, is_short), None
    except vision.VisionUnavailable as e:
        return [], str(e)
    except Exception:
        return [], "장면 이미지를 분석하지 못했어요."


# ------------------------------------------------------------- AI 호출 한도
class _DailyCounter:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.day = dt.date.today()
        self.count = 0

    def take(self, limit: int) -> bool:
        with self.lock:
            today = dt.date.today()
            if today != self.day:
                self.day, self.count = today, 0
            if self.count >= limit:
                return False
            self.count += 1
            return True

    def used(self) -> int:
        return self.count if self.day == dt.date.today() else 0


@st.cache_resource
def daily_counter() -> _DailyCounter:
    return _DailyCounter()


@st.cache_data(ttl=3600, show_spinner=False, max_entries=200)
def _extract_cached(
    video_id: str, image_key: str, memo: str, engine_key: str, vision_key: str, extra_key: str, _video: dict,
    _links: list[dict], _image: bytes | None, frame_label: str, _vision: list[dict],
    _extra_frames: list[tuple[str, bytes]] | None,
) -> dict:
    return pipeline.extract_clues(_video, _links, memo, _image, frame_label, settings(), _vision, _extra_frames)


def _vision_key(items: list[dict]) -> str:
    return "|".join(f"{it['id']}:{it['category']}:{'/'.join(it['colors'])}" for it in items)


def extract(
    video: dict, links: list[dict], memo: str, image: bytes | None, frame_label: str,
    vision_items: list[dict] | None = None, extra_frames: list[tuple[str, bytes]] | None = None,
) -> dict:
    """AI 한도를 확인한 뒤 단서를 추출한다. 같은 입력은 캐시에서 바로 돌려준다."""
    s = settings()
    engine = s.ai_engine
    items = vision.public_items(vision_items or [])
    extra = extra_frames or []
    extra_key = "|".join(f"{lb}:{digest(d)}" for lb, d in extra)
    key_args = (
        video["video_id"], digest(image), memo.strip(), f"{engine}:{s.claude_model}:{s.gemini_model}",
        _vision_key(items), extra_key,
    )
    if engine != "rules":
        ss = st.session_state
        cached = _is_cached(key_args)
        if not cached:
            if ss.get("ai_calls", 0) >= s.session_ai_limit or not daily_counter().take(s.daily_ai_limit):
                result = pipeline.extract_clues(video, links, memo, None, frame_label, _rules_only(s), items)
                result["fallback_reason"] = "오늘 AI 분석 한도에 도달해 규칙 기반 추출로 대체했어요."
                return result
            ss["ai_calls"] = ss.get("ai_calls", 0) + 1
            _CACHE_KEYS[key_args] = time.time()
    return _extract_cached(*key_args, video, links, image, frame_label, items, extra or None)


_CACHE_KEYS: dict[tuple, float] = {}  # AI 결과 캐시에 있는 입력 (한도 차감 여부 판단용)


def _is_cached(key_args: tuple) -> bool:
    return time.time() - _CACHE_KEYS.get(key_args, 0.0) < 3300  # 캐시 TTL(3600초)보다 짧게


def _rules_only(s: Settings) -> Settings:
    from dataclasses import replace

    return replace(s, llm_provider="rules")


@st.cache_data(ttl=600, show_spinner=False, max_entries=300)
def _search_cached(query: str, clue_key: str, ref_key: str, img_key: str, _clue: dict, _ref_emb, _ref_image: bytes | None) -> dict:
    return pipeline.find_candidates(_clue, query, settings(), ref_emb=_ref_emb, ref_image=_ref_image)


def search(clue: dict, query: str, ref_emb=None, ref_image: bytes | None = None) -> dict:
    """ref_emb: 장면 아이템 임베딩, ref_image: 2단계 멀티모달 시각 비교용 장면 이미지."""
    clue_key = "|".join(
        [clue.get("brand", ""), clue.get("category", ""), ",".join(clue.get("colors", [])), clue.get("product_name", "")]
    )
    ref_key = digest(ref_emb.tobytes()) if ref_emb is not None else ""
    img_key = digest(ref_image) if ref_image else ""
    return _search_cached(query, clue_key, ref_key, img_key, clue, ref_emb, ref_image)
