"""제품 검색 화면."""

from __future__ import annotations

import time

import streamlit as st

from con import imaging, origin, services, state, ui
from con.lexicon import category_group
from con.search import links as shortcut_links
from con.sources import PLATFORMS, detect_platform
from con.sources.youtube import parse_video_id

E = ui.E
ss = st.session_state
S = services.settings()

LOOKBOOKS = [
    {
        "tag": "남성 코디",
        "title": "브이넥 가디건 4가지 룩",
        "url": "https://www.youtube.com/shorts/Gx4xZ8arB_o",
        "thumb": "https://i.ytimg.com/vi/Gx4xZ8arB_o/maxresdefault.jpg",
    },
    {
        "tag": "여성 코디",
        "title": "겨울 데일리 아우터 3가지",
        "url": "https://www.youtube.com/shorts/1jP1EAq0DIQ",
        "thumb": "https://i.ytimg.com/vi/1jP1EAq0DIQ/oardefault.jpg",
    },
    {
        "tag": "아우터",
        "title": "필드 워크 자켓 스타일링",
        "url": "https://www.youtube.com/shorts/ksFh4pWdhOg",
        "thumb": "https://i.ytimg.com/vi/ksFh4pWdhOg/oardefault.jpg",
    },
    {
        "tag": "데일리룩",
        "title": "꾸안꾸 셔츠 룩북",
        "url": "https://www.youtube.com/shorts/klM979ID5us",
        "thumb": "https://i.ytimg.com/vi/klM979ID5us/oardefault.jpg",
    },
]
MALL_STRIP = ["MUSINSA", "29CM", "W CONCEPT", "KREAM", "SSF SHOP", "HIVER", "OLIVE YOUNG", "COUPANG"]
SORT_SCORE, SORT_IMAGE, SORT_PRICE = "추천순", "유사도순", "낮은 가격순"


# =====================================================================  처리
def _frame(a: dict, key: str) -> dict | None:
    return next((f for f in a["video"]["frames"] if f["key"] == key), None)


def _image_for(a: dict) -> tuple[bytes | None, str]:
    if a["frame_key"] == "upload" and a.get("upload"):
        return a["upload"], "직접 올린 이미지"
    f = _frame(a, a["frame_key"]) or a["video"]["frames"][0]
    return services.load_image(f["url"]), f["label"]


def _top3(res: dict) -> list[dict]:
    return [
        {"title": p["title"], "mall": p["mall"], "price": p["price"], "score": p["score"], "id": p["id"]}
        for p in res.get("candidates", [])[:3]
    ]


def _vision_item(a: dict, clue: dict) -> dict | None:
    ref = clue.get("vision_ref")
    return next((it for it in a.get("vision") or [] if it["id"] == ref), None) if ref else None


def _search(a: dict, sel: int, query: str) -> None:
    clue = a["clues"]["products"][sel]
    t0 = time.perf_counter()
    item = _vision_item(a, clue)
    scene_img, _ = _image_for(a)
    ref_img = item["thumb"] if (item and item.get("thumb")) else scene_img
    res = services.search(clue, query, item["emb"] if item else None, ref_img)
    a.update(sel=sel, query=query, search=res)
    a["timings"]["search"] = int((time.perf_counter() - t0) * 1000)
    state.update_history(
        a["run_id"], selected=clue["label"], query=query, n_candidates=len(res["candidates"]),
        top3=_top3(res), searches=a.get("searches", 0) + 1, search_error=res.get("error"),
    )
    a["searches"] = a.get("searches", 0) + 1


def _extra_frames_for(a: dict) -> list[tuple[str, bytes]]:
    if a["frame_key"] != "cover":
        return []
    frames = services.load_frames(a["video"])
    return [(lb, d) for lb, d in frames if lb != "대표 썸네일"]


def _detect(a: dict) -> None:
    image, label = _image_for(a)
    a["frame_label"] = label
    t0 = time.perf_counter()
    is_short = a["video"]["is_short"] and a["frame_key"] != "upload"
    if a["frame_key"] == "cover":
        all_frames = services.load_frames(a["video"])
        if len(all_frames) > 1:
            a["vision"], a["vision_error"] = services.detect_items_multi(all_frames, is_short)
            a["frame_label"] = "대표 썸네일"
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


