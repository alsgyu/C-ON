"""제품 찾기 — 링크 입력 → 단서 확인 → 원본 출처·현재 판매처 비교."""

from __future__ import annotations

import time

import streamlit as st

from con import imaging, origin, rank, services, state, ui, verify
from con.lexicon import category_group
from con.search import links as shortcut_links
from con.sources import PLATFORMS, detect_platform
from con.sources.youtube import parse_video_id

E = ui.E
ss = st.session_state
S = services.settings()

EXAMPLES = [
    ("남성 가디건 코디 Shorts", "https://www.youtube.com/shorts/Gx4xZ8arB_o"),
    ("립 틴트 추천 TOP5", "https://www.youtube.com/watch?v=qmWAIDv9__8"),
]
SORT_SCORE, SORT_IMAGE, SORT_PRICE = "일치도순", "이미지 유사도순", "낮은 가격순"


# =====================================================================  처리
def _frame(a: dict, key: str) -> dict | None:
    return next((f for f in a["video"]["frames"] if f["key"] == key), None)


def _image_for(a: dict) -> tuple[bytes | None, str]:
    if a["frame_key"] == "upload" and a.get("upload"):
        return a["upload"], "사용자가 직접 올린 캡처"
    f = _frame(a, a["frame_key"]) or a["video"]["frames"][0]
    return services.load_image(f["url"]), f["label"]


def _top3(res: dict) -> list[dict]:
    return [
        {"title": p["title"], "mall": p["mall"], "price": p["price"], "score": p["score"], "id": p["id"]}
        for p in res.get("candidates", [])[:3]
    ]


def _vision_item(a: dict, clue: dict) -> dict | None:
    """단서와 연결된 장면 속 아이템 (영역 이미지·임베딩)."""
    ref = clue.get("vision_ref")
    return next((it for it in a.get("vision") or [] if it["id"] == ref), None) if ref else None


def _search(a: dict, sel: int, query: str) -> None:
    clue = a["clues"]["products"][sel]
    t0 = time.perf_counter()
    item = _vision_item(a, clue)
    res = services.search(clue, query, item["emb"] if item else None)
    a.update(sel=sel, query=query, search=res)
    a["timings"]["search"] = int((time.perf_counter() - t0) * 1000)
    state.update_history(
        a["run_id"], selected=clue["label"], query=query, n_candidates=len(res["candidates"]),
        top3=_top3(res), searches=a.get("searches", 0) + 1, search_error=res.get("error"),
    )
    a["searches"] = a.get("searches", 0) + 1


def _extra_frames_for(a: dict) -> list[tuple[str, bytes]]:
    """기본 자동 분석(대표 썸네일)일 때는 초반·중간·후반 프레임까지 함께 넘겨 영상 전반을 훑는다."""
    if a["frame_key"] != "cover":
        return []
    frames = services.load_frames(a["video"])
    return [(lb, d) for lb, d in frames if lb != "대표 썸네일"]


def _detect(a: dict) -> None:
    image, label = _image_for(a)
    a["frame_label"] = label
    t0 = time.perf_counter()
    # 유튜브 쇼츠 썸네일·프레임은 가로 화면 가운데에 세로 영상이 들어 있어 가운데만 잘라 본다
    is_short = a["video"]["is_short"] and a["frame_key"] != "upload"
    if a["frame_key"] == "cover":
        all_frames = services.load_frames(a["video"])
        if len(all_frames) > 1:
            a["vision"], a["vision_error"] = services.detect_items_multi(all_frames, is_short)
            a["frame_label"] = f"대표 썸네일 외 {len(all_frames) - 1}장 자동 스캔"
        else:
            a["vision"], a["vision_error"] = services.detect_items(image, is_short)
    else:
        a["vision"], a["vision_error"] = services.detect_items(image, is_short)
    a["timings"]["vision"] = int((time.perf_counter() - t0) * 1000)


def _extract(a: dict) -> None:
    image, label = _image_for(a)
    if "vision" not in a or a.get("vision_frame") != (a["frame_key"], services.digest(image)):
        _detect(a)
        a["vision_frame"] = (a["frame_key"], services.digest(image))
    extra = _extra_frames_for(a)
    t0 = time.perf_counter()
    a["clues"] = services.extract(a["video"], a["links"], a["memo"], image, a.get("frame_label") or label, a["vision"], extra)
    a["timings"]["extract"] = int((time.perf_counter() - t0) * 1000)
    a["capture_colors"] = (
        services.image_colors(services.digest(image), image, 0.6, False) if image else []
    )


