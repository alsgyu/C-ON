"""화면 공통 요소: 모노톤 커머스 스타일 CSS, 카드 구성 요소, 링크 이동 확인."""

from __future__ import annotations

import base64
import html
from urllib.parse import unquote

import streamlit as st

from . import verify

E = html.escape

CSS = """
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css');

:root {
  --con-ink: #111111;
  --con-sub: #555555;
  --con-muted: #767676;
  --con-line: #E5E5E5;
  --con-soft: #F5F5F5;
  --con-bg: #FFFFFF;
}

html, body {
  font-family: 'Pretendard Variable', Pretendard, -apple-system, BlinkMacSystemFont, system-ui, 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif;
  color: var(--con-ink);
  background: var(--con-bg);
}
[data-testid="stIconMaterial"], span[translate="no"].material-symbols-rounded {
  font-family: 'Material Symbols Rounded' !important;
  font-feature-settings: 'liga' !important;
  -webkit-font-feature-settings: 'liga' !important;
}
[data-testid="stAppViewBlockContainer"], .block-container {
  padding-top: 3.8rem;
  padding-bottom: 3rem;
  max-width: 1120px;
}
h1, h2, h3 { letter-spacing: -0.025em; }

.con-noimg {
  aspect-ratio: 1/1;
  border-radius: 4px;
  background: var(--con-soft);
  color: var(--con-muted);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: .8rem;
}

/* 제품 선택 탭: 깔끔한 사각 칩 */
[class*="st-key-pick_"] [data-testid="stButtonGroup"] > div {
  flex-wrap: wrap;
  overflow-x: visible;
  row-gap: .4rem;
}
[class*="st-key-pick_"] [data-testid="stButtonGroup"] button {
  max-width: 100%;
  height: auto;
  border-radius: 4px !important;
}
[class*="st-key-pick_"] [data-testid="stButtonGroup"] button p {
  white-space: normal;
  text-align: left;
}
.st-key-con_bridge { display: none !important; }

/* 랜딩 */
.con-hero {
  text-align: left;
  padding: 2.2rem 0 1.2rem;
}
.con-hero h1 {
  font-size: 2rem;
  line-height: 1.25;
  font-weight: 800;
  color: var(--con-ink);
  margin: 0;
  padding: 0;
  letter-spacing: -0.03em;
}
@media (max-width: 640px) {
  .con-hero { padding: 1.2rem 0 .8rem; }
  .con-hero h1 { font-size: 1.55rem; }
}

/* 섹션 제목 */
.con-sec {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin: 1.2rem 0 .65rem;
  padding-bottom: .45rem;
  border-bottom: 1.5px solid var(--con-ink);
}
.con-sec .ttl {
  font-weight: 700;
  font-size: 1.02rem;
  color: var(--con-ink);
  letter-spacing: -0.02em;
}
.con-sec .sub {
  color: var(--con-sub);
  font-size: .82rem;
  font-weight: 500;
}

/* 태그 / 배지 (모노톤) */
.con-chips {
  display: flex;
  flex-wrap: wrap;
  gap: .35rem;
  margin: .35rem 0 0;
}
.con-chip {
  font-size: .78rem;
  padding: .2rem .55rem;
  border-radius: 2px;
  background: var(--con-soft);
  color: var(--con-ink);
  font-weight: 500;
}
.con-chip.brand {
  background: var(--con-ink);
  color: #FFFFFF;
  font-weight: 600;
}
.con-badge {
  display: inline-flex;
  align-items: center;
  font-size: .72rem;
  font-weight: 600;
  padding: .16rem .45rem;
  border-radius: 2px;
  background: var(--con-soft);
  color: var(--con-sub);
  margin: 0 .3rem .25rem 0;
  white-space: nowrap;
}
.con-badge.dark {
  background: var(--con-ink);
  color: #FFFFFF;
}
.con-badge.red {
  background: #FDECEC;
  color: #C92A2A;
}

/* 상품 카드 */
.con-rank {
  font-weight: 700;
  font-size: .75rem;
  color: var(--con-sub);
  margin-right: .45rem;
}
.con-rank.top {
  color: var(--con-ink);
}
.con-mall {
  font-size: .8rem;
  font-weight: 600;
  color: var(--con-sub);
}
.con-ptitle {
  font-weight: 600;
  font-size: .95rem;
  color: var(--con-ink);
  line-height: 1.4;
  margin: .22rem 0 .35rem;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.con-price {
  font-weight: 800;
  font-size: 1.12rem;
  color: var(--con-ink);
  letter-spacing: -0.02em;
  margin-bottom: .5rem;
}
.con-pmeta {
  font-size: .82rem;
  color: var(--con-sub);
}

/* 원본 링크 */
.con-origin-title {
  font-weight: 600;
  color: var(--con-ink);
  font-size: .92rem;
  line-height: 1.4;
  margin: .15rem 0 .25rem;
}
.con-origin-url {
  font-size: .78rem;
  color: var(--con-sub);
  margin-bottom: .45rem;
}

/* 왼쪽 고정 패널 */
@media (min-width: 900px) {
  [data-testid="stColumn"]:has(.st-key-left_panel) {
    position: sticky;
    top: 4rem;
    align-self: flex-start;
  }
}
.con-meta {
  font-size: .88rem;
  color: var(--con-sub);
  line-height: 1.5;
  margin-top: .6rem;
}
.con-meta b {
  color: var(--con-ink);
  display: block;
  margin-bottom: .15rem;
}
.con-target {
  display: flex;
  gap: .75rem;
  align-items: center;
}
.con-target img {
  width: 56px;
  height: 56px;
  object-fit: cover;
  border-radius: 4px;
  flex: none;
  background: var(--con-soft);
}
.con-target .t {
  font-weight: 700;
  font-size: 1.05rem;
  color: var(--con-ink);
}

.con-empty {
  text-align: center;
  padding: 3rem 1rem;
  color: var(--con-sub);
}
.con-empty .t {
  font-weight: 700;
  color: var(--con-ink);
  font-size: 1rem;
}

/* Streamlit 기본 위젯을 깔끔한 커머스 톤으로 통일 */
[data-testid="stVerticalBlockBorderWrapper"] {
  border-radius: 6px !important;
  border-color: var(--con-line) !important;
}
div[data-testid="stExpander"] details {
  border-radius: 4px !important;
  border-color: var(--con-line) !important;
}
.stButton > button, .stLinkButton > a, .stDownloadButton > button {
  border-radius: 4px !important;
  font-weight: 600 !important;
}
[data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea {
  border-radius: 4px !important;
}
[data-testid="stFileUploaderDropzone"] {
  border-radius: 4px !important;
  border: 1px solid var(--con-line) !important;
  background: var(--con-soft) !important;
  padding: .65rem .8rem !important;
}
[data-testid="stImage"] img {
  border-radius: 4px !important;
}
"""


