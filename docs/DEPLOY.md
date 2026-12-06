# 배포 가이드 — Streamlit Community Cloud

무료로 공개 URL(`https://<이름>.streamlit.app`)을 받는 방법입니다. 약 10분 걸립니다.

## 0. 준비물

- 이 저장소가 올라간 GitHub 계정 (공개 저장소)
- (권장) 아래 API 키 — 없어도 앱은 동작하지만 판매처 Top 3 와 AI 추출이 꺼집니다

| 키 | 발급처 | 비용 |
|---|---|---|
| Gemini (핵심 · 추천) | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) → Create API key (쇼츠 영상 전체 화면·자막·음성 분석) | 무료 등급 있음 |
| Serper Google 쇼핑 (핵심 · 추천) | [serper.dev](https://serper.dev) → 이메일·구글 로그인 → API Key 복사 (무신사·29CM·쿠팡·W컨셉 등 멀티 쇼핑몰 검색) | 무료 2,500회 (카드 불필요) |
| YouTube Data API v3 (권장) | [console.cloud.google.com](https://console.cloud.google.com) → 새 프로젝트 → *YouTube Data API v3* 사용 설정 → API 키 (애플리케이션 제한: 없음, API 제한: YouTube Data API v3) | 무료 (일 10,000 단위, 분석 1회당 약 2단위) |
| 네이버 쇼핑 검색 (선택 대안) | [developers.naver.com/apps](https://developers.naver.com/apps) → 애플리케이션 등록 → 사용 API **검색** → Client ID / Secret | 무료 (일 25,000회) |
| Claude (선택) | [console.anthropic.com](https://console.anthropic.com) → API Keys | 사용량 과금 |

> 클라우드 서버 IP 는 YouTube 가 자동 수집(yt-dlp)을 막는 경우가 있어, 배포 환경에서는 `YOUTUBE_API_KEY` 를 넣는 것을 권장합니다. 키가 없으면 제목·썸네일만 받는 oEmbed 로 대체되고, 화면에 그 사실이 안내됩니다.

## 1. 앱 만들기

1. [share.streamlit.io](https://share.streamlit.io) 에 GitHub 계정으로 로그인
2. **Create app** → **Deploy a public app from GitHub**
3. 입력
   - Repository: `alsgyu/C-ON-see-origin-now`
   - Branch: `main`
   - Main file path: `app.py`
   - App URL: 원하는 이름 (예: `c-on-finder`)
4. **Advanced settings**
   - Python version: **3.13** 또는 3.12 (3.10·3.13 에서 설치·테스트 확인)
   - Secrets: 아래 형식으로 붙여넣기

```toml
NAVER_CLIENT_ID = "발급받은 값"
NAVER_CLIENT_SECRET = "발급받은 값"
GEMINI_API_KEY = "발급받은 값"        # 또는 ANTHROPIC_API_KEY
YOUTUBE_API_KEY = "발급받은 값"
LLM_PROVIDER = "auto"
DAILY_AI_LIMIT = 300
SESSION_AI_LIMIT = 30
```

5. **Deploy** → 1~3분 뒤 앱이 열립니다.

## 2. 배포 후 확인

1. 상단 **서비스 안내** → "현재 연결 상태" 표에서 단서 추출 엔진·쇼핑 검색·영상 정보 수집이 초록색인지 확인
2. **제품 찾기** → 예시 영상 버튼으로 분석 → 3번 섹션에 판매처 후보가 나오는지 확인
3. 후보 하나를 **저장** → 새로고침 → 상단 보관함 숫자가 유지되는지 확인
4. 네이버 개발자 센터의 WEB 설정에 배포 주소(`https://<이름>.streamlit.app`)가 등록되어 있는지 확인

## 3. 운영 메모

- Secrets 는 앱 설정(⋮ → Settings → Secrets)에서 언제든 바꿀 수 있고, 저장하면 앱이 다시 시작됩니다.
- 무료 플랜은 일정 시간 접속이 없으면 잠들고, 다음 접속 때 깨어나는 데 수십 초 걸립니다. 시연 전에 미리 한 번 열어 두세요.
- AI 호출은 같은 영상·같은 조건이면 캐시를 재사용하고, `DAILY_AI_LIMIT`(서버 전체)·`SESSION_AI_LIMIT`(접속자별)를 넘으면 규칙 기반 추출로 자동 전환됩니다.
- `.streamlit/secrets.toml` 은 `.gitignore` 에 포함되어 있어 GitHub 에 올라가지 않습니다. 키를 코드나 README 에 직접 적지 마세요.

## 4. 로컬에서 배포 환경과 같게 실행

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # 값 채우기
streamlit run app.py
```

환경 변수로 넣어도 됩니다 (`export NAVER_CLIENT_ID=...`). 우선순위는 `st.secrets` → 환경 변수입니다.
