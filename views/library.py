"""보관함 — 검토 후 저장한 후보를 다시 열고 원본 장면과 비교한다."""

from __future__ import annotations

import datetime as dt
import json

import streamlit as st

from con import state, ui

E = ui.E
ss = st.session_state

st.html('<div style="font-weight:800;font-size:1.6rem;letter-spacing:-.02em;margin-bottom:.2rem">보관함</div>')
st.caption("검토한 후보 중 저장한 상품만 모여 있어요. 이 브라우저에만 저장되며 서버로 전송되지 않아요.")

items = ss.library
if ss.get("storage_failed"):
    st.warning("브라우저 저장소를 사용할 수 없어 이번 접속 동안만 보관돼요. 아래 '내보내기'로 백업해 두세요.", icon=":material/warning:")

if not items:
    st.html(
        '<div class="con-empty"><div class="big">🤍</div><div class="t">아직 저장한 상품이 없어요</div>'
        "<div>제품 찾기 결과에서 마음에 드는 후보의 '저장' 버튼을 눌러 보세요.</div></div>"
    )
    st.page_link("views/find.py", label="제품 찾으러 가기", icon=":material/search:")
else:
    c1, c2 = st.columns([3, 2], vertical_alignment="center")
    c1.markdown(f"**{len(items)}개** 저장됨")
    q = c2.text_input("보관함 검색", placeholder="상품명·쇼핑몰·영상 제목", label_visibility="collapsed")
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
                st.caption(f"원본 장면 · {x.get('capture_label', '')}")
            with prod_col:
                if p.get("image"):
                    st.image(p["image"], width="stretch")
                else:
                    st.html('<div class="con-noimg">이미지 없음</div>')
                st.caption("저장한 상품")
            with body:
                saved = dt.datetime.fromisoformat(x["saved_at"]).strftime("%Y.%m.%d %H:%M") if x.get("saved_at") else ""
                badges = "".join(ui.badge(b, "blue") for b in x.get("badges", []))
                if x.get("score") is not None:
                    badges += ui.badge(f"일치도 {int(x['score'] * 100)}%", "pink")
                price = ui.won(p.get("price"))
                st.html(
                    f"<div>{badges}</div>"
                    f'<div class="con-ptitle">{E(p["title"])}</div>'
                    f'<div class="con-pmeta">{E(p.get("mall", ""))}{" · 저장 당시 " + price if price else ""}</div>'
                    f'<div class="con-cap" style="margin-top:.35rem">영상: {E(x["video"]["title"])}<br>'
                    f'찾은 단서: {E(x["clue"]["label"])} · 검색어 “{E(x["clue"]["query"])}” · 저장 {saved}</div>'
                )
                b1, b2, b3 = st.columns(3)
                with b1:
                    ui.leave_popover(p["link"], key=f"lib_go_{x['id']}", title=p["title"], price=ui.won(p.get("price")))
                b2.link_button("영상 다시 보기", x["video"]["url"], icon=":material/smart_display:", width="stretch")
                b3.button("삭제", key=f"lib_rm_{x['id']}", on_click=state.remove_item, args=(x["id"],), icon=":material/delete:", width="stretch")
    st.caption("가격·재고는 판매처에서 바뀔 수 있어요. 이동 전에 최신 정보를 확인하세요.")

st.divider()
with st.expander("백업 · 다른 기기로 옮기기", icon=":material/sync:"):
    st.download_button(
        "보관함 내보내기 (JSON)",
        data=json.dumps(items, ensure_ascii=False, indent=2),
        file_name=f"con_library_{dt.date.today():%Y%m%d}.json",
        mime="application/json",
        icon=":material/download:",
        disabled=not items,
    )
    up = st.file_uploader("내보낸 파일 가져오기", type=["json"], key="lib_import")
    if up is not None and st.button("가져오기", icon=":material/upload:"):
        try:
            data = json.loads(up.getvalue().decode("utf-8"))
            added = state.import_library(data if isinstance(data, list) else [])
            st.success(f"{added}개를 가져왔어요.")
            st.rerun()
        except (ValueError, UnicodeDecodeError):
            st.error("보관함 파일 형식이 아니에요.")