def run_analysis(url: str, upload: bytes | None, memo: str) -> None:
    platform = detect_platform(url)
    if platform is None:
        st.error("링크를 확인해 주세요. 유튜브 영상(Shorts 포함) 주소를 붙여넣으면 돼요.", icon=":material/link_off:")
        return
    if platform != "youtube":
        st.info(
            f"{PLATFORMS[platform]['label']} 링크는 준비 중이에요. 지금은 유튜브(Shorts·일반 영상) 링크만 분석할 수 있어요.",
            icon=":material/schedule:",
        )
        return
    vid, short = parse_video_id(url)
    if not vid:
        st.error("유튜브 영상 주소에서 영상 ID 를 찾지 못했어요. 공유 버튼으로 복사한 링크를 붙여넣어 주세요.", icon=":material/link_off:")
        return

    a = {"timings": {}, "memo": memo.strip(), "upload": upload, "frame_key": "upload" if upload else "cover", "sel": 0}
    with st.status("영상을 분석하고 있어요…", expanded=True) as status:
        st.write("① 영상 정보와 댓글을 불러오는 중")
        t0 = time.perf_counter()
        try:
            a["video"] = services.load_video(vid, short)
        except LookupError as e:
            status.update(label="영상을 불러오지 못했어요", state="error")
            st.error(str(e))
            return
        except Exception:
            status.update(label="영상을 불러오지 못했어요", state="error")
            st.error("잠시 후 다시 시도해 주세요. 네트워크 상태나 YouTube 응답에 문제가 있을 수 있어요.")
            return
        a["timings"]["video"] = int((time.perf_counter() - t0) * 1000)
        v = a["video"]
        st.write(f"　✓ 「{ui.E(v['title'][:40])}」 · 댓글 {len(v['comments'])}개 확인")

        st.write("② 크리에이터가 남긴 링크를 확인하는 중")
        t0 = time.perf_counter()
        a["links"] = services.load_links(vid, v)
        a["timings"]["links"] = int((time.perf_counter() - t0) * 1000)
        st.write(f"　✓ 원본 링크 {len(a['links'])}개 검증")

        st.write("③ 패션 이미지 모델이 영상 여러 장면에서 착용 아이템을 살펴보는 중")
        image, _ = _image_for(a)
        _detect(a)
        a["vision_frame"] = (a["frame_key"], services.digest(image))
        if a["vision"]:
            st.write("　✓ " + ", ".join(f"{it['region']} {(it['colors'] or [''])[0]} {it['category']}" for it in a["vision"]))
        else:
            st.write(f"　· {a.get('vision_error') or '뚜렷한 패션 아이템을 찾지 못했어요'} — 텍스트 단서로 계속할게요")

        if S.ai_engine == "gemini":
            st.write("④ Gemini AI가 쇼츠 영상(장면·자막·음성)과 댓글에서 제품 단서를 정리하는 중")
        elif S.ai_engine == "claude":
            st.write("④ Claude AI가 여러 장면과 댓글에서 제품 단서를 정리하는 중")
        else:
            st.write("④ 규칙 엔진이 장면과 텍스트에서 제품 단서를 정리하는 중")
        _extract(a)
        n = len(a["clues"]["products"])
        mode_note = " · 영상 전체 시청" if a["clues"].get("watched_video") else ""
        st.write(f"　✓ 제품 단서 {n}개{mode_note}")

        a["run_id"] = state.add_history(
            {
                "video_id": vid, "title": v["title"], "url": v["url"], "channel": v["channel"],
                "frame": a["frame_label"], "uploaded": bool(upload), "memo_used": bool(a["memo"]),
                "engine": a["clues"]["engine"], "engine_label": a["clues"]["engine_label"],
                "fallback": a["clues"].get("fallback_reason"),
                "products": [p["label"] for p in a["clues"]["products"]],
                "vision": [f"{(it['colors'] or [''])[0]} {it['category']}".strip() for it in a["vision"]],
                "n_links": len(a["links"]), "timings": a["timings"],
            }
        )
        if n:
            st.write("⑤ 판매처를 찾고 검증하는 중")
            first = a["clues"]["products"][0]
            _search(a, 0, first["queries"][0])
            if a["search"].get("enabled"):
                st.write(f"　✓ 후보 {len(a['search']['candidates'])}개")
            else:
                st.write("　✓ 쇼핑몰 검색 바로가기 준비")
        else:
            a["search"] = None
        state.update_history(a["run_id"], timings=a["timings"])
        status.update(label="분석 완료", state="complete", expanded=False)
    ss.analysis = a
    st.rerun()


# =====================================================================  콜백
def _reset() -> None:
    ss.analysis = None


