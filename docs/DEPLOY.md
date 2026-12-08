# 배포 가이드 (Streamlit Community Cloud)

무료 공개 URL(`https://c-on-finder.streamlit.app/`)로 배포하는 절차입니다.

## 1. 준비물 (API 키)

| 키 | 발급처 | 비용 |
|---|---|---|
| `GEMINI_API_KEY` (핵심) | https://aistudio.google.com/apikey → Create API key (쇼츠 영상 전체 화면, 자막, 음성 분석) | 무료 등급 |
| `SERPER_API_KEY` (핵심) | https://serper.dev → 이메일 또는 구글 로그인 → API Key 복사 (무신사, 하이버, 29CM, W컨셉 등 멀티 쇼핑몰 검색) | 무료 2,500회 (카드 불필요) |
| `YOUTUBE_API_KEY` (권장) | https://console.cloud.google.com → YouTube Data API v3 사용 설정 → API 키 (애플리케이션 제한: 없음, API 제한: YouTube Data API v3) | 무료 (일 10,000단위) |
| `NAVER_CLIENT_ID` / `SECRET` (선택) | https://developers.naver.com/apps (사용 시 Serper 대신 선택 가능) | 무료 |

## 2. Streamlit Community Cloud 배포

1. https://share.streamlit.io 에 GitHub 계정으로 로그인
2. **Create app** → **Deploy a public app from GitHub**
3. 설정 입력:
   - Repository: `alsgyu/C-ON_see-origin-now`
   - Branch: `main`
   - Main file path: `app.py`
   - App URL: `c-on-finder`
4. **Advanced settings**:
   - Python version: `3.12` 또는 `3.13`
   - Secrets:
     ```toml
     GEMINI_API_KEY = "발급받은 값"
     YOUTUBE_API_KEY = "발급받은 값"
     SERPER_API_KEY = "발급받은 값"
     ```
5. **Deploy** 클릭 후 1~3분 뒤 `https://c-on-finder.streamlit.app/` 접속

## 3. 배포 후 확인

1. 상단 **정보** 메뉴에서 `영상 분석`, `쇼핑 검색`, `유튜브 수집`이 모두 `연결됨`인지 확인
2. 메인 **인기 룩북**의 `이 옷 찾기` 버튼으로 실행해 찾은 제품, 원본 링크, 판매처 후보가 정상 표시되는지 확인
3. 후보 하나를 **저장** → 새로고침 → 상단 **보관함**에 동일 항목이 유지되는지 확인

## 4. 운영 메모

- Streamlit Cloud 무료 플랜은 12시간 이상 접속이 없으면 절전 상태로 전환되며, 재접속 시 버튼 클릭 후 30초~1분 안에 깨어납니다. 시연 및 평가 전에 미리 한 번 접속해 두세요.
- `.streamlit/secrets.toml`은 `.gitignore`에 포함되어 GitHub에 올라가지 않습니다.