def run_analysis(url: str, upload: bytes | None, memo: str) -> None:
    platform = detect_platform(url)
    if platform is None:
        st.error("유튜브 링크를 입력해 주세요.")
        return
    if platform != "youtube":
        st.info(f"{PLATFORMS[platform]['label']}는 현재 준비중입니다.")
        return
    vid, short = parse_video_id(url)
    if not vid:
        st.error("올바른 유튜브 링크를 입력해 주세요.")
        return

    a = {"timings": {}, "memo": memo.strip(), "upload": upload, "frame_key": "upload" if upload else "cover", "sel": 0}
    with st.spinner("영상 속 제품을 찾고 있어요"):
        t0 = time.perf_counter()
        try:
            a["video"] = services.load_video(vid, short)
        except LookupError as e:
            st.error(str(e))
            return
        except Exception:
            st.error("영상을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.")
            return
        a["timings"]["video"] = int((time.perf_counter() - t0) * 1000)
        v = a["video"]

        t0 = time.perf_counter()
        a["links"] = services.load_links(vid, v)
        a["timings"]["links"] = int((time.perf_counter() - t0) * 1000)

        image, _ = _image_for(a)
        _detect(a)
        a["vision_frame"] = (a["frame_key"], services.digest(image))
        _extract(a)
        n = len(a["clues"]["products"])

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
            first = a["clues"]["products"][0]
            _search(a, 0, first["queries"][0])
        else:
            a["search"] = None
        state.update_history(a["run_id"], timings=a["timings"])
    ss.analysis = a
    st.query_params["v"] = vid
    st.rerun()


# =====================================================================  콜백
def _reset() -> None:
    ss.analysis = None
    ss.pop("pending_url", None)
    st.query_params.clear()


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
    st.toast("보관함에 저장했습니다")


def _unsave(pid: str) -> None:
    state.remove_product(pid)
    st.toast("보관함에서 삭제했습니다")


# =====================================================================  랜딩
def landing() -> None:
    hero_l, hero_r = st.columns([1.45, 1], gap="large", vertical_alignment="center")
    with hero_l:
        st.html('<div class="con-hero"><h1>영상 속 그 옷,<br>링크 하나로 찾기</h1></div>')
        with st.container(key="search_box"):
            with st.form("analyze", border=False, enter_to_submit=True):
                c1, c2 = st.columns([4.4, 1.3], vertical_alignment="bottom")
                url = c1.text_input(
                    "유튜브 링크",
                    placeholder="유튜브 링크 붙여넣기",
                    label_visibility="collapsed",
                )
                go = c2.form_submit_button("검색", type="primary", width="stretch")

                st.space("small")
                f1, f2 = st.columns([1.15, 1], gap="medium")
                up = f1.file_uploader("이미지 넣기", type=["png", "jpg", "jpeg", "webp"])
                memo = f2.text_input("메모", placeholder="예: 빨간 가디건")

        ptags = "".join(
            f'<span class="con-ptag {"on" if p["status"] == "available" else ""}">'
            f'{E(p["label"])}{"" if p["status"] == "available" else " 준비중"}</span>'
            for p in PLATFORMS.values()
        )
        st.html(f'<div class="con-pbar">{ptags}</div>')

        pending = ss.pop("pending_url", None)
        if go and url.strip():
            run_analysis(url.strip(), up.getvalue() if up else None, memo or "")
        elif go:
            st.warning("유튜브 링크를 입력해 주세요.")
        elif pending:
            run_analysis(pending, None, "")

    with hero_r:
        st.html(
            '<div class="con-collage">'
            f'<div class="con-collage-card"><img src="{E(LOOKBOOKS[1]["thumb"])}" alt="">'
            '<div class="con-collage-tag">LOOK 01</div></div>'
            f'<div class="con-collage-card offset"><img src="{E(LOOKBOOKS[2]["thumb"])}" alt="">'
            '<div class="con-collage-tag">LOOK 02</div></div>'
            "</div>"
        )

    st.html(
        '<div class="con-mallbar">'
        + "".join(f"<span>{E(m)}</span>" for m in MALL_STRIP)
        + "</div>"
    )

    ui.section("인기 룩북", f"{len(LOOKBOOKS)} LOOKS")
    cols = st.columns(len(LOOKBOOKS), gap="medium")
    for col, lb in zip(cols, LOOKBOOKS):
        with col:
            st.html(
                f'<div class="con-look">'
                f'<img src="{E(lb["thumb"])}" alt="{E(lb["title"])}">'
                f'<div class="con-look-cat">{E(lb["tag"])}</div>'
                f"</div>"
                f'<div class="con-look-title">{E(lb["title"])}</div>'
            )
            st.button(
                "이 옷 찾기",
                key=f"lb_{lb['url']}",
                on_click=_start_example,
                args=(lb["url"],),
                width="stretch",
            )

    if ss.library:
        st.space("medium")
        ui.section("최근 저장한 상품", f"{len(ss.library)}개")
        saved_cols = st.columns(4, gap="medium")
        for col, item in zip(saved_cols, ss.library[:4]):
            p = item["product"]
            price = ui.won(p.get("price"))
            img = p.get("image") or item.get("capture") or ""
            with col:
                thumb = (
                    f'<div class="con-saved-thumb"><img src="{E(img)}" alt=""></div>'
                    if img
                    else '<div class="con-noimg" style="margin-bottom:.45rem">이미지 없음</div>'
                )
                st.html(
                    thumb
                    + f'<div class="con-mall">{E(p.get("mall", ""))}</div>'
                    + f'<div class="con-ptitle">{E(p["title"])}</div>'
                    + (f'<div class="con-price">{price}</div>' if price else "")
                )
                st.link_button("구매하기", p["link"], width="stretch")


