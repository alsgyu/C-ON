"""규칙 기반 검증 계층.

제안서 3번 '규칙 기반 코드' 계층: 링크 유효성·도메인 승인·정렬처럼 확률 모델에 맡기면
안 되는 판단을 결정적인 규칙으로 처리한다. LLM 이 만든 URL 은 이 서비스 어디에서도
사용하지 않으며, 화면에 노출되는 링크는 모두 (1) 쇼핑 검색 API 결과 또는
(2) 크리에이터가 영상 설명·댓글에 직접 남긴 링크뿐이다.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import requests

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36 C-ON/1.0"
)

# 승인된 국내외 주요 쇼핑 도메인 (하위 도메인 포함)
APPROVED_DOMAINS: dict[str, str] = {
    "naver.com": "네이버",
    "coupang.com": "쿠팡",
    "musinsa.com": "무신사",
    "29cm.co.kr": "29CM",
    "wconcept.co.kr": "W컨셉",
    "oliveyoung.co.kr": "올리브영",
    "ssg.com": "SSG",
    "lotteon.com": "롯데ON",
    "gmarket.co.kr": "G마켓",
    "auction.co.kr": "옥션",
    "11st.co.kr": "11번가",
    "kream.co.kr": "KREAM",
    "a-bly.com": "에이블리",
    "zigzag.kr": "지그재그",
    "hmall.com": "현대Hmall",
    "cjonstyle.com": "CJ온스타일",
    "gsshop.com": "GS SHOP",
    "lotteimall.com": "롯데홈쇼핑",
    "ssfshop.com": "SSF샵",
    "thehandsome.com": "더한섬닷컴",
    "hfashionmall.com": "H패션몰",
    "lfmall.co.kr": "LF몰",
    "kakao.com": "카카오",
    "tmon.co.kr": "티몬",
    "wemakeprice.com": "위메프",
    "interpark.com": "인터파크",
    "brandi.co.kr": "브랜디",
    "hiver.co.kr": "하이버",
    "fashionplus.co.kr": "패션플러스",
    "amazon.com": "Amazon",
    "uniqlo.com": "유니클로",
    "zara.com": "ZARA",
    "hm.com": "H&M",
    "nike.com": "나이키",
    "adidas.co.kr": "아디다스",
    "newbalance.co.kr": "뉴발란스",
    "amoremall.com": "아모레몰",
    "lghnh.com": "LG생활건강",
    "romand.co.kr": "롬앤",
    "clubclio.co.kr": "클럽클리오",
}

# 단축 URL 서비스 — 최종 목적지를 확인한 뒤에만 판단한다
SHORTENER_DOMAINS = {
    "bit.ly", "vo.la", "buly.kr", "naver.me", "coupa.ng", "link.coupang.com", "han.gl",
    "me2.do", "url.kr", "t.co", "tinyurl.com", "goo.gl", "linktr.ee", "lnk.bio", "shorturl.at",
    "abit.ly", "c11.kr", "ow.ly", "rebrand.ly",
}

# 쇼핑과 무관하거나 판매처로 보기 어려운 도메인 (원본 링크 후보에서 제외)
NON_SHOP_DOMAINS = {
    "youtube.com", "youtu.be", "instagram.com", "tiktok.com", "facebook.com", "twitter.com",
    "x.com", "blog.naver.com", "cafe.naver.com", "pf.kakao.com", "open.kakao.com", "discord.gg",
    "spotify.com", "music.apple.com", "linkedin.com", "threads.net", "forms.gle", "docs.google.com",
}


def host_of(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return ""
    return host[4:] if host.startswith("www.") else host


def _matches(host: str, domains) -> str | None:
    for d in domains:
        if host == d or host.endswith("." + d):
            return d
    return None


def is_shortener(url: str) -> bool:
    return _matches(host_of(url), SHORTENER_DOMAINS) is not None


def is_non_shop(url: str) -> bool:
    return _matches(host_of(url), NON_SHOP_DOMAINS) is not None


def mall_label(url: str) -> str | None:
    d = _matches(host_of(url), APPROVED_DOMAINS)
    return APPROVED_DOMAINS[d] if d else None


def classify(url: str) -> str:
    """'approved' | 'unlisted' | 'blocked'."""
    try:
        parsed = urlparse(url)
    except Exception:
        return "blocked"
    if parsed.scheme not in ("http", "https"):
        return "blocked"
    host = host_of(url)
    if not host or "." not in host:
        return "blocked"
    try:
        ipaddress.ip_address(host)
        return "blocked"  # IP 주소로 직접 연결되는 링크는 노출하지 않는다
    except ValueError:
        pass
    if host.startswith("xn--") or ".xn--" in host:
        return "blocked"  # 퓨니코드(유사 문자) 도메인 차단
    if _matches(host, APPROVED_DOMAINS):
        return "approved"
    return "unlisted"


TRUST_LABEL = {
    "approved": "승인된 쇼핑몰",
    "unlisted": "크리에이터 제공 링크 · 주소 확인 필요",
    "blocked": "차단된 링크",
}


def _is_public_host(host: str) -> bool:
    """서버 내부망(SSRF)으로 향하는 요청을 막기 위해 공인 IP 로만 해석되는지 확인."""
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError, OSError):
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def safe_fetch(
    url: str,
    timeout: float = 5.0,
    max_bytes: int = 0,
    max_hops: int = 6,
) -> tuple[str, int | None, bytes | None, str]:
    """리다이렉트를 한 단계씩 직접 따라가며 (최종 URL, 상태 코드, 본문, content-type) 반환.

    - 각 단계마다 http(s)·공인 IP 여부를 검사한다.
    - max_bytes == 0 이면 본문을 읽지 않는다.
    """
    current = url
    for _ in range(max_hops):
        parsed = urlparse(current)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return current, None, None, ""
        if not _is_public_host(parsed.hostname):
            return current, None, None, ""
        try:
            r = requests.get(
                current,
                headers={"User-Agent": USER_AGENT, "Accept-Language": "ko-KR,ko;q=0.9"},
                timeout=timeout,
                allow_redirects=False,
                stream=True,
            )
        except requests.RequestException:
            return current, None, None, ""
        if r.is_redirect or r.status_code in (301, 302, 303, 307, 308):
            loc = r.headers.get("Location")
            r.close()
            if not loc:
                return current, r.status_code, None, ""
            current = urljoin(current, loc)
            continue
        body = None
        ctype = r.headers.get("Content-Type", "")
        if max_bytes and r.status_code < 400:
            chunks, size = [], 0
            try:
                for chunk in r.iter_content(16384):
                    chunks.append(chunk)
                    size += len(chunk)
                    if size >= max_bytes:
                        break
                body = b"".join(chunks)
            except requests.RequestException:
                body = None
        r.close()
        return current, r.status_code, body, ctype
    return current, None, None, ""


def resolve(url: str, timeout: float = 5.0) -> tuple[str, int | None]:
    """리다이렉트를 따라가 최종 URL 과 상태 코드를 돌려준다 (본문은 받지 않음)."""
    final, status, _, _ = safe_fetch(url, timeout=timeout)
    return final, status


def check_link(url: str, timeout: float = 4.0) -> str:
    """'ok' (2xx/3xx) | 'dead' (404/410) | 'unknown' (차단·시간초과 등)."""
    _, status = resolve(url, timeout=timeout)
    if status is None:
        return "unknown"
    if status < 400:
        return "ok"
    if status in (404, 410):
        return "dead"
    return "unknown"


LINK_STATUS_LABEL = {"ok": "접속 확인", "dead": "판매 페이지 없음", "unknown": "접속 미확인"}
