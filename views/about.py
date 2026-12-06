"""서비스 안내 — 문제·처리 방식·검증 구조·한계·개인정보·로드맵."""

from __future__ import annotations

import streamlit as st

from con import services, ui

E = ui.E
S = services.settings()

st.html(
    """
<style>
.ab-h { font-weight:800; font-size:1.6rem; letter-spacing:-.02em; margin:.2rem 0 .2rem; }
.ab-lead { color:#6B7684; font-size:1rem; line-height:1.65; margin-bottom:1.2rem; }
.ab-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:.8rem; }
@media (max-width: 820px) { .ab-grid { grid-template-columns:1fr; } }
.ab-card { border:1px solid #E5E8EB; border-radius:16px; padding:1rem 1.1rem; background:#fff; }
.ab-card .k { font-size:.75rem; font-weight:800; color:#E5456E; letter-spacing:.02em; }
.ab-card .t { font-weight:800; margin:.25rem 0 .35rem; color:#191F28; }
.ab-card .d { font-size:.88rem; color:#4E5968; line-height:1.6; }
.ab-flow { display:flex; flex-wrap:wrap; align-items:stretch; gap:.4rem; margin:.4rem 0 1rem; }
.ab-node { flex:1 1 150px; background:#F7F8FA; border-radius:12px; padding:.7rem .8rem; font-size:.84rem; color:#4E5968; line-height:1.5; }
.ab-node b { display:block; color:#191F28; font-size:.9rem; margin-bottom:.15rem; }
.ab-arrow { align-self:center; color:#B0B8C1; font-weight:800; }
.ab-sec { font-weight:800; font-size:1.15rem; margin:1.6rem 0 .6rem; color:#191F28; }
.ab-dot { display:inline-block; width:.55rem; height:.55rem; border-radius:50%; margin-right:.4rem; }
.ab-tbl { width:100%; border-collapse:collapse; font-size:.88rem; }
.ab-tbl th { text-align:left; background:#F7F8FA; padding:.55rem .7rem; color:#4E5968; font-weight:700; }
.ab-tbl td { padding:.55rem .7rem; border-bottom:1px solid #F2F4F6; color:#191F28; vertical-align:top; line-height:1.55; }
</style>
<div class="ab-h">C-ON 은 이렇게 일해요</div>
<div class="ab-lead">쇼츠·릴스에서 마음에 드는 옷이나 화장품을 봤는데 제품명도 구매처도 없을 때,
수백 개 댓글을 뒤지고 캡처해서 이미지 검색을 반복하던 일을 줄여 주는 서비스예요.
<b>See-Origin</b>(크리에이터가 남긴 원본 출처)과 <b>Now</b>(지금 살 수 있는 판매처)를 근거와 함께 나란히 보여 드려요.</div>

<div class="ab-grid">
  <div class="ab-card"><div class="k">누구를 위해</div><div class="t">숏폼에서 제품을 발견한 사람</div>
  <div class="d">본문·댓글에 제품명이나 구매처가 없는 자랑·소개형 영상을 보고 같은 제품을 찾고 싶은 이용자</div></div>
  <div class="ab-card"><div class="k">어떤 일을</div><div class="t">제품 정보 탐색</div>
  <div class="d">영상 속 제품의 브랜드·제품명·색상 단서를 모으고, 실제 판매 페이지 후보를 비교해 고르는 일</div></div>
  <div class="ab-card"><div class="k">무엇을 줄이나</div><div class="t">탐색 시간과 도구 전환</div>
  <div class="d">댓글 확인 → 캡처 → 포털 이미지 검색 → 커뮤니티 질문으로 이어지던 반복 과정을 한 화면으로</div></div>
</div>

<div class="ab-sec">처리 구조 — 세 가지 계층이 역할을 나눠요</div>
<div class="ab-flow">
  <div class="ab-node"><b>① 수집</b>영상 제목·설명·태그·댓글, 채널 주인 답글, 대표 썸네일·초/중/후반 장면 4컷 (또는 직접 캡처)</div>
  <div class="ab-arrow">→</div>
  <div class="ab-node"><b>② 멀티모달 AI + 패션 비전</b>Gemini 쇼츠 영상 전체(장면·자막·음성) 또는 다중 장면 분석 + Marqo-FashionCLIP 영역 인식 (URL 생성 금지)</div>
  <div class="ab-arrow">→</div>
  <div class="ab-node"><b>③ 멀티몰 검색 + 유사도</b>공식 쇼핑 검색으로 여러 쇼핑몰 상품 확보, 텍스트·브랜드·카테고리·색상·이미지 유사도 점수로 재정렬</div>
  <div class="ab-arrow">→</div>
  <div class="ab-node"><b>④ 규칙 검증</b>승인 도메인, 접속(HTTP) 확인, 품절·중복·가격 정보 없음 제외, 가격순 정렬</div>
  <div class="ab-arrow">→</div>
  <div class="ab-node"><b>⑤ 사용자 승인</b>원본 장면과 병렬 비교, 이동 전 주소 확인, 검색어 수정·재검색, 보관함 저장</div>
</div>
"""
)