# =====================================================================  결과
def _left_panel(a: dict) -> None:
    v = a["video"]
    with st.container(key="left_panel"):
        tab_cap, tab_vid = st.tabs(["장면", "영상"])
        with tab_cap:
            image, _ = _image_for(a)
            if image:
                st.image(image, width="stretch")
        with tab_vid:
            st.iframe(
                f"https://www.youtube-nocookie.com/embed/{v['video_id']}?rel=0&playsinline=1",
                height=520 if v["is_short"] else 240,
            )
        st.html(f'<div class="con-meta"><b>{E(v["title"])}</b>{E(v["channel"])}</div>')
        st.space("small")
        _reanalyze_panel(a)


def _reanalyze_panel(a: dict) -> None:
    v = a["video"]
    with st.expander("장면 변경"):
        short = {"cover": "대표", "hq1": "초반", "hq2": "중간", "hq3": "후반", "upload": "이미지"}
        cols = st.columns(4, gap="small")
        for col, f in zip(cols, v["frames"]):
            col.image(f["url"], width="stretch")
        options = [f["key"] for f in v["frames"]] + ["upload"]
        labels = {f["key"]: short.get(f["key"], f["label"]) for f in v["frames"]} | {"upload": "이미지 넣기"}
        choice = st.segmented_control(
            "장면", options, format_func=lambda k: labels[k], default=a["frame_key"],
            key=f"frame_{a['run_id']}", required=True, label_visibility="collapsed",
        )
        up = None
        if choice == "upload":
            up = st.file_uploader("이미지 넣기", type=["png", "jpg", "jpeg", "webp"], key=f"up_{a['run_id']}")
        memo = st.text_input("메모", value=a["memo"], key=f"memo_{a['run_id']}", placeholder="예: 빨간 가디건")
        disabled = choice == "upload" and not (up or a.get("upload"))
        if st.button("다시 검색", type="primary", width="stretch", disabled=disabled):
            a["frame_key"] = choice
            if up is not None:
                a["upload"] = up.getvalue()
            a["memo"] = memo.strip()
            a["rev"] = a.get("rev", 0) + 1
            with st.spinner("다시 찾고 있어요"):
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
    products = clues["products"]
    if not products:
        st.html('<div class="con-empty"><div class="t">찾은 제품이 없습니다</div></div>')
        return None
    ui.section("찾은 제품")
    sel = st.pills(
        "찾은 제품", list(range(len(products))), format_func=lambda i: products[i]["label"],
        default=a["sel"], key=f"pick_{a['run_id']}_{a.get('rev', 0)}", required=True, label_visibility="collapsed",
    )
    if sel is not None and sel != a["sel"]:
        with st.spinner("판매처를 찾고 있어요"):
            _search(a, sel, products[sel]["queries"][0])
    clue = products[a["sel"]]

    with st.container(border=True):
        item = _vision_item(a, clue)
        thumb = f'<img src="{ui.jpeg_src(item["thumb"])}" alt="">' if item else ""
        ts_badge = ui.badge(clue["timestamp"], "dark") if clue.get("timestamp") else ""
        tag_items = [(clue["brand"], "brand"), (clue["category"], "")] + [(c, "") for c in clue["colors"][:3]]
        st.html(
            f'<div style="display:flex;justify-content:space-between;align-items:center;gap:.5rem;flex-wrap:wrap">'
            f'<div class="con-target">{thumb}<div class="t">{E(clue["label"])}</div></div>'
            f'<div>{ts_badge}</div></div>'
            + ui.chips(tag_items)
        )
    return clue


