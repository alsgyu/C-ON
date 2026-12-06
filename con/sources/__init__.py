"""영상 출처(플랫폼) 어댑터.

현재 버전은 YouTube(Shorts/일반 영상)만 지원한다. 플랫폼마다 `fetch_video()` 가
같은 형태의 dict(아래 VIDEO_FIELDS)를 돌려주도록 맞추면, 이후 Instagram Reels·TikTok·
직접 촬영한 영상 업로드를 추가할 때 추출·검색·검증 계층은 그대로 재사용된다.
"""

from __future__ import annotations

from urllib.parse import urlparse

VIDEO_FIELDS = (
    "platform", "video_id", "url", "title", "channel", "channel_id", "description", "tags",
    "comments", "is_short", "duration", "frames", "fetched_via", "warnings",
)

PLATFORMS = {
    "youtube": {"label": "YouTube Shorts / 영상", "status": "available"},
    "instagram": {"label": "Instagram Reels", "status": "planned"},
    "tiktok": {"label": "TikTok", "status": "planned"},
    "upload": {"label": "개인 영상", "status": "planned"},
}


def detect_platform(url: str) -> str | None:
    url = (url or "").strip()
    if not url:
        return None
    if "://" not in url:
        url = "https://" + url
    host = (urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host.endswith("youtube.com") or host == "youtu.be" or host.endswith("youtube-nocookie.com"):
        return "youtube"
    if host.endswith("instagram.com"):
        return "instagram"
    if host.endswith("tiktok.com"):
        return "tiktok"
    return None
