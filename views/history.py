"""기록·평가 — 실행 기록(입력·단서·검색어·결과·처리 시간)과 사용자 피드백 기반 적중률.

14주차 '결과를 주장과 근거로 나누기': 결과에 대한 주장을 이 화면의 기록으로 뒷받침한다.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import statistics

import streamlit as st

from con import services, state, ui

ss = st.session_state
hist = ss.history

st.html('<div style="font-weight:800;font-size:1.6rem;letter-spacing:-.02em;margin-bottom:.2rem">기록 · 평가</div>')
st.caption("분석할 때마다 입력 조건, 추출한 단서, 검색어, 상위 후보, 처리 시간이 이 브라우저에 기록돼요. 메모 내용과 캡처 이미지는 기록하지 않아요.")

if not hist:
    st.html(
        '<div class="con-empty"><div class="big">📊</div><div class="t">아직 실행 기록이 없어요</div>'
        "<div>제품 찾기를 한 번 실행하면 여기서 결과와 처리 과정을 확인할 수 있어요.</div></div>"
    )
    st.page_link("views/find.py", label="제품 찾으러 가기", icon=":material/search:")
    st.stop()

# ---------------------------------------------------------------- 요약 지표
with_fb = [h for h in hist if h.get("feedback")]
hit_runs = [h for h in with_fb if any(v == 1 for v in h["feedback"].values())]
votes = [v for h in with_fb for v in h["feedback"].values()]
totals = [sum((h.get("timings") or {}).values()) for h in hist if h.get("timings")]
ai_runs = [h for h in hist if h.get("engine") in ("claude", "gemini")]

m1, m2, m3, m4 = st.columns(4)
m1.metric("분석한 영상", f"{len(hist)}회")
m2.metric(
    "Top 후보 적중률",
    f"{len(hit_runs) / len(with_fb) * 100:.0f}%" if with_fb else "–",
    help="피드백을 남긴 분석 중 '같은 상품이에요(👍)'가 하나 이상 있었던 비율",
)
m3.metric("후보 정답 비율", f"{sum(votes) / len(votes) * 100:.0f}%" if votes else "–", help="남긴 👍/👎 중 👍 비율")
m4.metric("평균 처리 시간", f"{statistics.mean(totals) / 1000:.1f}초" if totals else "–", help="영상 수집 + 링크 검증 + 단서 추출 + 검색")
st.caption(
    f"AI 추출 {len(ai_runs)}회 · 규칙 기반 {len(hist) - len(ai_runs)}회 · 피드백 {len(votes)}건 "
    "— 이 지표는 이 브라우저에서 실행한 기록만으로 계산돼요."
)

# ---------------------------------------------------------------- 기록 표
rows = []
for h in hist:
    t = h.get("timings") or {}
    fb = h.get("feedback") or {}
    top = h.get("top3") or []
    rows.append(
        {
            "시각": dt.datetime.fromisoformat(h["ts"]).strftime("%m-%d %H:%M"),
            "영상": h.get("title", ""),
            "장면": h.get("frame", ""),
            "메모": "있음" if h.get("memo_used") else "",
            "엔진": h.get("engine_label", h.get("engine", "")),
            "찾은 제품": ", ".join(h.get("products") or []),
            "선택 제품": h.get("selected", ""),
            "검색어": h.get("query", ""),
            "후보 수": h.get("n_candidates", 0),
            "1위 후보": (top[0]["title"] if top else ""),
            "👍": sum(1 for v in fb.values() if v == 1),
            "👎": sum(1 for v in fb.values() if v == 0),
            "추출(초)": round(t.get("extract", 0) / 1000, 1),
            "전체(초)": round(sum(t.values()) / 1000, 1),
            "대체 사유": h.get("fallback") or "",
        }
    )
st.dataframe(rows, hide_index=True, width="stretch", height=min(420, 38 + 35 * len(rows)))

# ---------------------------------------------------------------- 상세
with st.expander("실행 기록 상세 (근거 자료용)", icon=":material/description:"):
    pick = st.selectbox(
        "기록 선택", range(len(hist)),
        format_func=lambda i: f"{hist[i]['ts'][5:16].replace('T', ' ')} · {hist[i].get('title', '')[:40]}",
    )
    h = hist[pick]
    st.json({k: v for k, v in h.items() if k != "id"}, expanded=2)

# ---------------------------------------------------------------- 내보내기
c1, c2, c3 = st.columns([1.2, 1.2, 1])
buf = io.StringIO()
writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
writer.writeheader()
writer.writerows(rows)
c1.download_button(
    "CSV 내보내기", data=buf.getvalue().encode("utf-8-sig"), file_name=f"con_history_{dt.date.today():%Y%m%d}.csv",
    mime="text/csv", icon=":material/table:", width="stretch",
)
c2.download_button(
    "JSON 내보내기", data=json.dumps(hist, ensure_ascii=False, indent=2), file_name=f"con_history_{dt.date.today():%Y%m%d}.json",
    mime="application/json", icon=":material/data_object:", width="stretch",
)
with c3.popover("기록 지우기", icon=":material/delete:", width="stretch"):
    st.write("이 브라우저의 분석 기록을 모두 지울까요? 보관함은 그대로 남아요.")
    st.button("모두 지우기", type="primary", on_click=state.clear_history)

S = services.settings()
st.caption(f"오늘 서버 전체 AI 호출 {services.daily_counter().used()} / {S.daily_ai_limit}회 · 이 세션 {ss.get('ai_calls', 0)} / {S.session_ai_limit}회")
