# C-ON · See-Origin & Now

> 숏폼 영상 속 **제품명·구매처가 표기되지 않은 패션·뷰티 제품**을, 크리에이터가 남긴 **원본 출처(See-Origin)** 와 **지금 살 수 있는 판매처(Now)** 로 근거와 함께 찾아 주는 웹서비스

| 항목 | 내용 |
|---|---|
| 과목 | 인공지능창의설계 최종 프로젝트 |
| 배포 주소 | `https://<배포 후 주소 기입>.streamlit.app` ([배포 방법](docs/DEPLOY.md)) |
| 지원 입력 | YouTube Shorts · 일반 영상 링크 (+ 선택: 캡처 1장, 메모) |
| 확장 예정 | Instagram Reels · TikTok · 직접 찍은 영상 (플랫폼 어댑터 구조로 준비됨) |
| 실행 환경 | Python 3.10 – 3.13 (3.10·3.13 에서 테스트) · Streamlit 1.65 |

<p>
  <img src="docs/images/landing.jpg" width="32%" alt="랜딩 화면: 유튜브 링크 입력">
  <img src="docs/images/result.jpg" width="32%" alt="분석 결과: 영상에서 찾은 제품과 판단 근거">
  <img src="docs/images/origin.jpg" width="32%" alt="원본 출처: 크리에이터 링크 검증 결과">
</p>

---

## 1. 사용자 가치

**숏폼을 보다 마음에 드는 옷이나 화장품을 발견했지만 제품명도 구매처도 없는 사람**이,
댓글 확인 → 캡처 → 포털 이미지 검색 → 커뮤니티 질문으로 이어지던 탐색을
**링크 하나로** 끝내고, **원본 링크와 판매처 후보를 근거와 함께 비교한 뒤 직접 골라** 저장할 수 있게 합니다.

C-ON 은 "정답 하나"를 단정하지 않습니다. 각 후보가 왜 올라왔는지(브랜드·카테고리·색상·텍스트 일치)를 공개하고,
판매처로 이동하기 전에 도메인과 전체 주소를 확인시키는 **사용자 승인 단계**를 둡니다.

## 2. 핵심 기능 (제안서 MVP 대응)

| 제안서 MVP | 구현 |
|---|---|
| ① 캡처 이미지 + 텍스트 단서 입력 | YouTube 링크 입력 → 제목·설명·태그·댓글(채널 주인 답글 우선)·장면(대표 썸네일·자동 프레임 3장) 자동 수집. 직접 캡처 1장·메모 추가 가능 |
| ② 공식 제품명 + 대체 상품 Top 3 (쇼핑 검색 API) | 생성형 AI(또는 규칙 엔진)가 브랜드·제품명·색상·카테고리 단서와 검색어를 정리 → 네이버 쇼핑 검색 API 로 실제 판매 상품 확보 → 설명 가능한 일치도 점수로 Top 3 |
| ③ 원본 캡처와 결과 비교 + 키워드 수정·재검색 | 왼쪽에 분석한 장면을 고정하고 후보 이미지·대표 색상을 나란히 비교, 검색어 직접 수정·재검색, 장면 바꾸기·메모 추가 후 재분석 |
| 위험 대응 | AI 는 URL 을 만들 수 없음(검색 API·크리에이터 링크만 노출), 승인 도메인·HTTP 상태·품절·중복 규칙 검증, 이동 전 주소 확인, AI 장애 시 규칙 기반 자동 대체 |

추가 기능

- **원본 출처 카드**: 설명란·채널 주인 댓글의 링크를 단축 URL 끝까지 안전하게 따라가 실제 도메인·접속 상태(접속 확인 / 판매 페이지 없음 / 접속 미확인)를 표시
- **보관함**: 원본 장면과 저장한 상품을 나란히 다시 열기, JSON 내보내기·가져오기 (브라우저에만 저장)
- **기록·평가**: 실행마다 입력 조건·추출 단서·검색어·상위 후보·처리 시간을 기록하고 👍/👎 피드백으로 적중률 계산, CSV/JSON 내보내기 (보고서 근거 자료)