def _start_example(url: str) -> None:
    ss.pending_url = url


def _save(a: dict, p: dict) -> None:
    if a["frame_key"] == "upload" and a.get("upload"):
        capture = imaging.data_url(a["upload"], 240)
    else:
        f = _frame(a, a["frame_key"]) or a["video"]["frames"][0]
        capture = f["url"]
    clue = a["clues"]["products"][a["sel"]]
    state.save_item(
        {
            "product": {k: p.get(k) for k in ("id", "title", "link", "image", "price", "mall", "brand", "domain", "trust")},
            "score": p.get("score"),
            "badges": p.get("badges", []),
            "clue": {"label": clue["label"], "query": a["query"]},
            "video": {"id": a["video"]["video_id"], "title": a["video"]["title"], "url": a["video"]["url"], "channel": a["video"]["channel"]},
            "capture": capture,
            "capture_label": a["frame_label"],
        }
    )
    st.toast("보관함에 저장했어요", icon=":material/favorite:")


def _unsave(pid: str) -> None:
    state.remove_product(pid)
    st.toast("보관함에서 뺐어요")


def _feedback(run_id: str, pid: str, key: str) -> None:
    state.set_feedback(run_id, pid, ss.get(key))


# =====================================================================  랜딩
def landing() -> None:
    st.html(
        '<div class="con-hero"><span class="eyebrow">숏폼 속 미표기 제품 탐색</span>'
        "<h1>영상 속 그 제품,<br><em>원본</em>부터 <em>지금 살 곳</em>까지</h1>"
        "<p>유튜브 Shorts·영상 링크만 붙여넣으세요. 설명·댓글·장면에서 단서를 찾아 "
        "크리에이터가 남긴 원본 링크와 지금 구매할 수 있는 판매처를 근거와 함께 보여 드려요.</p></div>"
    )
    _, mid, _ = st.columns([1, 6, 1])
    with mid:
        with st.container(key="url_form"):
            with st.form("analyze", border=False, enter_to_submit=True):
                c1, c2 = st.columns([5, 1.3], vertical_alignment="bottom")
                url = c1.text_input(
                    "유튜브 링크", placeholder="youtube.com/shorts/… 링크 붙여넣기",
                    label_visibility="collapsed",
                )
                go = c2.form_submit_button("제품 찾기", type="primary", width="stretch", icon=":material/search:")
                with st.expander("캡처·메모 추가 (선택) — 찾는 제품을 콕 집어 알려 주세요", icon=":material/add_photo_alternate:"):
                    up = st.file_uploader(
                        "제품이 잘 보이는 화면 캡처 1장", type=["png", "jpg", "jpeg", "webp"],
                        help="캡처 이미지는 분석에만 쓰이고 서버에 저장되지 않아요.",
                    )
                    memo = st.text_area(
                        "찾는 제품 메모", placeholder="예) 0:12에 나온 빨간 가디건 / 입술에 바른 코랄 틴트", height=80,
                        help="설명·댓글을 불러오지 못한 영상이라면 여기 붙여넣어도 돼요.",
                    )
        st.html('<div style="text-align:center;color:#8B95A1;font-size:.82rem;margin:.9rem 0 .35rem">예시 영상으로 바로 체험해 보세요</div>')
        ex_cols = st.columns(len(EXAMPLES))
        for col, (label, url_ex) in zip(ex_cols, EXAMPLES):
            col.button(label, key=f"ex_{url_ex}", on_click=_start_example, args=(url_ex,), width="stretch", icon=":material/play_circle:")

        pending = ss.pop("pending_url", None)
        if go and url.strip():
            run_analysis(url.strip(), up.getvalue() if up else None, memo or "")
        elif go:
            st.warning("분석할 유튜브 링크를 붙여넣어 주세요.", icon=":material/link:")
        elif pending:
            run_analysis(pending, None, "")

    st.space("medium")
    st.html(
        '<div class="con-steps">'
        '<div class="con-step"><div class="n">STEP 1</div><div class="t">링크 붙여넣기</div>'
        '<div class="d">유튜브 Shorts·영상 링크 하나면 충분해요. 원하면 캡처 1장과 메모를 더해 찾는 제품을 지정하세요.</div></div>'
        '<div class="con-step"><div class="n">STEP 2</div><div class="t">AI 단서 추출</div>'
        '<div class="d">설명·댓글·해시태그의 줄임말과 장면 속 색상·소재를 검색 키워드로 정리하고, 근거를 함께 보여 드려요.</div></div>'
        '<div class="con-step"><div class="n">STEP 3</div><div class="t">원본 · 지금 판매처 비교</div>'
        '<div class="d">크리에이터 원본 링크와 공식 쇼핑 검색 결과를 검증해 Top 3로 비교하고, 마음에 들면 보관함에 저장해요.</div></div>'
        "</div>"
    )
    pf = "".join(
        f'<span class="con-pf {"on" if p["status"] == "available" else ""}">{E(p["label"])}'
        f'{"" if p["status"] == "available" else " · 준비 중"}</span>'
        for p in PLATFORMS.values()
    )
    st.html(f'<div class="con-platforms">{pf}</div>')