def inject_css() -> None:
    st.html(f"<style>{CSS}</style>")


def section(title: str, sub: str = "") -> None:
    right = f'<div class="sub">{E(sub)}</div>' if sub else ""
    st.html(f'<div class="con-sec"><div class="ttl">{E(title)}</div>{right}</div>')


def jpeg_src(data: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


def badge(text: str, tone: str = "") -> str:
    return f'<span class="con-badge {tone}">{E(text)}</span>'


def chips(items: list[tuple[str, str]]) -> str:
    """(값, 클래스) 목록 -> 깔끔한 태그 HTML."""
    out = [f'<span class="con-chip {cls}">{E(val)}</span>' for val, cls in items if val]
    return f'<div class="con-chips">{"".join(out)}</div>' if out else ""


def won(price: int | str | None) -> str:
    try:
        value = int(price)
    except (TypeError, ValueError):
        return ""
    return f"{value:,}원" if value > 0 else ""


def leave_popover(
    url: str,
    *,
    label: str = "구매하기",
    key: str,
    title: str = "",
    price: str = "",
    primary: bool = True,
) -> None:
    """외부 판매처 이동."""
    trust = verify.classify(url)
    host = verify.host_of(url)
    with st.popover(label, type="primary" if primary else "secondary", width="stretch"):
        st.markdown(f"**{host}**")
        if trust == "blocked":
            st.error("열 수 없는 링크입니다.")
            return
        if title:
            st.write(f"{title} {price}".strip())
        st.code(unquote(url), language=None, wrap_lines=True)
        st.link_button("판매처로 이동", url, type="primary", width="stretch")
