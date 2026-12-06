"""세션 상태, 보관함·분석 기록, 브라우저 저장소(localStorage) 동기화.

보관함과 분석 기록은 서버가 아니라 사용자 브라우저에만 저장된다(개인 기록 기본 비공개).
같은 브라우저로 다시 접속하면 저장한 후보를 그대로 다시 열 수 있다.
"""

from __future__ import annotations

import datetime as dt
import uuid

import streamlit as st

LIBRARY_LIMIT = 80
HISTORY_LIMIT = 120

_BRIDGE_JS = """
export default function (component) {
  const { data, setStateValue } = component;
  if (!data) return;
  const KEYS = { library: "con.library.v1", history: "con.history.v1" };
  const read = (k) => {
    try {
      const v = JSON.parse(window.localStorage.getItem(k) || "[]");
      return Array.isArray(v) ? v : [];
    } catch (e) {
      return [];
    }
  };

  window.__conTriggerHome = () => setStateValue("nav_home", Date.now());
  if (!window.__conNavBound) {
    window.__conNavBound = true;
    const LOGO_SEL = '[data-testid="stHeaderLogo"], [data-testid="stLogo"], [data-testid="stLogoLink"], [data-testid="stSidebarLogo"]';
    document.addEventListener("click", (e) => {
      const path = e.composedPath ? e.composedPath() : [e.target];
      const hit = path.some((el) => el && el.matches && el.matches(LOGO_SEL))
        || (e.target && e.target.closest && e.target.closest(LOGO_SEL));
      if (hit) {
        e.preventDefault();
        e.stopPropagation();
        if (window.location.search.includes("v=")) {
          const clean = window.location.pathname + window.location.hash;
          window.history.pushState({}, "", clean);
        }
        window.__conTriggerHome && window.__conTriggerHome();
      }
    }, true);

    window.addEventListener("popstate", () => {
      if (!window.location.search.includes("v=")) {
        window.__conTriggerHome && window.__conTriggerHome();
      }
    });
  }

  if (data.mode === "load") {
    if (window.__conLoadedFor !== data.nonce) {
      window.__conLoadedFor = data.nonce;
      setStateValue("snapshot", { library: read(KEYS.library), history: read(KEYS.history) });
    }
  } else if (data.mode === "save") {
    if (window.__conSavedRev !== data.nonce + ":" + data.rev) {
      try {
        window.localStorage.setItem(KEYS.library, JSON.stringify(data.library || []));
        window.localStorage.setItem(KEYS.history, JSON.stringify(data.history || []));
        window.__conSavedRev = data.nonce + ":" + data.rev;
        setStateValue("ack", data.rev);
      } catch (e) {
        setStateValue("ack", -1);
      }
    }
  }
}
"""

_bridge = st.components.v2.component("con_storage_bridge", js=_BRIDGE_JS)


def _noop() -> None:
    pass


def init() -> None:
    ss = st.session_state
    ss.setdefault("sid", uuid.uuid4().hex)
    ss.setdefault("library", [])
    ss.setdefault("history", [])
    ss.setdefault("storage_loaded", False)
    ss.setdefault("storage_rev", 0)
    ss.setdefault("storage_saved_rev", 0)
    ss.setdefault("storage_failed", False)
    ss.setdefault("ai_calls", 0)
    ss.setdefault("analysis", None)
    ss.setdefault("last_nav_home", 0)


def _merge(primary: list[dict], extra: list[dict]) -> list[dict]:
    ids = {x.get("id") for x in primary}
    return primary + [x for x in extra if x.get("id") not in ids]


def sync_storage() -> bool:
    """페이지마다 한 번 호출. 저장소를 동기화하고 로고 클릭/뒤로가기 홈 이동 신호를 돌려준다."""
    ss = st.session_state
    go_home = False
    with st.container(key="con_bridge"):
        if not ss.storage_loaded:
            res = _bridge(
                key="con_storage",
                data={"mode": "load", "nonce": ss.sid},
                on_snapshot_change=_noop,
                on_ack_change=_noop,
                on_nav_home_change=_noop,
            )
            snap = res.get("snapshot") if res else None
            if isinstance(snap, dict):
                ss.library = _merge(list(ss.library), snap.get("library") or [])[:LIBRARY_LIMIT]
                ss.history = _merge(list(ss.history), snap.get("history") or [])[:HISTORY_LIMIT]
                ss.storage_loaded = True
                if ss.storage_rev:
                    ss.storage_rev += 1
        elif ss.storage_rev != ss.storage_saved_rev:
            res = _bridge(
                key="con_storage",
                data={"mode": "save", "nonce": ss.sid, "rev": ss.storage_rev, "library": ss.library, "history": ss.history},
                on_snapshot_change=_noop,
                on_ack_change=_noop,
                on_nav_home_change=_noop,
            )
        else:
            res = _bridge(
                key="con_storage",
                data={"mode": "idle", "nonce": ss.sid},
                on_snapshot_change=_noop,
                on_ack_change=_noop,
                on_nav_home_change=_noop,
            )

        if res:
            ack = res.get("ack")
            if ack == -1:
                ss.storage_failed = True
            elif isinstance(ack, int) and ack == ss.storage_rev:
                ss.storage_saved_rev = ack
            nav = res.get("nav_home")
            if isinstance(nav, (int, float)) and nav > ss.last_nav_home:
                ss.last_nav_home = nav
                ss.analysis = None
                ss.pop("pending_url", None)
                try:
                    st.query_params.clear()
                except Exception:
                    pass
                go_home = True
    return go_home


def touch() -> None:
    st.session_state.storage_rev += 1


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


# ----------------------------------------------------------------- 보관함
def saved_ids() -> set[str]:
    return {item["product"]["id"] for item in st.session_state.library}


def save_item(item: dict) -> None:
    ss = st.session_state
    if item["product"]["id"] in saved_ids():
        return
    item = {**item, "id": uuid.uuid4().hex[:12], "saved_at": now_iso()}
    ss.library = [item, *ss.library][:LIBRARY_LIMIT]
    touch()


def remove_item(item_id: str) -> None:
    ss = st.session_state
    ss.library = [x for x in ss.library if x["id"] != item_id]
    touch()


def remove_product(product_id: str) -> None:
    ss = st.session_state
    ss.library = [x for x in ss.library if x["product"]["id"] != product_id]
    touch()


def import_library(items: list[dict]) -> int:
    ss = st.session_state
    valid = [x for x in items if isinstance(x, dict) and isinstance(x.get("product"), dict) and x.get("id")]
    before = len(ss.library)
    ss.library = _merge(list(ss.library), valid)[:LIBRARY_LIMIT]
    touch()
    return len(ss.library) - before


# ----------------------------------------------------------------- 분석 기록
def add_history(entry: dict) -> str:
    ss = st.session_state
    entry = {**entry, "id": uuid.uuid4().hex[:12], "ts": now_iso(), "feedback": {}}
    ss.history = [entry, *ss.history][:HISTORY_LIMIT]
    touch()
    return entry["id"]


def update_history(run_id: str, **fields) -> None:
    ss = st.session_state
    for h in ss.history:
        if h["id"] == run_id:
            h.update(fields)
            touch()
            return


def set_feedback(run_id: str, product_id: str, value: int | None) -> None:
    ss = st.session_state
    for h in ss.history:
        if h["id"] == run_id:
            fb = dict(h.get("feedback") or {})
            if value is None:
                fb.pop(product_id, None)
            else:
                fb[product_id] = value
            h["feedback"] = fb
            touch()
            return


def clear_history() -> None:
    st.session_state.history = []
    touch()
