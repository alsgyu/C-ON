# C-ON (See-Origin & Now)

> 유튜브 쇼츠 링크 하나로 영상 속 옷의 **원본 출처(See-Origin)** 와 **여러 쇼핑몰 판매처(Now)** 를 찾아 비교하고 저장하는 AI 웹서비스

- **배포 주소**: https://c-on-finder.streamlit.app/
- **GitHub**: https://github.com/alsgyu/C-ON
- **강좌**: 인하대학교 [인공지능창의설계 26-2] 김병형 교수님 강좌
- **지원 플랫폼**: YouTube Shorts, YouTube 일반 영상 *(Instagram Reels, TikTok, 개인 영상 준비중)*
- **접근 조건**: 로그인 불필요 (보관함과 검색 기록은 사용자 브라우저에만 비공개 저장)

---

## 왜 만들었는가 (기존의 불편함과 필요성)

숏폼(YouTube Shorts)에서 마음에 드는 옷을 발견해도 영상 본문이나 댓글에 정확한 제품명과 구매처가 없는 경우가 많습니다. 기존에는 옷 하나를 찾기 위해 아래와 같은 번거로운 과정을 사용자가 직접 반복해야 했습니다.

1. 영상을 멈추고 수십 개 댓글에서 "어디 제품인가요?" 질문과 답글을 일일이 뒤짐
2. 제품 정보가 없으면 화면을 캡처한 뒤 네이버 쇼핑렌즈나 포털 이미지 검색 앱을 따로 열음
3. 네이버 렌즈 등 기존 도구는 유튜브 링크를 바로 넣을 수 없고 정지 화면 1장만 보기 때문에 영상 속 자막이나 말로 언급된 브랜드 단서를 활용하지 못함
4. 크리에이터가 단축 링크를 남겼더라도 들어가 보면 이미 품절이거나 판매 종료된 경우가 많아 결국 무신사, 29CM, W컨셉, 쿠팡을 다시 돌며 재검색함
5. 힘들게 찾은 후보를 나중에 다시 비교하려면 캡처와 링크를 메모장에 따로 모아 둬야 함

**C-ON은 이 단절된 탐색 과정을 링크 하나로 통합하기 위해 제작했습니다.** 사용자가 쇼츠 링크만 넣으면 영상 전체(화면, 자막, 음성)와 댓글 단서를 한 번에 모아 크리에이터 원본 출처(See-Origin)와 지금 살 수 있는 여러 쇼핑몰 판매처(Now)를 비교하고, 마음에 드는 후보만 보관함에 저장해 다시 열어 볼 수 있습니다.

---

## 주요 화면 및 기능

### 1) 메인 화면 (링크 검색 및 인기 룩북)
유튜브 쇼츠 링크, 이미지 넣기, 메모 입력과 함께 메인 화면의 인기 룩북 카드로 바로 제품을 탐색할 수 있습니다.

![메인 화면](docs/images/landing.jpg)

### 2) 영상 분석 및 원본 출처 (See-Origin)
쇼츠 전체(장면, 자막, 음성)에서 등장 제품과 시점(`0:04`), 장면 속 의류 썸네일을 추출하고 크리에이터 원본 출처를 연결합니다.

![영상 분석 및 원본 출처](docs/images/origin.jpg)

### 3) 멀티 쇼핑몰 판매처 비교 (Now)
여러 쇼핑몰(무신사, 머스트잇, 위시버킷, 하이버 등)의 판매 후보를 추천순, 유사도순, 낮은 가격순으로 비교하고 이동 전 주소 확인을 거쳐 판매처로 이동합니다.

![멀티 쇼핑몰 판매처 비교](docs/images/result.jpg)

### 4) 보관함 (선택 저장 및 다시 열기)
마음에 드는 후보만 선택해 원본 영상 장면과 함께 브라우저에 저장하고, 새로고침이나 재접속 후에도 그대로 다시 열어 봅니다.

![보관함](docs/images/library.jpg)

---

## 1. 제공 범위와 사용자에게 남는 결정

- **현재 제공 범위**: 유튜브 쇼츠 및 일반 영상 단서 추출(화면, 자막, 음성, 설명, 댓글), 크리에이터 원본 링크 추적과 접속 상태 확인, 멀티 쇼핑몰 상품 비교(동일 제품 우선), 선택한 후보의 보관함 저장과 다시 열기, 검색 기록 CSV/JSON 내보내기
- **사용자에게 남는 결정**: 영상 속 옷과 추천 후보의 최종 대조, 동일 제품 또는 유사 상품 선택, 공식 판매처로 이동해 최신 가격과 재고를 확인한 뒤 직접 구매 *(결제 및 주문 대행 제외)*