st.html('<div class="ab-sec">예상 오류와 대응</div>')
st.html(
    """
<table class="ab-tbl">
<tr><th style="width:28%">위험</th><th>C-ON 의 대응</th></tr>
<tr><td>존재하지 않는 쇼핑몰 링크를 만드는 환각</td><td>AI 는 링크를 만들 수 없어요. 화면의 링크는 <b>공식 쇼핑 검색 API 결과</b>와 <b>크리에이터가 직접 남긴 링크</b>뿐이며, 단축 URL 은 최종 목적지까지 따라가 도메인을 확인해요.</td></tr>
<tr><td>조명·필터·각도로 인한 다른 제품 오매칭</td><td>후보마다 원본 장면과 상품 이미지를 나란히 두고, 대표 색상·브랜드·카테고리 일치 여부와 점수 근거를 공개해요.</td></tr>
<tr><td>AI 추천 맹신으로 인한 오구매</td><td>결제는 하지 않고 판매처 링크까지만 연결해요. 이동 전에 도메인과 전체 주소를 확인하는 단계를 거쳐요.</td></tr>
<tr><td>AI·검색 서비스 장애나 한도 초과</td><td>AI 실패 시 규칙 기반 추출로, 검색 실패 시 승인된 쇼핑몰 검색 바로가기로 자동 전환해요. 같은 영상은 캐시로 재사용해 호출량을 줄여요.</td></tr>
<tr><td>SNS 로그인·비공개 데이터 접근 불가</td><td>공개된 영상 정보만 사용해요. 설명·댓글을 불러오지 못하면 사용자가 캡처와 메모로 단서를 직접 넣을 수 있어요.</td></tr>
</table>
"""
)

st.html('<div class="ab-sec">현재 연결 상태</div>')


def _status(ok: bool, label: str, on: str, off: str) -> str:
    color = "#0E9F6E" if ok else "#B0B8C1"
    return f'<tr><td><span class="ab-dot" style="background:{color}"></span>{E(label)}</td><td>{E(on if ok else off)}</td></tr>'


st.html(
    '<table class="ab-tbl"><tr><th style="width:28%">구성 요소</th><th>상태</th></tr>'
    + _status(S.ai_engine != "rules", "단서 추출 엔진", S.ai_engine_label, "규칙 기반 추출로 동작 중 (AI 키 미설정)")
    + _status(S.shopping_enabled, "쇼핑 검색", S.shopping_label, "미연결 — 승인 쇼핑몰 검색 바로가기 제공")
    + _status(True, "영상 정보 수집", "YouTube Data API" if S.youtube_api_key else "공개 메타데이터 (oEmbed·yt-dlp)", "")
    + _status(True, "보관함·기록 저장", "사용자 브라우저(localStorage)에만 저장", "")
    + "</table>"
)

st.html('<div class="ab-sec">현재 범위와 한계</div>')
st.html(
    """
<table class="ab-tbl">
<tr><th style="width:28%">구분</th><th>내용</th></tr>
<tr><td>지원 입력</td><td>YouTube Shorts·일반 영상 링크 + 선택적 캡처 1장·메모. Instagram 릴스·TikTok·직접 찍은 영상은 같은 구조(플랫폼 어댑터)로 확장 예정이에요.</td></tr>
<tr><td>지원 분야</td><td>패션·뷰티 중심. 사전에 없는 분야도 AI 추출은 동작하지만 규칙 기반 대체 경로의 정확도는 낮아요.</td></tr>
<tr><td>영상·장면 분석</td><td>Gemini 연결 시 쇼츠(3분 이하 공개 영상)는 영상 전체(화면·자막·음성)를 직접 분석하고, 미지원·실패 시 대표 및 초·중·후반 장면 4컷으로 자동 대체해요.</td></tr>
<tr><td>판매처 정보</td><td>품절·재고는 판매처 페이지 기준이에요. 상품명에 품절이 표기된 경우와 접속되지 않는 페이지만 규칙으로 걸러요.</td></tr>
<tr><td>평가</td><td>'기록·평가' 화면의 적중률은 이 브라우저에서 남긴 피드백 기준이에요. 실제 탐색 시간 단축 효과는 아직 측정하지 않았어요.</td></tr>
</table>
"""
)

st.html('<div class="ab-sec">개인정보</div>')
st.markdown(
    "- 올린 캡처 이미지는 분석 요청에만 쓰이고 서버에 저장하지 않아요. AI 엔진이 연결된 경우 분석을 위해 해당 AI 서비스로 전송돼요.\n"
    "- 보관함과 분석 기록은 **이 브라우저에만** 저장돼요. 다른 기기로 옮기려면 보관함의 '내보내기'를 이용하세요.\n"
    "- 로그인이나 개인 계정 연결이 필요 없어요."
)
