"""C-ON Streamlit 진입점."""

from pathlib import Path

import streamlit as st

ROOT = Path(__file__).parent

st.set_page_config(
    page_title="C-ON",
    page_icon=":material/shopping_bag:",
    layout="wide",
    initial_sidebar_state="collapsed",
)

from con import services, state, ui  # noqa: E402

services.start_vision_warmup()
state.init()
ui.inject_css()
st.logo(str(ROOT / "assets/logo.svg"), size="medium")
go_home = state.sync_storage()

pages = [
    st.Page("views/find.py", title="검색", icon=":material/search:", default=True, url_path="find"),
    st.Page(
        "views/library.py",
        title=f"보관함 {len(st.session_state.library)}" if st.session_state.library else "보관함",
        icon=":material/favorite_border:",
        url_path="library",
    ),
    st.Page("views/history.py", title="기록", icon=":material/history:", url_path="history"),
    st.Page("views/about.py", title="정보", icon=":material/info:", url_path="about"),
]
page = st.navigation(pages, position="top")
if go_home and page.url_path != "find":
    st.switch_page("views/find.py")
page.run()