---

## 2. 사용 방법 및 예시 유튜브 쇼츠

1. [https://c-on-finder.streamlit.app/](https://c-on-finder.streamlit.app/) 접속 후 유튜브 링크 입력 *(또는 메인 `인기 룩북` 카드의 `이 옷 찾기` 클릭)*
2. 필요 시 `이미지 넣기` 또는 `메모` 입력 후 **검색**
3. 결과 화면에서 찾은 제품별 **원본 링크**와 **판매처(동일 제품 / 비슷한 상품)** 를 비교하고 마음에 드는 상품 **저장**
4. 상단 **보관함**에서 저장한 상품과 원본 장면을 다시 확인 *(좌측 상단 로고 또는 뒤로가기로 메인 복귀)*

| 구분 | 예시 유튜브 쇼츠 | 확인 포인트 |
|---|---|---|
| 남성 코디 | https://www.youtube.com/shorts/Gx4xZ8arB_o | 35초 영상 전체 분석, 5개 제품과 등장 시점 추출, 원본 링크 품절 판별, 하이버 동일 제품 1, 2위 및 여러 쇼핑몰 비교 |
| 여성 코디 | https://www.youtube.com/shorts/1jP1EAq0DIQ | 겨울 아우터 착장 인식 및 다중 쇼핑몰 후보 비교 |
| 아우터 | https://www.youtube.com/shorts/ksFh4pWdhOg | 자켓 단서 추출 및 재검색과 장면 변경 확인 |
| 데일리룩 | https://www.youtube.com/shorts/klM979ID5us | 셔츠 코디 분리 및 보관함 저장과 재접속 유지 확인 |

---

## 3. 시스템 구조와 주요 설계 판단

```text
유튜브 링크 (+ 이미지 넣기 / 메모)
  → YouTube Data API (제목, 전체 설명 5,000자, 업로더 고정 댓글 2,500자 줄바꿈 보존, 4컷 장면) + 원본 링크 검증
  → Gemini 쇼츠 2fps 전체 영상 분석 + Marqo-FashionCLIP 4컷 의류 인식 (URL 생성 금지)
  → Serper 웹 검색 + 이미지 검색 병렬 실행 (Google CDN 썸네일 확보 + JSON-LD / OpenGraph 검증)
  → 1단계 FashionCLIP, 브랜드, 색상 정렬 → 2단계 Gemini 멀티모달 시각 리랭킹(오답 필터링) → 사용자 확인 및 저장
```

- **환각 방지**: AI는 검색 단서와 검색어만 생성하며 URL을 만들지 않습니다. 모든 링크는 실제 검색 결과와 크리에이터 원본 링크를 검증해 노출합니다.
- **멀티 쇼핑몰 전환**: 초기 네이버 쇼핑 API 단일 의존에서 Serper 검색과 페이지 메타 검증 구조로 전환해 무신사, 하이버, W컨셉, SSF샵, 머스트잇, GS SHOP, 쿠팡 등 실제 상품 상세 페이지로 직접 연결합니다.
- **장애 및 비용 통제**: 캐시 재사용, 일일 및 세션 AI 한도(`300` / `30`), Gemini 과부하(503) 시 재시도와 경량 모델 대체 및 규칙 기반 전환, 쇼핑 검색 장애 시 쇼핑몰 바로가기와 Google 렌즈 유지.

---

## 4. 확인한 결과와 남은 한계

- **확인한 사실**
  - 단위 테스트 `pytest` **65개 전체 통과** (링크 파싱, SSRF 차단, 규칙 엔진, 업로더 고정 댓글 줄바꿈 보존, Gemini 2fps 영상 분석 및 다중 프레임 대체, FashionCLIP 4컷 인식, Serper 이미지 썸네일 보강, 2단계 비전 리랭킹)
  - 배포 앱([https://c-on-finder.streamlit.app/](https://c-on-finder.streamlit.app/)) 실제 쇼츠 실행 검증: 영상 전체 분석으로 제품과 등장 시점 추출, 원본 링크 상태 판별, 멀티 쇼핑몰 비교, 보관함 저장 및 재접속 유지 확인
- **남은 한계**
  - 텍스트, 자막, 로고가 전혀 없는 무지 의류는 동일 제품 특정이 어렵고 유사 상품 중심으로 제시됩니다.
  - 봇 차단이 강한 일부 쇼핑몰은 클라우드 서버 IP에서 상품 페이지 가격 수집이 제한될 수 있습니다 *(대표 이미지는 Serper 이미지 검색 썸네일로 보강)*.
  - 실제 사용자 집단의 탐색 시간 단축 효과는 아직 정량 실험으로 측정하지 않았습니다.
  - 현재 YouTube Shorts와 YouTube 일반 영상만 지원하며, Instagram Reels, TikTok, 개인 영상 업로드는 준비중입니다.
  - Streamlit Cloud 무료 플랜은 12시간 이상 미접속 시 절전 상태가 되어 첫 접속 때 깨어나는 데 수십 초가 걸릴 수 있습니다.

---

## 5. 개인정보, 보안 및 윤리 점검

- **수집 및 저장 정보**: 회원가입이나 로그인 없이 동작하며, 보관함과 검색 기록은 서버 DB가 아닌 사용자 브라우저(`localStorage`)에만 비공개로 저장됩니다. 사용자가 올린 이미지는 분석 요청에만 일시적으로 사용되고 서버에 저장되지 않습니다.
- **보안 대응**: 리다이렉트 추적 시 매 단계 공인 IP 여부를 검사해 SSRF(내부망 접근)를 차단하고, IP 직접 링크와 퓨니코드 도메인을 필터링합니다. 외부 판매처 이동 전에는 도메인과 전체 URL을 확인하는 팝오버를 거칩니다.
- **비밀정보 관리**: `.streamlit/secrets.toml`은 `.gitignore`에 포함해 GitHub 전체 커밋 이력에 API 키가 노출되지 않도록 점검했습니다.

---

## 6. 외부 자료 출처 및 AI 활용 고지

### 외부 자료 출처와 사용 조건

| 자료 | 출처 | 사용 조건 / 용도 |
|---|---|---|
| Marqo-FashionCLIP | https://huggingface.co/Marqo/marqo-fashionCLIP | Apache-2.0 라이선스, ONNX 이미지 임베딩 및 제로샷 의류 인식 |
| Pretendard 폰트 | https://github.com/orioncactus/pretendard | SIL OFL 1.1, 웹 UI 한글 서체 |
| YouTube Data API v3 | Google Cloud APIs | Google APIs 이용약관, 공개 영상 메타데이터 및 공개 썸네일(`i.ytimg.com`) 참조 |
| Gemini API | Google AI Studio | Google AI 이용약관, 쇼츠 영상 및 텍스트 단서 추출 |
| Serper API | https://serper.dev | Google 검색 기반 멀티 쇼핑몰 상품 페이지 조회 |
| 오픈소스 라이브러리 | `requirements.txt` (Streamlit, ONNX Runtime, Pillow, NumPy, Requests, yt-dlp) | 각 오픈소스 라이선스(Apache-2.0, MIT, BSD, Unlicense) 준수 |
| 예시 쇼츠 썸네일 및 캡처 | 공개 YouTube Shorts 채널(하오칸, 알로하 aloha, 타임리스 에딧, 예모마일, 취향대로) | YouTube 공개 썸네일 URL 참조 및 배포 앱 직접 실행 화면 캡처 |

### AI 활용 구분

- **앱 내부 AI 기능**: Gemini 멀티모달 모델(쇼츠 영상 전체 단서 추출)과 Marqo-FashionCLIP(장면 의류 인식 및 시각 유사도)
- **개발 도구 AI와 본인 판단**: 코드 초안과 테스트 작성은 생성형 AI 코딩 도구의 도움을 받았으며, 문제 정의, 결제 제외 및 선택 저장 범위 결정, 네이버 API 제약에 따른 Serper 멀티몰 검색 전환, 커머스형 단순 UI 개편, 실제 배포 환경 종단 검증은 본인이 직접 판단하고 확인했습니다.

---

## 7. 로컬 실행 및 제출 문서

```bash
git clone https://github.com/alsgyu/C-ON.git
cd C-ON
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml  # GEMINI / YOUTUBE / SERPER 키 입력
streamlit run app.py
```

- **단위 테스트**: `pip install -r requirements-dev.txt && pytest -v`
- **최종보고서 초안 (6쪽 구성)**: [docs/FINAL_REPORT.md](docs/FINAL_REPORT.md)
- **3분 시연 영상 대본 및 점검표**: [docs/REPORT_GUIDE.md](docs/REPORT_GUIDE.md)
- **배포 안내**: [docs/DEPLOY.md](docs/DEPLOY.md)