## 3. 처리 구조

```mermaid
flowchart LR
    A[YouTube 링크<br/>+ 캡처·메모] --> B[① 수집<br/>제목·설명·태그·댓글<br/>장면 이미지]
    B --> C[원본 링크 검증<br/>단축 URL 추적·SSRF 차단<br/>승인 도메인·HTTP 상태]
    B --> D[② 단서 추출<br/>Claude / Gemini<br/>실패 시 규칙 엔진]
    C --> D
    D --> E[③ 쇼핑 검색 API<br/>네이버 쇼핑]
    E --> F[④ 규칙 검증 + 일치도<br/>가격·품절·중복·도메인·접속<br/>텍스트·브랜드·카테고리·색상]
    F --> G[⑤ 사용자 승인<br/>장면 비교·주소 확인<br/>재검색·저장·피드백]
```

| 계층 | 역할 | 코드 |
|---|---|---|
| 생성형 AI | 줄임말·은어·해시태그·장면 속 색상/소재 → 제품 단서·검색어 (JSON 스키마 강제, URL 생성 금지, 링크는 `[L1]` ID 로만 참조) | `con/extract/llm.py` |
| 규칙 엔진 (대체 경로) | 사전 기반 카테고리·색상·브랜드 인식, 순위형 설명란 파싱, 같은 제품 병합 | `con/extract/rules.py`, `con/lexicon.py` |
| 검색 API + 유사도 | 네이버 쇼핑 검색, 텍스트(문자 2-gram)·브랜드·카테고리·색상(CIELab 대표색) 가중 점수 | `con/search/naver.py`, `con/rank.py`, `con/imaging.py` |
| 규칙 코드 | 승인 도메인·퓨니코드/IP 차단, 리다이렉트 단계별 공인 IP 확인, HTTP 상태, 품절·가격·중복 필터 | `con/verify.py`, `con/pipeline.py` |
| 운영 | 결과 캐시, 일·세션 AI 호출 한도, 브라우저 저장소(localStorage) | `con/services.py`, `con/state.py` |

일치도 점수 = 텍스트 0.45 + 브랜드 0.25 + 카테고리 0.15 + 색상 0.15 (단서에 없는 신호는 빼고 가중치를 다시 나눔). 후보마다 "근거" 버튼으로 항목별 점수와 이유를 볼 수 있습니다.

## 4. 빠르게 실행하기

```bash
git clone https://github.com/alsgyu/C-ON-see-origin-now.git
cd C-ON-see-origin-now
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

브라우저에서 `http://localhost:8501` 이 열립니다. **API 키가 하나도 없어도** 규칙 기반 추출 + 원본 링크 검증 + 승인 쇼핑몰 검색 바로가기로 동작합니다.
전체 기능(AI 추출, 판매처 Top 3)을 쓰려면 `.streamlit/secrets.toml.example` 을 `.streamlit/secrets.toml` 로 복사해 키를 채우세요.

| 키 | 용도 | 없을 때 |
|---|---|---|
| `NAVER_CLIENT_ID` / `NAVER_CLIENT_SECRET` | 판매처 Top 3 (네이버 쇼핑 검색 API, 무료) | 승인 쇼핑몰 검색 바로가기 제공 |
| `ANTHROPIC_API_KEY` 또는 `GEMINI_API_KEY` | 생성형 AI 단서 추출 (이미지 포함) | 규칙 기반 추출 |
| `YOUTUBE_API_KEY` (선택) | 설명·댓글 수집 안정화 (클라우드 배포 권장) | yt-dlp → oEmbed 순으로 수집 |
| `LLM_PROVIDER` | `auto`·`claude`·`gemini`·`rules` | `auto` (Claude → Gemini → 규칙) |
| `DAILY_AI_LIMIT` / `SESSION_AI_LIMIT` | 비용 관리용 호출 한도 | 300 / 30 |

배포는 [docs/DEPLOY.md](docs/DEPLOY.md) 를 따라 Streamlit Community Cloud 에 올리면 됩니다.

