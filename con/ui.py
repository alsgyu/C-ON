"""화면 공통 요소: 디자인 토큰·CSS, 배지·칩, 링크 이동 확인 등.

외부에서 온 텍스트(영상 제목, 상품명, AI 출력)는 HTML 로 그리기 전에 반드시 escape 한다.
"""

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
  --con-primary: #E5456E;
  --con-primary-dark: #C7325A;
  --con-primary-soft: #FDEEF2;
  --con-ink: #191F28;
  --con-sub: #6B7684;
  --con-faint: #8B95A1;
  --con-line: #E5E8EB;
  --con-soft: #F7F8FA;
  --con-green: #0E9F6E;
  --con-green-soft: #E7F7F0;
  --con-amber: #B7791F;
  --con-amber-soft: #FFF6E5;
  --con-blue: #3182F6;
  --con-blue-soft: #EAF2FE;
}

html, body {
  font-family: 'Pretendard Variable', Pretendard, -apple-system, BlinkMacSystemFont, system-ui, 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif;
}
/* 테마 글꼴이 아이콘 글리프까지 덮어쓰지 않도록 아이콘 글꼴을 고정 */
[data-testid="stIconMaterial"], span[translate="no"].material-symbols-rounded {
  font-family: 'Material Symbols Rounded' !important;
  font-feature-settings: 'liga' !important;
  -webkit-font-feature-settings: 'liga' !important;
}
[data-testid="stAppViewBlockContainer"], .block-container { padding-top: 4.2rem; max-width: 1180px; }
h1, h2, h3 { letter-spacing: -0.02em; }

.con-noimg { aspect-ratio: 1/1; border-radius: 12px; background: var(--con-soft); color: var(--con-faint);
  display: flex; align-items: center; justify-content: center; font-size: .8rem; }
/* 제품 선택 pill: 가로 스크롤 대신 줄바꿈해 모든 제품이 한눈에 보이게 */
[class*="st-key-pick_"] [data-testid="stButtonGroup"] > div { flex-wrap: wrap; overflow-x: visible; row-gap: .4rem; }
[class*="st-key-pick_"] [data-testid="stButtonGroup"] button { max-width: 100%; height: auto; }
[class*="st-key-pick_"] [data-testid="stButtonGroup"] button p { white-space: normal; text-align: left; }
/* 숨김: 저장소 연결용 요소 */
.st-key-con_bridge { display: none !important; }

/* ---------- 브랜드 / 히어로 ---------- */
.con-brand { display:flex; align-items:baseline; gap:.5rem; margin-bottom:.25rem; }
.con-logo { font-weight:900; font-size:1.55rem; letter-spacing:-0.04em; color:var(--con-ink); }
.con-logo b { color:var(--con-primary); }
.con-tag { font-size:.85rem; color:var(--con-faint); font-weight:600; }

.con-hero { text-align:center; padding: 1.6rem 0 .6rem; }
.con-hero .eyebrow { display:inline-block; font-size:.8rem; font-weight:700; color:var(--con-primary);
  background:var(--con-primary-soft); padding:.32rem .75rem; border-radius:999px; margin-bottom:1rem; }
