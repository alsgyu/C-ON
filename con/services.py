"""Streamlit 캐시·호출 한도를 씌운 서비스 계층.

- 같은 영상·같은 검색어는 캐시로 재사용해 외부 API 호출량(비용)을 줄인다.
- AI 호출은 세션별·서버 전체 일일 한도를 둔다 (14주차 '이용량에 따른 비용과 관리 부담').
"""

from __future__ import annotations

import datetime as dt
import hashlib
import threading
import time

import streamlit as st

from . import imaging, origin, pipeline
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


@st.cache_data(ttl=3600, show_spinner=False, max_entries=500)
def image_colors(data_key: str, _data: bytes, center_crop: float = 1.0, drop_background: bool = True) -> list[dict]:
    return imaging.dominant_colors(_data, drop_background=drop_background, center_crop=center_crop)


def digest(data: bytes | None) -> str:
    return hashlib.sha1(data or b"").hexdigest()[:16]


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
    video_id: str, image_key: str, memo: str, engine_key: str, _video: dict, _links: list[dict],
    _image: bytes | None, frame_label: str,
) -> dict:
    return pipeline.extract_clues(_video, _links, memo, _image, frame_label, settings())


def extract(video: dict, links: list[dict], memo: str, image: bytes | None, frame_label: str) -> dict:
    """AI 한도를 확인한 뒤 단서를 추출한다. 같은 입력은 캐시에서 바로 돌려준다."""
    s = settings()
    engine = s.ai_engine
    key_args = (video["video_id"], digest(image), memo.strip(), f"{engine}:{s.claude_model}:{s.gemini_model}")
    if engine != "rules":
        ss = st.session_state
        cached = _is_cached(key_args)
        if not cached:
            if ss.get("ai_calls", 0) >= s.session_ai_limit or not daily_counter().take(s.daily_ai_limit):
                result = pipeline.extract_clues(video, links, memo, None, frame_label, _rules_only(s))
                result["fallback_reason"] = "오늘 AI 분석 한도에 도달해 규칙 기반 추출로 대체했어요."
                return result
            ss["ai_calls"] = ss.get("ai_calls", 0) + 1
            _CACHE_KEYS[key_args] = time.time()
    return _extract_cached(*key_args, video, links, image, frame_label)


_CACHE_KEYS: dict[tuple, float] = {}  # AI 결과 캐시에 있는 입력 (한도 차감 여부 판단용)


def _is_cached(key_args: tuple) -> bool:
    return time.time() - _CACHE_KEYS.get(key_args, 0.0) < 3300  # 캐시 TTL(3600초)보다 짧게


def _rules_only(s: Settings) -> Settings:
    from dataclasses import replace

    return replace(s, llm_provider="rules")


@st.cache_data(ttl=600, show_spinner=False, max_entries=300)
def _search_cached(query: str, clue_key: str, _clue: dict) -> dict:
    return pipeline.find_candidates(_clue, query, settings())


def search(clue: dict, query: str) -> dict:
    clue_key = "|".join(
        [clue.get("brand", ""), clue.get("category", ""), ",".join(clue.get("colors", [])), clue.get("product_name", "")]
    )
    return _search_cached(query, clue_key, clue)
