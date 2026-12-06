"""서비스 정보 및 연결 상태."""

from __future__ import annotations

import streamlit as st

from con import services, ui
from con.sources import PLATFORMS

E = ui.E
S = services.settings()

st.html(
    """
<style>
.ab-h { font-weight:800; font-size:1.5rem; letter-spacing:-.025em; margin-bottom:1rem; color:#111111; }
.ab-sub { font-weight:700; font-size:1.05rem; letter-spacing:-.02em; margin:1.6rem 0 .65rem; color:#111111; }
.ab-tbl { width:100%; border-collapse:collapse; font-size:.9rem; }
.ab-tbl th { text-align:left; background:#F5F5F5; padding:.65rem .8rem; color:#111111; font-weight:700; border-bottom:1px solid #E5E5E5; }
.ab-tbl td { padding:.65rem .8rem; border-bottom:1px solid #E5E5E5; color:#111111; }
.ab-ok { font-weight:700; color:#111111; }
.ab-off { color:#767676; }
</style>
<div class="ab-h">서비스 정보</div>
"""
)


def _row(label: str, ok: bool, on: str, off: str) -> str:
    cls = "ab-ok" if ok else "ab-off"
    return f'<tr><td>{E(label)}</td><td class="{cls}">{E(on if ok else off)}</td></tr>'


st.html(
    '<table class="ab-tbl"><tr><th style="width:30%">항목</th><th>상태</th></tr>'
    + _row("영상 분석", S.ai_engine != "rules", "연결됨", "미연결")
    + _row("쇼핑 검색", S.shopping_enabled, "연결됨", "미연결")
    + _row("유튜브 수집", bool(S.youtube_api_key), "연결됨", "기본 모드")
    + "</table>"
    + '<div class="ab-sub">지원 플랫폼</div>'
    + '<table class="ab-tbl"><tr><th style="width:30%">플랫폼</th><th>지원 상태</th></tr>'
    + "".join(_row(p["label"], p["status"] == "available", "지원", "준비중") for p in PLATFORMS.values())
    + "</table>"
)