# =====================================================================  결과
def _left_panel(a: dict) -> None:
    v = a["video"]
    with st.container(key="left_panel"):
        tab_cap, tab_vid = st.tabs(["분석한 장면", "영상 재생"])
        with tab_cap:
            image, _ = _image_for(a)
            if image:
                st.image(image, width="stretch")
            st.html(f'<div class="con-cap">{E(a["frame_label"])}</div>')
            if a.get("vision"):
                clue = a["clues"]["products"][a["sel"]] if a["clues"]["products"] else {}
                st.html(
                    '<div style="font-size:.8rem;font-weight:700;color:#6B7684;margin-top:.7rem">장면에서 인식한 아이템</div>'
                    + ui.item_tiles(a["vision"], clue.get("vision_ref"))
                    + f'<div class="con-cap" style="margin-top:.35rem">패션 이미지 모델({E(services.vision.MODEL_NAME)}) 추정 · 숫자는 영역 안 분류 확률</div>'
                )
            elif a.get("vision_error"):
                st.caption(f":material/info: {a['vision_error']} 텍스트 단서로만 찾았어요.")
            if a.get("capture_colors"):
                sw = "".join(ui.swatch(c["name"], c["rgb"]) for c in a["capture_colors"])
                st.html(f'<div class="con-cap" style="margin-top:.35rem">장면 주요 색 {sw}</div>')
        with tab_vid:
            st.iframe(
                f"https://www.youtube-nocookie.com/embed/{v['video_id']}?rel=0&playsinline=1",
                height=560 if v["is_short"] else 240,
            )
        st.html(
            f'<div class="con-meta" style="margin-top:.6rem"><b>{E(v["title"])}</b><br>'
            f'{E(v["channel"])} · 댓글 {len(v["comments"])}개 분석 · 원본 링크 {len(a["links"])}개<br>'
            f'<span style="color:#8B95A1">수집 경로: {E(", ".join(v["fetched_via"]))}</span></div>'
        )
        for w in v.get("warnings", []):
            st.caption(f":material/info: {w}")
        _reanalyze_panel(a)


def _reanalyze_panel(a: dict) -> None:
    v = a["video"]
    with st.expander("장면 바꾸기 · 메모 추가", icon=":material/tune:"):
        short = {"cover": "대표", "hq1": "초반", "hq2": "중간", "hq3": "후반", "upload": "캡처"}
        cols = st.columns(4, gap="small")
        for col, f in zip(cols, v["frames"]):
            col.image(f["url"], width="stretch", caption=short.get(f["key"], f["label"]))
        options = [f["key"] for f in v["frames"]] + ["upload"]
        labels = {f["key"]: short.get(f["key"], f["label"]) for f in v["frames"]} | {"upload": "직접 캡처"}
        choice = st.segmented_control(
            "분석할 장면", options, format_func=lambda k: labels[k], default=a["frame_key"],
            key=f"frame_{a['run_id']}", required=True,
        )
        up = None
        if choice == "upload":
            up = st.file_uploader("캡처 이미지", type=["png", "jpg", "jpeg", "webp"], key=f"up_{a['run_id']}")
        memo = st.text_area(
            "찾는 제품 메모", value=a["memo"], key=f"memo_{a['run_id']}", height=80,
            placeholder="예) 빨간 가디건 / 영상 0:12 입술 색",
        )
        disabled = choice == "upload" and not (up or a.get("upload"))
        if st.button("이 조건으로 다시 분석", type="primary", width="stretch", disabled=disabled, icon=":material/refresh:"):
            a["frame_key"] = choice
            if up is not None:
                a["upload"] = up.getvalue()
            a["memo"] = memo.strip()
            a["rev"] = a.get("rev", 0) + 1  # 제품 목록이 바뀌므로 선택 위젯을 새로 만든다
            with st.spinner("단서를 다시 찾는 중…"):
                _extract(a)
                state.update_history(
                    a["run_id"], frame=a["frame_label"], uploaded=a["frame_key"] == "upload",
                    memo_used=bool(a["memo"]), engine=a["clues"]["engine"],
                    products=[p["label"] for p in a["clues"]["products"]], fallback=a["clues"].get("fallback_reason"),
                    vision=[f"{(it['colors'] or [''])[0]} {it['category']}".strip() for it in a["vision"]],
                )
                if a["clues"]["products"]:
                    _search(a, 0, a["clues"]["products"][0]["queries"][0])
                else:
                    a["search"] = None
            st.rerun()