## 5. 테스트

```bash
pip install -r requirements-dev.txt
pytest
```

네트워크·API 키 없이 실행되는 단위 테스트 43개: 링크 파싱, 승인 도메인·SSRF 차단, 한국어 단어 경계 매칭, 원본 링크 라벨 추출, 순위형 영상의 제품 분리·순서, 메모 우선 병합, AI 결과의 가짜 링크 ID 제거, AI 실패 시 규칙 대체, 쇼핑 후보 규칙 필터(중복·품절·가격 없음·차단 도메인·접속 불가), 일치도 점수 설명, 대표 색상 추출.

## 6. 폴더 구조

```
app.py                  # 진입점: 페이지 내비게이션, 테마, 브라우저 저장소 동기화
views/
  find.py               # 제품 찾기 (입력 → 분석 → 제품·원본·판매처 비교)
  library.py            # 보관함
  history.py            # 기록·평가
  about.py              # 서비스 안내 (처리 구조·위험 대응·연결 상태·한계)
con/
  sources/              # 플랫폼 어댑터 (youtube.py, 이후 instagram·tiktok·upload)
  origin.py             # 크리에이터 원본 링크 수집·검증
  extract/              # 단서 추출 (llm.py, rules.py, 공통 정규화)
  search/               # 네이버 쇼핑 검색, 쇼핑몰 바로가기
  rank.py  imaging.py   # 일치도 점수, 대표 색상
  verify.py             # 도메인·HTTP 규칙 검증, 안전한 요청
  pipeline.py           # Streamlit 과 분리된 처리 파이프라인
  services.py state.py ui.py config.py lexicon.py textutil.py
tests/                  # pytest 단위 테스트
docs/                   # 배포 가이드, 보고서·시연 가이드
```

## 7. 확장 계획

`con/sources/` 는 플랫폼마다 같은 형태의 영상 정보(`제목·설명·댓글·장면 이미지`)를 돌려주는 어댑터 구조입니다.
새 플랫폼은 어댑터 하나만 추가하면 이후 단계(원본 링크 검증 → 단서 추출 → 검색 → 검증)를 그대로 사용합니다.

1. **Instagram Reels**: 공개 게시물의 캡션·썸네일(oEmbed) + 사용자 캡처
2. **TikTok**: 공개 oEmbed 캡션·썸네일
3. **직접 찍은 영상**: 업로드한 영상에서 장면 몇 장을 추출해 같은 파이프라인에 전달

## 8. 검증 범위와 한계 (정직한 현황)

| 구분 | 상태 |
|---|---|
| 실제 동작 확인 | YouTube 영상 수집(yt-dlp·oEmbed), 원본 링크 추적·접속 확인, 규칙 기반 추출, 장면 대표 색상, 보관함·기록 저장/새로고침 유지, 데스크톱·모바일 화면 |
| 코드·단위 테스트로만 확인 | Claude·Gemini 추출, 네이버 쇼핑 검색 (API 응답 형식에 맞춰 구현했고 가짜 응답으로 테스트함 — 실제 키로 시연 전 확인 필요) |
| 알려진 한계 | 영상 파일 프레임을 직접 분석하지 않음(공개 썸네일·캡처만), 규칙 엔진은 사전에 있는 단어만 인식, 쿠팡 등 일부 쇼핑몰은 봇 차단으로 "접속 미확인", 클라우드 서버 IP 에서 yt-dlp 가 차단될 수 있어 `YOUTUBE_API_KEY` 권장 |

## 9. AI 활용 고지

이 저장소의 코드와 문서 초안은 생성형 AI 코딩 도구(Claude Code)의 도움을 받아 작성했습니다.
서비스 기획·문제 정의·MVP 범위·위험 대응 방향은 제안서에서 정한 내용을 따랐고,
AI 가 만든 결과의 검토·수정 판단과 실제 사용 검증은 [docs/REPORT_GUIDE.md](docs/REPORT_GUIDE.md) 의 "AI 도움과 본인 판단" 표에 정리합니다.
