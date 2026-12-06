"""검색 기록."""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import statistics

import streamlit as st

from con import state

ss = st.session_state
hist = ss.history

st.html('<div style="font-weight:800;font-size:1.5rem;letter-spacing:-.025em;margin-bottom:.8rem">기록</div>')

if not hist:
    st.html('<div class="con-empty"><div class="t">검색 기록이 없습니다</div></div>')
    st.page_link("views/find.py", label="검색으로 이동", icon=":material/search:")
    st.stop()

totals = [sum((h.get("timings") or {}).values()) for h in hist if h.get("timings")]
m1, m2 = st.columns(2)
m1.metric("검색 횟수", f"{len(hist)}회")
m2.metric("평균 소요 시간", f"{statistics.mean(totals) / 1000:.1f}초" if totals else "-")

rows = []
for h in hist:
    t = h.get("timings") or {}
    top = h.get("top3") or []
    rows.append(
        {
            "시각": dt.datetime.fromisoformat(h["ts"]).strftime("%m-%d %H:%M"),
            "영상": h.get("title", ""),
            "찾은 제품": ", ".join(h.get("products") or []),
            "검색어": h.get("query", ""),
            "1위 상품": (top[0]["title"] if top else ""),
            "소요(초)": round(sum(t.values()) / 1000, 1),
        }
    )
st.dataframe(rows, hide_index=True, width="stretch", height=min(420, 38 + 35 * len(rows)))

c1, c2, c3 = st.columns([1.2, 1.2, 1])
buf = io.StringIO()
writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
writer.writeheader()
writer.writerows(rows)
c1.download_button(
    "CSV 저장", data=buf.getvalue().encode("utf-8-sig"), file_name=f"con_history_{dt.date.today():%Y%m%d}.csv",
    mime="text/csv", width="stretch",
)
c2.download_button(
    "JSON 저장", data=json.dumps(hist, ensure_ascii=False, indent=2), file_name=f"con_history_{dt.date.today():%Y%m%d}.json",
    mime="application/json", width="stretch",
)
with c3.popover("기록 삭제", width="stretch"):
    st.button("모두 삭제", type="primary", on_click=state.clear_history, width="stretch")