def _product_section(a: dict) -> dict | None:
    clues = a["clues"]
    ui.section("1", "영상에서 찾은 제품", clues["engine_label"])
    if clues.get("fallback_reason"):
        st.info(clues["fallback_reason"], icon=":material/info:")
    products = clues["products"]
    if not products:
        st.html(
            '<div class="con-empty"><div class="big">🔍</div><div class="t">제품 단서를 찾지 못했어요</div>'
            "<div>왼쪽 '장면 바꾸기 · 메모 추가'에서 제품이 잘 보이는 캡처를 올리거나, 찾는 제품을 메모로 알려 주세요.</div></div>"
        )
        return None
    if clues.get("summary"):
        st.caption(clues["summary"])
    sel = st.pills(
        "찾을 제품", list(range(len(products))), format_func=lambda i: products[i]["label"],
        default=a["sel"], key=f"pick_{a['run_id']}_{a.get('rev', 0)}", required=True, label_visibility="collapsed",
    )
    if sel is not None and sel != a["sel"]:
        with st.spinner("이 제품의 판매처를 찾는 중…"):
            _search(a, sel, products[sel]["queries"][0])
    clue = products[a["sel"]]

    with st.container(border=True):
        conf = clue["confidence"]
        level = ("높음", "green") if conf >= 0.7 else (("보통", "blue") if conf >= 0.45 else ("낮음", "amber"))
        item = _vision_item(a, clue)
        thumb = f'<img src="{ui.jpeg_src(item["thumb"])}" alt="">' if item else ""
        where = (
            f"{item['frame_label']} · {item['region']} 영역"
            if item and item.get("frame_label")
            else (f"장면 {item['region']} 영역" if item else "영상·텍스트 단서")
        )
        ts_badge = ui.badge(f"등장 {clue['timestamp']}", "pink") if clue.get("timestamp") else ""
        st.html(
            f'<div style="display:flex;justify-content:space-between;align-items:center;gap:.5rem;flex-wrap:wrap">'
            f'<div class="con-target">{thumb}<div><div class="t">{E(clue["label"])}</div>'
            f'<div class="s">{E(where)}</div></div></div>'
            f'<div>{ts_badge}{ui.badge("단서 신뢰도 " + level[0], level[1])}</div></div>'
            + ui.chips(
                [("브랜드", clue["brand"], "brand"), ("제품명", clue["product_name"], ""), ("분류", clue["category"], "")]
                + [("색상", c, "") for c in clue["colors"][:4]]
                + [("특징", f, "") for f in clue["features"][:4]]
            )
        )
        ev = clue.get("evidence") or []
        if ev:
            rows = "".join(
                f'<div class="con-ev"><span class="src">{E(e["source"])}</span><span class="q">{E(e["quote"])}</span></div>'
                for e in ev[:6]
            )
            st.html(f'<div style="font-size:.8rem;font-weight:700;color:#6B7684;margin-top:.3rem">판단 근거 {len(ev)}개</div>{rows}')
        if clues.get("notes"):
            st.caption(f":material/lightbulb: {clues['notes']}")
    return clue


def _origin_hint(a: dict) -> None:
    """영상에 링크는 없지만 '프로필 링크'·쇼핑몰 언급이 있을 때의 원본 단서 카드."""
    hints = a["clues"].get("hints") or {}
    with st.container(border=True):
        rows = []
        if hints.get("profile_link"):
            rows.append(
                "<b>크리에이터가 제품 링크를 채널 프로필에 두었어요.</b> 영상 설명·댓글에는 링크가 없어 자동으로 열어 보지는 못했어요. "
                "아래 버튼으로 채널에서 직접 확인할 수 있어요."
            )
        if hints.get("malls"):
            names = ", ".join(hints["malls"])
            rows.append(f"<b>영상에서 {E(names)}이(가) 언급됐어요.</b> 판매처 바로가기에서 {E(names)}을(를) 맨 앞에 두었어요.")
        quotes = "".join(
            f'<div class="con-ev"><span class="src">채널 주인</span><span class="q">{E(q)}</span></div>' for q in hints.get("quotes", [])
        )
        st.html('<div class="con-note" style="background:transparent;padding:0">' + "<br>".join(rows) + "</div>" + quotes)
        if hints.get("profile_link") and hints.get("channel_url"):
            st.link_button("채널 프로필에서 링크 확인", hints["channel_url"], icon=":material/account_circle:")