def _origin_section(a: dict, clue: dict) -> None:
    links = a["links"]
    hints = a["clues"].get("hints") or {}
    related = [lk for lk in links if lk["id"] in clue.get("origin_link_ids", [])]
    others = [lk for lk in links if lk not in related]
    if not related and not others and not (hints.get("profile_link") and hints.get("channel_url")):
        return
    ui.section("원본 링크")
    if not related and hints.get("profile_link") and hints.get("channel_url"):
        st.link_button("채널 프로필 보기", hints["channel_url"])
    for lk in related[:3]:
        _origin_card(a, lk)
    if others:
        with st.expander(f"다른 링크 {len(others)}개"):
            for lk in others:
                _origin_card(a, lk, compact=True)


def _origin_card(a: dict, lk: dict, compact: bool = False) -> None:
    with st.container(border=True):
        cols = st.columns([1, 4]) if lk.get("image") and not compact else [None, st.container()]
        if cols[0] is not None:
            cols[0].image(lk["image"], width="stretch")
        with cols[1]:
            title = origin.display_title(lk)
            price = ui.won(lk.get("price"))
            status_badge = ui.badge("품절", "red") if lk["status"] == "dead" else ""
            meta = f"{lk['mall'] or lk['domain']}  {price}".strip()
            st.html(
                f"<div>{status_badge}</div>"
                f'<div class="con-origin-title">{E(title)}</div>'
                f'<div class="con-origin-url">{E(meta)}</div>'
            )
            if lk["trust"] == "blocked":
                return
            if lk["status"] == "dead":
                ui.leave_popover(lk["final_url"], label="링크 열기", key=f"o_{a['run_id']}_{lk['id']}", title=title, primary=False)
                return
            b1, b2 = st.columns([2, 1])
            with b1:
                ui.leave_popover(lk["final_url"], label="바로가기", key=f"o_{a['run_id']}_{lk['id']}", title=title, primary=False)
            item = _origin_product(a, lk, title)
            if item["id"] in state.saved_ids():
                b2.button("저장됨", key=f"osv_{a['run_id']}_{lk['id']}", on_click=_unsave, args=(item["id"],), width="stretch")
            else:
                b2.button("저장", key=f"osv_{a['run_id']}_{lk['id']}", on_click=_save, args=(a, item), width="stretch")


def _origin_product(a: dict, lk: dict, title: str) -> dict:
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
        "badges": ["원본"],
    }


