"""환경 설정.

키는 Streamlit secrets(.streamlit/secrets.toml 또는 Streamlit Cloud의 Secrets 설정)에서
먼저 찾고, 없으면 환경 변수에서 찾는다. 어떤 키도 없으면 해당 기능은 자동으로
규칙 기반/바로가기 모드로 내려간다(서비스는 멈추지 않는다).
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def secret(name: str, default: str | None = None) -> str | None:
    try:
        import streamlit as st

        if name in st.secrets:
            value = st.secrets[name]
            if value not in (None, ""):
                return str(value)
    except Exception:  # secrets.toml 이 없거나 Streamlit 밖에서 실행되는 경우
        pass
    value = os.environ.get(name)
    return value if value not in (None, "") else default


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str | None
    claude_model: str
    claude_effort: str
    gemini_api_key: str | None
    gemini_model: str
    llm_provider: str  # auto | claude | gemini | rules
    naver_client_id: str | None
    naver_client_secret: str | None
    youtube_api_key: str | None
    daily_ai_limit: int
    session_ai_limit: int

    @property
    def ai_engine(self) -> str:
        """실제로 사용할 단서 추출 엔진 이름."""
        pref = self.llm_provider
        if pref == "rules":
            return "rules"
        if pref in ("auto", "claude") and self.anthropic_api_key:
            return "claude"
        if pref in ("auto", "gemini") and self.gemini_api_key:
            return "gemini"
        if pref == "claude" and not self.anthropic_api_key and self.gemini_api_key:
            return "gemini"
        return "rules"

    @property
    def ai_engine_label(self) -> str:
        return {
            "claude": f"Claude ({self.claude_model})",
            "gemini": f"Gemini ({self.gemini_model})",
            "rules": "규칙 기반 추출",
        }[self.ai_engine]

    @property
    def shopping_enabled(self) -> bool:
        return bool(self.naver_client_id and self.naver_client_secret)


def _int(name: str, default: int) -> int:
    try:
        return int(secret(name, str(default)) or default)
    except ValueError:
        return default


def load_settings() -> Settings:
    return Settings(
        anthropic_api_key=secret("ANTHROPIC_API_KEY"),
        claude_model=secret("CLAUDE_MODEL", "claude-opus-5-5") or "claude-opus-5-5",
        claude_effort=secret("CLAUDE_EFFORT", "low") or "low",
        gemini_api_key=secret("GEMINI_API_KEY"),
        gemini_model=secret("GEMINI_MODEL", "gemini-flash-latest") or "gemini-flash-latest",
        llm_provider=(secret("LLM_PROVIDER", "auto") or "auto").lower(),
        naver_client_id=secret("NAVER_CLIENT_ID"),
        naver_client_secret=secret("NAVER_CLIENT_SECRET"),
        youtube_api_key=secret("YOUTUBE_API_KEY"),
        daily_ai_limit=_int("DAILY_AI_LIMIT", 300),
        session_ai_limit=_int("SESSION_AI_LIMIT", 30),
    )