def _origin_section(a: dict, clue: dict) -> None:
    links = a["links"]
    hints = a["clues"].get("hints") or {}
    has_hint = bool(hints.get("profile_link") or hints.get("malls"))
    if not links and not has_hint:
        return
    related = [lk for lk in links if lk["id"] in clue.get("origin_link_ids", [])]
    others = [lk for lk in links if lk not in related]
    st.space("small")
    ui.section("2", "원본 출처", "See-Origin · 크리에이터가 직접 남긴 링크")
    if not links:
        _origin_hint(a)
        return
    if not related:
        if has_hint:
            _origin_hint(a)
        st.caption("이 제품과 직접 연결된 크리에이터 링크는 없어요. 다른 링크는 아래에서 확인할 수 있어요.")
    for lk in related[:3]:
        _origin_card(a, lk)
    if others:
        with st.expander(f"영상에 있는 다른 링크 {len(others)}개", icon=":material/link:"):
            for lk in others:
                _origin_card(a, lk, compact=True)


def _origin_card(a: dict, lk: dict, compact: bool = False) -> None:
    with st.container(border=True):
        cols = st.columns([1, 4]) if lk.get("image") and not compact else [None, st.container()]
        if cols[0] is not None:
            cols[0].image(lk["image"], width="stretch")
        with cols[1]:
            title = origin.display_title(lk)
            labels = " · ".join(lk["labels"][:3])
            st.html(
                f'<div>{ui.trust_badges(lk["trust"], lk["status"])}{ui.badge(lk["source"])}</div>'
                f'<div class="con-origin-title">{E(title)}</div>'
                + (f'<div class="con-pmeta">영상 속 표기: {E(labels)}</div>' if labels and labels != title else "")
                + f'<div class="con-origin-url">{E(lk["domain"])}{(" · " + ui.won(lk["price"])) if ui.won(lk.get("price")) else ""}</div>'
            )
            if lk["status"] == "dead":
                st.caption(":material/error: 원본 판매 페이지가 사라졌어요. 아래 '지금 살 수 있는 곳'에서 대체 판매처를 확인해 보세요.")
            if lk["trust"] == "blocked":
                return
            if lk["status"] == "dead":
                ui.leave_popover(lk["final_url"], label="원본 링크 열기", key=f"o_{a['run_id']}_{lk['id']}", title=title, primary=False)
                return
            b1, b2 = st.columns([2, 1])
            with b1:
                ui.leave_popover(lk["final_url"], label="원본 링크 열기", key=f"o_{a['run_id']}_{lk['id']}", title=title, primary=False)
            item = _origin_product(a, lk, title)
            if item["id"] in state.saved_ids():
                b2.button("저장됨", key=f"osv_{a['run_id']}_{lk['id']}", on_click=_unsave, args=(item["id"],), width="stretch", icon=":material/favorite:")
            else:
                b2.button("저장", key=f"osv_{a['run_id']}_{lk['id']}", on_click=_save, args=(a, item), width="stretch", icon=":material/favorite_border:")


def _origin_product(a: dict, lk: dict, title: str) -> dict:
    """크리에이터 원본 링크를 보관함 항목 형식으로 바꾼다 (점수 없음, '크리에이터 원본' 배지)."""
    clue = a["clues"]["products"][a["sel"]]
    return {
        "id": "origin:" + lk["final_url"],
        "title": title,
        "link": lk["final_url"],
        "image": lk.get("image") or "",
        "price": lk.get("price") or "",
        "mall": lk.get("mall") or lk["domain"],
        "brand": clue.get("brand") or "",
        "domain": lk["domain"],
        "trust": lk["trust"],
        "score": None,
        "badges": ["크리에이터 원본"],
    }