.con-hero h1 { font-size:2.65rem; line-height:1.22; font-weight:800; color:var(--con-ink); margin:0 0 .8rem; padding:0; }
.con-hero h1 em { font-style:normal; background:linear-gradient(90deg,#E5456E,#FF8A5B); -webkit-background-clip:text;
  background-clip:text; color:transparent; }
.con-hero p { font-size:1.05rem; color:var(--con-sub); margin:0 auto; max-width:620px; line-height:1.6; }
@media (max-width: 640px) { .con-hero h1 { font-size:1.9rem; } .con-hero p { font-size:.95rem; } }

.con-steps { display:grid; grid-template-columns:repeat(3,1fr); gap:.9rem; margin-top:.4rem; }
@media (max-width: 760px) { .con-steps { grid-template-columns:1fr; } }
.con-step { background:var(--con-soft); border-radius:16px; padding:1.1rem 1.15rem; }
.con-step .n { font-size:.78rem; font-weight:800; color:var(--con-primary); }
.con-step .t { font-weight:700; color:var(--con-ink); margin:.25rem 0 .3rem; font-size:1.02rem; }
.con-step .d { color:var(--con-sub); font-size:.88rem; line-height:1.5; }

.con-platforms { display:flex; flex-wrap:wrap; justify-content:center; gap:.45rem; margin:.9rem 0 .2rem; }
.con-pf { font-size:.8rem; font-weight:600; padding:.3rem .7rem; border-radius:999px; border:1px solid var(--con-line); color:var(--con-faint); }
.con-pf.on { color:var(--con-ink); border-color:#191F2833; background:#fff; }
.con-pf.on::before { content:'●'; color:var(--con-green); margin-right:.35rem; font-size:.6rem; vertical-align:middle; }

/* ---------- 입력 폼 ---------- */
.st-key-url_form { background:#fff; border:1px solid var(--con-line); border-radius:20px; padding: .4rem .6rem .2rem;
  box-shadow: 0 8px 28px rgba(25,31,40,.06); }
.st-key-url_form [data-testid="stForm"] { border:none; padding:.6rem .4rem .2rem; }

/* ---------- 섹션 헤더 ---------- */
.con-sec { display:flex; align-items:center; gap:.55rem; margin: .4rem 0 .55rem; }
.con-sec .num { width:1.6rem; height:1.6rem; border-radius:50%; background:var(--con-ink); color:#fff; display:flex;
  align-items:center; justify-content:center; font-size:.8rem; font-weight:800; flex:none; }
.con-sec .ttl { font-weight:800; font-size:1.12rem; color:var(--con-ink); }
.con-sec .sub { color:var(--con-faint); font-size:.85rem; font-weight:500; }

/* ---------- 칩/배지 ---------- */
.con-chips { display:flex; flex-wrap:wrap; gap:.35rem; margin:.2rem 0 .4rem; }
.con-chip { font-size:.8rem; padding:.22rem .6rem; border-radius:8px; background:var(--con-soft); color:var(--con-ink); font-weight:600; }
.con-chip i { font-style:normal; color:var(--con-faint); font-weight:500; margin-right:.3rem; }
.con-chip.brand { background:var(--con-primary-soft); color:var(--con-primary-dark); }
.con-badge { display:inline-flex; align-items:center; gap:.25rem; font-size:.74rem; font-weight:700; padding:.18rem .5rem;
  border-radius:6px; background:var(--con-soft); color:var(--con-sub); margin:0 .25rem .25rem 0; white-space:nowrap; }
.con-badge.green { background:var(--con-green-soft); color:var(--con-green); }
.con-badge.amber { background:var(--con-amber-soft); color:var(--con-amber); }
.con-badge.blue { background:var(--con-blue-soft); color:var(--con-blue); }
.con-badge.pink { background:var(--con-primary-soft); color:var(--con-primary-dark); }
.con-badge.red { background:#FDECEC; color:#D93636; }

/* ---------- 근거 목록 ---------- */
.con-ev { display:flex; gap:.5rem; align-items:flex-start; padding:.42rem 0; border-bottom:1px dashed var(--con-line); font-size:.88rem; }
.con-ev:last-child { border-bottom:none; }
.con-ev .src { flex:none; font-size:.72rem; font-weight:700; color:var(--con-sub); background:var(--con-soft); border-radius:6px; padding:.12rem .45rem; margin-top:.1rem; }
.con-ev .q { color:var(--con-ink); line-height:1.5; word-break:break-all; }

/* ---------- 상품 카드 ---------- */
.con-rank { font-weight:900; font-size:.8rem; color:#fff; background:var(--con-ink); border-radius:6px; padding:.12rem .45rem; margin-right:.35rem; }
.con-rank.top { background:var(--con-primary); }
.con-ptitle { font-weight:700; font-size:.98rem; color:var(--con-ink); line-height:1.42; margin:.3rem 0 .25rem;
  display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.con-pmeta { font-size:.84rem; color:var(--con-sub); }
.con-price { font-weight:800; font-size:1.18rem; color:var(--con-ink); letter-spacing:-0.02em; }
.con-score { display:flex; align-items:center; gap:.5rem; margin:.15rem 0 .35rem; }
.con-score .bar { flex:1; height:6px; background:var(--con-line); border-radius:999px; overflow:hidden; max-width:180px; }
.con-score .bar span { display:block; height:100%; background:linear-gradient(90deg,#FF8A5B,#E5456E); border-radius:999px; }
.con-score .v { font-weight:800; font-size:.86rem; color:var(--con-primary-dark); }
.con-sw { display:inline-flex; align-items:center; gap:.3rem; font-size:.76rem; color:var(--con-sub); margin-right:.6rem; }
.con-sw span.dot { width:.8rem; height:.8rem; border-radius:50%; border:1px solid #0000001a; display:inline-block; }

.con-break { font-size:.83rem; }
.con-break .row { display:grid; grid-template-columns: 5.2rem 1fr 3rem; gap:.5rem; align-items:center; padding:.2rem 0; }
.con-break .lb { color:var(--con-sub); font-weight:600; }
.con-break .why { color:var(--con-faint); font-size:.76rem; grid-column: 2 / 4; margin-top:-.15rem; }
.con-break .bar { height:6px; background:var(--con-line); border-radius:999px; overflow:hidden; }
.con-break .bar span { display:block; height:100%; background:var(--con-ink); }
.con-break .num { text-align:right; font-weight:700; color:var(--con-ink); }

/* ---------- 원본 링크 ---------- */
.con-origin-title { font-weight:700; color:var(--con-ink); font-size:.93rem; line-height:1.4; }
.con-origin-url { font-size:.75rem; color:var(--con-faint); word-break:break-all; }

/* ---------- 왼쪽 고정 패널 ---------- */
@media (min-width: 900px) {
  [data-testid="stColumn"]:has(.st-key-left_panel) { position: sticky; top: 4.4rem; align-self: flex-start; }
}
.con-cap { font-size:.78rem; color:var(--con-faint); margin-top:.2rem; }
.con-meta { font-size:.84rem; color:var(--con-sub); line-height:1.6; }
.con-meta b { color:var(--con-ink); }

.con-items { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:.45rem; margin-top:.55rem; }
.con-item { border:1px solid var(--con-line); border-radius:12px; overflow:hidden; background:var(--con-card, #fff); }
.con-item.on { border-color:var(--con-primary); box-shadow:0 0 0 2px var(--con-primary-soft); }
.con-item img { width:100%; aspect-ratio:1/1; object-fit:cover; display:block; background:var(--con-soft); }
.con-item .l { font-size:.74rem; padding:.3rem .45rem .35rem; line-height:1.3; color:var(--con-ink); font-weight:700; }
.con-item .l span { display:block; color:var(--con-faint); font-weight:500; font-size:.7rem; }
.con-target { display:flex; gap:.7rem; align-items:center; }
.con-target img { width:64px; height:64px; object-fit:cover; border-radius:10px; flex:none; background:var(--con-soft); }
.con-target .t { font-weight:800; font-size:1.02rem; color:var(--con-ink); }
.con-target .s { font-size:.8rem; color:var(--con-sub); margin-top:.15rem; }
.con-note { font-size:.84rem; color:var(--con-sub); background:var(--con-soft); border-radius:12px; padding:.7rem .85rem; line-height:1.55; }
.con-empty { text-align:center; padding:2.4rem 1rem; color:var(--con-sub); }
.con-empty .big { font-size:2.2rem; }
.con-empty .t { font-weight:800; color:var(--con-ink); font-size:1.1rem; margin:.4rem 0 .2rem; }

.con-footer { margin-top:3rem; padding-top:1.2rem; border-top:1px solid var(--con-line); color:var(--con-faint); font-size:.78rem; text-align:center; line-height:1.7; }

/* Streamlit 기본 요소 다듬기 */
[data-testid="stVerticalBlockBorderWrapper"] { border-radius:16px; }
div[data-testid="stExpander"] details { border-radius:12px; }
.stButton > button, .stLinkButton > a, .stDownloadButton > button { border-radius:10px; font-weight:600; }
[data-testid="stImage"] img { border-radius:12px; }
"""


def inject_css() -> None:
    st.html(f"<style>{CSS}</style>")


def brand_header() -> None:
    st.html(
        '<div class="con-brand"><span class="con-logo">C<b>-</b>ON</span>'
        '<span class="con-tag">See-Origin &amp; Now</span></div>'
    )


def section(num: str, title: str, sub: str = "") -> None:
    st.html(
        f'<div class="con-sec"><div class="num">{E(num)}</div><div class="ttl">{E(title)}</div>'
        f'<div class="sub">{E(sub)}</div></div>'
    )


def jpeg_src(data: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


def item_tiles(items: list[dict], selected: str | None = None) -> str:
    """장면에서 인식한 아이템(영역 이미지 + 카테고리·색상) 타일."""
    tiles = []
    for it in items:
        on = " on" if it["id"] == selected else ""
        label = f"{(it.get('colors') or [''])[0]} {it['category']}".strip()
        fl = it.get("frame_label")
        sub = f"{fl} · {it['region']}" if fl and fl != "대표 썸네일" else it["region"]
        tiles.append(
            f'<div class="con-item{on}"><img src="{jpeg_src(it["thumb"])}" alt="{E(label)}">'
            f'<div class="l">{E(label)}<span>{E(sub)} · {round(it["prob"] * 100)}%</span></div></div>'
        )
    return f'<div class="con-items">{"".join(tiles)}</div>'


def badge(text: str, tone: str = "") -> str:
    return f'<span class="con-badge {tone}">{E(text)}</span>'


def chips(items: list[tuple[str, str, str]]) -> str:
    """(라벨, 값, 클래스) 목록 → 칩 HTML."""
    out = []
    for label, value, cls in items:
        if value:
            lab = f"<i>{E(label)}</i>" if label else ""
            out.append(f'<span class="con-chip {cls}">{lab}{E(value)}</span>')
    return f'<div class="con-chips">{"".join(out)}</div>' if out else ""


def swatch(name: str, rgb: tuple | list) -> str:
    r, g, b = rgb
    return f'<span class="con-sw"><span class="dot" style="background:rgb({int(r)},{int(g)},{int(b)})"></span>{E(name)}</span>'


def score_bar(score: float) -> str:
    pct = int(round(score * 100))
    return f'<div class="con-score"><div class="bar"><span style="width:{pct}%"></span></div><div class="v">일치도 {pct}%</div></div>'


def breakdown_html(breakdown: list[dict]) -> str:
    rows = []
    for b in breakdown:
        v = b["value"]
        bar = "" if v is None else f'<div class="bar"><span style="width:{int(v * 100)}%"></span></div>'
        num = "제외" if v is None else f"{int(v * 100)}"
        rows.append(
            f'<div class="row"><div class="lb">{E(b["label"])}</div>{bar or "<div></div>"}'
            f'<div class="num">{num}</div><div class="why">{E(b["why"])}</div></div>'
        )
    return f'<div class="con-break">{"".join(rows)}</div>'


def won(price: int | str | None) -> str:
    try:
        value = int(price)
    except (TypeError, ValueError):
        return ""
    return f"{value:,}원" if value > 0 else ""


TRUST_TONE = {"approved": "green", "unlisted": "amber", "blocked": "red"}
STATUS_TONE = {"ok": "green", "dead": "red", "unknown": "", "unchecked": ""}


def trust_badges(trust: str, status: str | None = None) -> str:
    out = badge("✓ 승인된 쇼핑몰" if trust == "approved" else ("주소 확인 필요" if trust == "unlisted" else "차단"), TRUST_TONE.get(trust, ""))
    if status and status != "unchecked":
        out += badge(verify.LINK_STATUS_LABEL.get(status, "접속 미확인"), STATUS_TONE.get(status, ""))
    return out


def leave_popover(url: str, *, label: str = "판매처로 이동", key: str, title: str = "", price: str = "", primary: bool = True) -> None:
    """외부 이동 전 확인 (제안서 4번 '사용자 승인: 이동 전 확인')."""
    trust = verify.classify(url)
    host = verify.host_of(url)
    with st.popover(label, icon=":material/shopping_bag:", type="primary" if primary else "secondary", width="stretch"):
        st.markdown(f"**{host}** 으로 이동해요")
        st.html(trust_badges(trust))
        if title:
            st.caption(f"{title}{' · ' + price if price else ''}")
        if trust == "approved":
            st.caption("승인된 쇼핑몰 도메인이에요. 결제·배송은 판매처에서 직접 진행돼요.")
        elif trust == "unlisted":
            st.warning("승인 목록에 없는 도메인이에요. 아래 주소가 맞는지 확인한 뒤 이동하세요.", icon=":material/warning:")
        else:
            st.error("안전하지 않은 링크라 열 수 없어요.")
            return
        st.code(unquote(url), language=None, wrap_lines=True)
        st.link_button("확인했어요, 이동하기", url, type="primary", width="stretch", icon=":material/open_in_new:")


def footer() -> None:
    st.html(
        '<div class="con-footer">C-ON · See-Origin &amp; Now — 숏폼 콘텐츠 미표기 제품 정보 탐색 서비스<br>'
        "상품 정보·가격은 각 판매처 기준이며 변동될 수 있어요. C-ON 은 결제를 대신하지 않아요.</div>"
    )
