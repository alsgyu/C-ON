"""C-ON · See-Origin & Now — Streamlit 진입점.

실행: streamlit run app.py
"""

from pathlib import Path

import streamlit as st

ROOT = Path(__file__).parent

st.set_page_config(
    page_title="C-ON · 영상 속 그 제품 찾기",
    page_icon=":material/shopping_bag:",
    layout="wide",
    initial_sidebar_state="collapsed",
    menu_items={
        "About": "C-ON (See-Origin & Now) — 숏폼 영상 속 미표기 패션·뷰티 제품의 원본 출처와 현재 판매처를 찾아 주는 서비스",
    },
)

from con import services, state, ui  # noqa: E402

services.start_vision_warmup()  # 패션 이미지 모델을 백그라운드로 준비 (서버당 한 번)
state.init()
ui.inject_css()
st.logo(str(ROOT / "assets/logo.svg"), size="large")
state.sync_storage()  # 브라우저 저장소를 먼저 읽어야 메뉴의 보관함 개수가 맞게 표시된다

pages = [
    st.Page("views/find.py", title="제품 찾기", icon=":material/search:", default=True, url_path="find"),
    st.Page(
        "views/library.py",
        title=f"보관함 {len(st.session_state.library)}" if st.session_state.library else "보관함",
        icon=":material/favorite:",
        url_path="library",
    ),
    st.Page("views/history.py", title="기록·평가", icon=":material/insights:", url_path="history"),
    st.Page("views/about.py", title="서비스 안내", icon=":material/info:", url_path="about"),
]
page = st.navigation(pages, position="top")
page.run()
ui.footer()