def _now_section(a: dict, clue: dict) -> None:
    st.space("small")
    res = a.get("search") or {}
    prov = res.get("provider") or S.shopping_provider
    sub_label = {
        "serper": "Now · Google 쇼핑 멀티몰 검색 + 규칙 검증",
        "gemini_web": "Now · 멀티 쇼핑몰 검색 + 규칙 검증",
    }.get(prov, "Now · 공식 쇼핑 검색 + 규칙 검증")
    ui.section("3", "지금 살 수 있는 곳", sub_label)
    with st.form(f"qform_{a['run_id']}_{a['sel']}", border=False):
        c1, c2 = st.columns([4, 1.4], vertical_alignment="bottom")
        q = c1.text_input("검색어", value=a["query"], help="AI가 정리한 검색어예요. 직접 고쳐서 다시 검색할 수 있어요.")
        again = c2.form_submit_button("재검색", width="stretch", icon=":material/search:")
    if again and q.strip() and q.strip() != a["query"]:
        with st.spinner("다시 검색하는 중…"):
            _search(a, a["sel"], q.strip())

    res = a.get("search") or {}
    group = category_group(clue.get("category", ""))
    if not res.get("enabled", S.shopping_enabled):
        _mall_card(a, clue, group)
        st.html(
            '<div class="con-note" style="margin-top:.6rem"><b>앱 안에서 실제 판매 상품 Top 3를 비교하려면</b> 관리자가 '
            "Serper Google 쇼핑 API 키(카드 없이 무료 2,500회) 또는 네이버 쇼핑 검색 API 키를 설정해야 해요. 키가 있으면 무신사·29CM·W컨셉 등 여러 쇼핑몰 상품을 "
            "한 번에 모아 장면 속 아이템과 이미지까지 비교해 순위를 매겨요.</div>"
        )
        return
    if res.get("error"):
        st.error(res["error"], icon=":material/error:")
        _mall_card(a, clue, group)
        return
    cands = list(res.get("candidates") or [])
    if not cands:
        st.html(
            '<div class="con-empty"><div class="big">🛍️</div><div class="t">조건에 맞는 판매 상품을 찾지 못했어요</div>'
            "<div>검색어를 조금 더 짧게 바꾸거나, 아래 쇼핑몰에서 직접 찾아보세요.</div></div>"
        )
        _shortcuts(a, group)
        return

    sorts = [SORT_SCORE] + ([SORT_IMAGE] if res.get("image_ranked") else []) + [SORT_PRICE]
    c1, c2 = st.columns([3, 2.3], vertical_alignment="center")
    how = "텍스트·이미지" if res.get("image_ranked") else "텍스트"
    malls_txt = f" ({res['mall_count']}개 쇼핑몰 비교)" if res.get("mall_count") else ""
    c1.caption(f"'{a['query']}' 검색 결과 {res['stats']['검색 결과']}건{malls_txt} 중 규칙 검증을 통과하고 {how} 유사도가 높은 후보예요.")
    sort = c2.segmented_control("정렬", sorts, default=SORT_SCORE, key=f"sort_{len(sorts)}", label_visibility="collapsed", required=True)
    if sort == SORT_PRICE:
        cands = sorted(cands, key=lambda p: (p["price"] <= 0, p["price"]))
    elif sort == SORT_IMAGE:
        cands = sorted(cands, key=lambda p: -(p.get("image_sim") or 0))
    for i, p in enumerate(cands[:3]):
        _candidate(a, i, p)
    if len(cands) > 3:
        with st.expander(f"후보 {len(cands) - 3}개 더 보기", icon=":material/expand_more:"):
            for i, p in enumerate(cands[3:], start=3):
                _candidate(a, i, p, compact=True)
    with st.expander("규칙 검증 내역", icon=":material/verified:"):
        stats = res["stats"]
        st.html(
            "".join(
                f'<div class="con-ev"><span class="src">{E(k)}</span><span class="q">{v}건</span></div>' for k, v in stats.items()
            )
            + '<div class="con-cap" style="margin-top:.4rem">중고·렌탈·해외직구 상품은 검색 단계에서 제외하고, '
            "상위 후보는 판매 페이지 접속 여부(HTTP 상태)를 직접 확인해요. 가격 정렬은 AI가 아닌 규칙으로 처리해요.</div>"
        )
    st.caption("원하는 제품이 없나요? 쇼핑몰에서 같은 검색어로 직접 찾아보세요.")
    _shortcuts(a, group)


