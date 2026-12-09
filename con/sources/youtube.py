"""YouTube(Shorts/일반 영상) 어댑터.

수집 순서
1. YouTube Data API v3 (YOUTUBE_API_KEY 가 있을 때) — 클라우드 배포 환경에서 가장 안정적
2. yt-dlp (키 없이 공개 메타데이터·댓글 수집) — 일부 클라우드 IP 에서는 차단될 수 있음
3. oEmbed (제목·채널만) — 항상 동작하는 최소 경로

영상 파일 자체는 내려받지 않는다(제안서 '제외 2: 실시간 동영상 프레임 파싱').
장면 이미지는 YouTube 가 공개 제공하는 썸네일·자동 프레임(hq1~hq3)을 사용하고,
사용자가 원하면 직접 캡처를 업로드한다.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import parse_qs, urlparse

import requests

from ..lexicon import is_question
from ..verify import USER_AGENT

ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
TIMEOUT = 8


def parse_video_id(url: str) -> tuple[str | None, bool]:
    """(video_id, is_shorts_url). 지원하지 않는 형식이면 (None, False)."""
    url = (url or "").strip()
    if not url:
        return None, False
    if ID_RE.match(url):
        return url, False
    if "://" not in url:
        url = "https://" + url
    try:
        p = urlparse(url)
    except ValueError:
        return None, False
    host = (p.hostname or "").lower()
    if host.startswith("www.") or host.startswith("m."):
        host = host.split(".", 1)[1]
    parts = [s for s in p.path.split("/") if s]
    vid, shorts = None, False
    if host == "youtu.be" and parts:
        vid = parts[0]
    elif host.endswith("youtube.com") or host.endswith("youtube-nocookie.com"):
        if parts and parts[0] in ("shorts", "embed", "live", "v", "e") and len(parts) > 1:
            vid, shorts = parts[1], parts[0] == "shorts"
        else:
            vid = (parse_qs(p.query).get("v") or [None])[0]
    if vid and ID_RE.match(vid):
        return vid, shorts
    return None, False


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def _iso_duration(text: str) -> int | None:
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", text or "")
    if not m:
        return None
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


# ---------------------------------------------------------------- 수집 경로들
def _via_data_api(video_id: str, key: str) -> dict:
    base = "https://www.googleapis.com/youtube/v3"
    r = requests.get(
        f"{base}/videos",
        params={"part": "snippet,contentDetails", "id": video_id, "key": key},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    items = r.json().get("items") or []
    if not items:
        raise LookupError("영상을 찾을 수 없습니다. 비공개 또는 삭제된 영상일 수 있습니다.")
    sn, cd = items[0]["snippet"], items[0].get("contentDetails", {})
    info = {
        "title": sn.get("title", ""),
        "channel": sn.get("channelTitle", ""),
        "channel_id": sn.get("channelId", ""),
        "description": sn.get("description", ""),
        "tags": sn.get("tags") or [],
        "duration": _iso_duration(cd.get("duration", "")),
        "comments": [],
    }
    try:
        rc = requests.get(
            f"{base}/commentThreads",
            params={
                "part": "snippet,replies", "videoId": video_id, "maxResults": 100,
                "order": "relevance", "textFormat": "plainText", "key": key,
            },
            timeout=TIMEOUT,
        )
        if rc.ok:
            for th in rc.json().get("items", []):
                top = th["snippet"]["topLevelComment"]["snippet"]
                info["comments"].append(_api_comment(top, info["channel_id"], False))
                for rep in (th.get("replies") or {}).get("comments", []):
                    info["comments"].append(_api_comment(rep["snippet"], info["channel_id"], True))
    except requests.RequestException:
        pass
    return info


def _api_comment(sn: dict, channel_id: str, is_reply: bool) -> dict:
    author_id = (sn.get("authorChannelId") or {}).get("value", "")
    return {
        "text": sn.get("textOriginal") or sn.get("textDisplay") or "",
        "author": sn.get("authorDisplayName", ""),
        "is_uploader": bool(channel_id) and author_id == channel_id,
        "likes": int(sn.get("likeCount") or 0),
        "is_reply": is_reply,
    }


class _QuietLogger:
    def debug(self, msg):  # noqa: D401
        pass

    info = warning = debug

    def error(self, msg):
        logging.getLogger("con.youtube").info("yt-dlp: %s", msg)


def _via_ytdlp(video_id: str, with_comments: bool = True) -> dict:
    import yt_dlp

    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "socket_timeout": 10,
        "logger": _QuietLogger(),
    }
    if with_comments:
        opts["getcomments"] = True
        opts["extractor_args"] = {
            "youtube": {"max_comments": ["60", "all", "10", "5"], "comment_sort": ["top"]}
        }
    with yt_dlp.YoutubeDL(opts) as ydl:
        data = ydl.extract_info(watch_url(video_id), download=False)
    comments = []
    for c in data.get("comments") or []:
        comments.append(
            {
                "text": c.get("text") or "",
                "author": c.get("author") or "",
                "is_uploader": bool(c.get("author_is_uploader")),
                "likes": int(c.get("like_count") or 0),
                "is_reply": (c.get("parent") or "root") != "root",
            }
        )
    return {
        "title": data.get("title") or "",
        "channel": data.get("channel") or data.get("uploader") or "",
        "channel_id": data.get("channel_id") or "",
        "description": data.get("description") or "",
        "tags": data.get("tags") or [],
        "duration": data.get("duration"),
        "comments": comments,
    }


def _via_oembed(video_id: str) -> dict:
    r = requests.get(
        "https://www.youtube.com/oembed",
        params={"url": watch_url(video_id), "format": "json"},
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT,
    )
    if r.status_code in (401, 403, 404):
        raise LookupError("영상을 찾을 수 없습니다. 비공개 또는 삭제된 영상일 수 있습니다.")
    r.raise_for_status()
    d = r.json()
    return {
        "title": d.get("title", ""),
        "channel": d.get("author_name", ""),
        "channel_id": "",
        "description": "",
        "tags": [],
        "duration": None,
        "comments": [],
    }


# ---------------------------------------------------------------- 장면 이미지
def _exists(url: str) -> bool:
    try:
        return requests.head(url, timeout=4).status_code == 200
    except requests.RequestException:
        return False


def frames(video_id: str, is_short: bool = False) -> list[dict]:
    """대표 썸네일 + 자동 프레임 3장. 쇼츠는 세로 원본 비율 썸네일(oardefault)이 있으면 그것을 대표로 쓴다."""
    base = f"https://i.ytimg.com/vi/{video_id}"
    candidates = ([f"{base}/oardefault.jpg"] if is_short else []) + [f"{base}/maxresdefault.jpg"]
    cover = next((u for u in candidates if _exists(u)), f"{base}/hqdefault.jpg")
    return [
        {"key": "cover", "label": "대표 썸네일", "url": cover},
        {"key": "hq1", "label": "초반 장면", "url": f"{base}/hq1.jpg"},
        {"key": "hq2", "label": "중간 장면", "url": f"{base}/hq2.jpg"},
        {"key": "hq3", "label": "후반 장면", "url": f"{base}/hq3.jpg"},
    ]


def _is_short(video_id: str, url_hint: bool, duration: int | None) -> bool:
    if url_hint:
        return True
    if duration is not None and duration > 180:
        return False
    try:
        r = requests.head(
            f"https://www.youtube.com/shorts/{video_id}",
            headers={"User-Agent": USER_AGENT},
            timeout=4,
            allow_redirects=False,
        )
        return r.status_code == 200
    except requests.RequestException:
        return False


INFO_COMMENT_RE = re.compile(r"(https?://|정보|상의|하의|아우터|신발|가방|브랜드|품번|무신사|29cm|쿠팡|올리브영|착장|제품)", re.IGNORECASE)


def _order_comments(comments: list[dict], limit: int = 60) -> list[dict]:
    """채널 주인 댓글 → 제품 정보·링크 포함 댓글 → 질문 댓글 → 좋아요 순으로 정리."""

    def rank(c: dict) -> tuple:
        txt = c["text"]
        has_info = bool(INFO_COMMENT_RE.search(txt)) and not is_question(txt)
        return (not c["is_uploader"], not has_info, not is_question(txt), -c["likes"])

    seen, out = set(), []
    for c in sorted(comments, key=rank):
        key = c["text"].strip()[:160]
        if key and key not in seen:
            seen.add(key)
            out.append(c)
        if len(out) >= limit:
            break
    return out


def fetch_video(video_id: str, url_hint_short: bool = False, api_key: str | None = None) -> dict:
    via, warnings = [], []
    info = None
    if api_key:
        try:
            info = _via_data_api(video_id, api_key)
            via.append("YouTube Data API")
        except LookupError:
            raise
        except Exception:
            warnings.append("YouTube Data API 호출에 실패해 다른 경로로 수집했어요.")
    if info is None:
        try:
            info = _via_ytdlp(video_id)
            via.append("공개 메타데이터(yt-dlp)")
        except Exception:
            warnings.append("영상 설명·댓글을 가져오지 못했어요. 필요하면 '장면 바꾸기 · 메모 추가'에서 찾는 제품을 메모로 알려 주세요.")
    if info is None:
        info = _via_oembed(video_id)  # 실패 시 LookupError 가 사용자에게 전달된다
        via.append("oEmbed")
    is_short = _is_short(video_id, url_hint_short, info["duration"])
    return {
        "platform": "youtube",
        "video_id": video_id,
        "url": watch_url(video_id),
        "title": info["title"],
        "channel": info["channel"],
        "channel_id": info["channel_id"],
        "description": info["description"],
        "tags": info["tags"][:30],
        "comments": _order_comments(info["comments"]),
        "comment_total": len(info["comments"]),
        "is_short": is_short,
        "duration": info["duration"],
        "frames": frames(video_id, is_short),
        "fetched_via": via,
        "warnings": warnings,
    }