def _now_section(a: dict, clue: dict) -> None:
    res = a.get("search") or {}
    mall_sub = f"{res['mall_count']}개 쇼핑몰" if res.get("mall_count") else ""
    ui.section("판매처", mall_sub)
    with st.form(f"qform_{a['run_id']}_{a['sel']}", border=False):
        c1, c2 = st.columns([4.2, 1.2], vertical_alignment="bottom")
        q = c1.text_input("검색어", value=a["query"], label_visibility="collapsed")
        again = c2.form_submit_button("재검색", width="stretch")
    if again and q.strip() and q.strip() != a["query"]:
        with st.spinner("다시 찾고 있어요"):
            _search(a, a["sel"], q.strip())

    res = a.get("search") or {}
    group = category_group(clue.get("category", ""))
    if not res.get("enabled", S.shopping_enabled):
        _shortcuts(a, group)
        return
    if res.get("error"):
        st.error(res["error"])
        _shortcuts(a, group)
        return
    cands = list(res.get("candidates") or [])
    if not cands:
        st.html('<div class="con-empty"><div class="t">일치하는 상품이 없습니다</div></div>')
        _shortcuts(a, group)
        return

    sorts = [SORT_SCORE] + ([SORT_IMAGE] if res.get("image_ranked") else []) + [SORT_PRICE]
    sort = st.segmented_control("정렬", sorts, default=SORT_SCORE, key=f"sort_{len(sorts)}", label_visibility="collapsed", required=True)
    if sort == SORT_PRICE:
        cands = sorted(cands, key=lambda p: (p["price"] <= 0, p["price"]))
    elif sort == SORT_IMAGE:
        cands = sorted(cands, key=lambda p: -(p.get("visual_rerank") or p.get("image_sim") or 0))

    for i, p in enumerate(cands[:3]):
        _candidate(a, i, p)
    if len(cands) > 3:
        with st.expander(f"더 보기 ({len(cands) - 3})"):
            for i, p in enumerate(cands[3:], start=3):
                _candidate(a, i, p, compact=True)
    st.space("small")
    _shortcuts(a, group)


def _candidate(a: dict, i: int, p: dict, compact: bool = False) -> None:
    saved = p["id"] in state.saved_ids()
    with st.container(border=True):
        c_img, c_body = st.columns([1, 2.8] if not compact else [1, 4], gap="medium")
        if p.get("image"):
            c_img.image(p["image"], width="stretch")
        else:
            c_img.html('<div class="con-noimg">이미지 없음</div>')
        with c_body:
            price = ui.won(p["price"])
            clue = a["clues"]["products"][a["sel"]]
            kind_badge = ""
            if clue.get("brand") or clue.get("product_name"):
                kind_badge = ui.badge("동일 제품", "dark") if p.get("match_kind") == "exact" else ui.badge("비슷한 상품")
            st.html(
                f'<div><span class="con-rank {"top" if i == 0 else ""}">{i + 1}위</span>'
                f'<span class="con-mall">{E(p["mall"])}</span> {kind_badge}</div>'
                f'<div class="con-ptitle">{E(p["title"])}</div>'
                + (f'<div class="con-price">{price}</div>' if price else "")
            )
            b1, b2 = st.columns([2, 1])
            with b1:
                ui.leave_popover(p["link"], key=f"go_{a['run_id']}_{i}", title=p["title"], price=price)
            if saved:
                b2.button("저장됨", key=f"sv_{a['run_id']}_{i}", on_click=_unsave, args=(p["id"],), width="stretch")
            else:
                b2.button("저장", key=f"sv_{a['run_id']}_{i}", on_click=_save, args=(a, p), width="stretch")


def _mall_links(a: dict, group: str | None) -> list[dict]:
    hints = a["clues"].get("hints") or {}
    return shortcut_links.shortcuts(a.get("query") or "", group, hints.get("malls"), hints.get("gender"))


def _shortcuts(a: dict, group: str | None) -> None:
    with st.container(horizontal=True, gap="small"):
        for sc in _mall_links(a, group):
            st.link_button(
                sc["name"], sc["url"],
                type="primary" if sc["mentioned"] else "secondary",
            )
        if a["frame_key"] != "upload":
            f = _frame(a, a["frame_key"])
            if f:
                st.link_button("Google 렌즈", shortcut_links.lens_url(f["url"]))


def results(a: dict) -> None:
    top_l, top_r = st.columns([1.4, 5.6], vertical_alignment="center")
    top_l.button("뒤로가기", on_click=_reset, icon=":material/arrow_back:", width="stretch")
    top_r.html('<div style="font-weight:800;font-size:1.3rem;letter-spacing:-.025em">검색 결과</div>')
    st.space("small")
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
if ss.get("analysis") and st.query_params.get("v"):
    results(ss.analysis)
else:
    if ss.get("analysis") and not st.query_params.get("v"):
        ss.analysis = None
    landing()