def _candidate(a: dict, i: int, p: dict, compact: bool = False) -> None:
    saved = p["id"] in state.saved_ids()
    with st.container(border=True):
        c_img, c_body = st.columns([1, 2.6] if not compact else [1, 4], gap="medium")
        if p.get("image"):
            c_img.image(p["image"], width="stretch")
        else:
            c_img.html('<div class="con-noimg">판매처에서<br>이미지 확인</div>')
        with c_body:
            mentioned = (a["clues"].get("hints") or {}).get("malls") or []
            badges = "".join(ui.badge(b, "pink" if "브랜드" in b else "blue") for b in p.get("badges", []))
            if any(m.lower() in (p.get("mall") or "").lower() for m in mentioned):
                badges += ui.badge("영상 언급 쇼핑몰", "pink")
            badges += ui.trust_badges(p.get("trust", "approved"), p.get("link_status"))
            swatches = ""
            if p.get("image_colors"):
                swatches = "상품 색 " + "".join(ui.swatch(c["name"], c["rgb"]) for c in p["image_colors"][:2])
            st.html(
                f'<div><span class="con-rank {"top" if i == 0 else ""}">{i + 1}위</span>{badges}</div>'
                f'<div class="con-ptitle">{E(p["title"])}</div>'
                f'<div class="con-pmeta">{E(p["mall"])}{(" · " + E(p["brand"])) if p.get("brand") else ""}</div>'
                f'<div class="con-price">{ui.won(p["price"])}</div>'
                + ui.score_bar(p["score"])
                + (f'<div class="con-cap">{swatches}</div>' if swatches and not compact else "")
            )
            b1, b2, b3 = st.columns([1.25, 1, 1])
            with b1:
                ui.leave_popover(p["link"], key=f"go_{a['run_id']}_{i}", title=p["title"], price=ui.won(p["price"]))
            if saved:
                b2.button("저장됨", key=f"sv_{a['run_id']}_{i}", on_click=_unsave, args=(p["id"],), width="stretch", icon=":material/favorite:")
            else:
                b2.button("저장", key=f"sv_{a['run_id']}_{i}", on_click=_save, args=(a, p), width="stretch", icon=":material/favorite_border:")
            with b3.popover("근거", icon=":material/analytics:", width="stretch"):
                st.markdown("**이 순위인 이유**")
                st.html(ui.breakdown_html(p["breakdown"]))
                st.caption(f"{rank.weights_caption()} (단서에 없는 항목은 제외 후 재계산)")
            if not compact:
                fk = f"fb_{a['run_id']}_{abs(hash(p['id'])) % 10**8}"
                fc1, fc2 = st.columns([2.2, 1], vertical_alignment="center")
                fc1.caption("영상 속 제품과 같은 상품인가요?")
                with fc2:
                    st.feedback("thumbs", key=fk, on_change=_feedback, args=(a["run_id"], p["id"], fk))


def _mall_links(a: dict, group: str | None) -> list[dict]:
    hints = a["clues"].get("hints") or {}
    return shortcut_links.shortcuts(a.get("query") or "", group, hints.get("malls"), hints.get("gender"))


def _mall_card(a: dict, clue: dict, group: str | None) -> None:
    """판매 상품 목록을 가져올 수 없을 때: 찾는 아이템 + 쇼핑몰 검색 결과 바로가기."""
    item = _vision_item(a, clue)
    with st.container(border=True):
        thumb = f'<img src="{ui.jpeg_src(item["thumb"])}" alt="">' if item else ""
        st.html(
            f'<div class="con-target">{thumb}<div><div class="t">‘{E(a.get("query") or "")}’ 비슷한 상품 찾기</div>'
            f'<div class="s">누르면 각 쇼핑몰의 검색 결과가 새 창으로 열려요. 영상에서 언급된 쇼핑몰이 맨 앞이에요.</div></div></div>'
        )
        _shortcuts(a, group)


def _shortcuts(a: dict, group: str | None) -> None:
    with st.container(horizontal=True, gap="small"):
        for sc in _mall_links(a, group):
            label = f"{sc['name']} · 영상 언급" if sc["mentioned"] else sc["name"]
            st.link_button(
                label, sc["url"], icon=":material/storefront:" if sc["mentioned"] else ":material/open_in_new:",
                type="primary" if sc["mentioned"] else "secondary",
            )
        if a["frame_key"] != "upload":
            f = _frame(a, a["frame_key"])
            if f:
                st.link_button("Google 렌즈", shortcut_links.lens_url(f["url"]), icon=":material/image_search:")


def results(a: dict) -> None:
    top_l, top_r = st.columns([5, 1.3], vertical_alignment="center")
    top_l.html(f'<div style="font-weight:800;font-size:1.35rem;letter-spacing:-.02em">분석 결과</div>')
    top_r.button("새 링크 분석", on_click=_reset, icon=":material/add_link:", width="stretch")
    left, right = st.columns([0.95, 1.65], gap="large")
    with left:
        _left_panel(a)
    with right:
        clue = _product_section(a)
        if clue:
            _origin_section(a, clue)
            _now_section(a, clue)
        else:
            _shortcuts(a, None)


# =====================================================================  진입
if ss.get("analysis"):
    results(ss.analysis)
else:
    landing()
