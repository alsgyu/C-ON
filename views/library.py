"""보관함."""

from __future__ import annotations

import datetime as dt
import json

import streamlit as st

from con import state, ui

E = ui.E
ss = st.session_state

st.html('<div style="font-weight:800;font-size:1.5rem;letter-spacing:-.025em;margin-bottom:.8rem">보관함</div>')

items = ss.library
if not items:
    st.html('<div class="con-empty"><div class="t">저장한 상품이 없습니다</div></div>')
    st.page_link("views/find.py", label="검색으로 이동", icon=":material/search:")
else:
    c1, c2 = st.columns([3, 2], vertical_alignment="center")
    c1.markdown(f"**{len(items)}개**")
    q = c2.text_input("검색", placeholder="상품명 또는 쇼핑몰 검색", label_visibility="collapsed")
    shown = [
        x for x in items
        if not q or q.lower() in " ".join([x["product"]["title"], x["product"].get("mall", ""), x["video"]["title"]]).lower()
    ]
    for x in shown:
        p = x["product"]
        with st.container(border=True):
            cap_col, prod_col, body = st.columns([1, 1, 3], gap="medium")
            with cap_col:
                if x.get("capture"):
                    st.image(x["capture"], width="stretch")
            with prod_col:
                if p.get("image"):
                    st.image(p["image"], width="stretch")
                else:
                    st.html('<div class="con-noimg">이미지 없음</div>')
            with body:
                price = ui.won(p.get("price"))
                st.html(
                    f'<div class="con-mall">{E(p.get("mall", ""))}</div>'
                    f'<div class="con-ptitle">{E(p["title"])}</div>'
                    + (f'<div class="con-price">{price}</div>' if price else "")
                )
                b1, b2, b3 = st.columns(3)
                with b1:
                    ui.leave_popover(p["link"], key=f"lib_go_{x['id']}", title=p["title"], price=price)
                b2.link_button("영상 보기", x["video"]["url"], width="stretch")
                b3.button("삭제", key=f"lib_rm_{x['id']}", on_click=state.remove_item, args=(x["id"],), width="stretch")

st.space("medium")
with st.expander("내보내기 및 가져오기"):
    st.download_button(
        "JSON 내보내기",
        data=json.dumps(items, ensure_ascii=False, indent=2),
        file_name=f"con_library_{dt.date.today():%Y%m%d}.json",
        mime="application/json",
        disabled=not items,
    )
    up = st.file_uploader("파일 가져오기", type=["json"], key="lib_import")
    if up is not None and st.button("가져오기"):
        try:
            data = json.loads(up.getvalue().decode("utf-8"))
            added = state.import_library(data if isinstance(data, list) else [])
            st.success(f"{added}개를 가져왔습니다.")
            st.rerun()
        except (ValueError, UnicodeDecodeError):
            st.error("올바른 파일 형식이 아닙니다.")
