"""패션·뷰티 도메인 사전.

규칙 기반 추출(키 없이도 동작하는 대체 경로)과 후보 점수 계산(카테고리·색상·브랜드
일치 판정)에 함께 쓰인다. 사전은 '정답 목록'이 아니라 '검증 가능한 단서'를 찾기 위한
최소한의 기준표다.
"""

from __future__ import annotations

import re

from .textutil import contains_term, squash

# 대표 카테고리 → (분류, 동의어 목록)
CATEGORIES: dict[str, tuple[str, list[str]]] = {
    # 아우터·상의
    "가디건": ("패션", ["가디건", "카디건", "cardigan"]),
    "니트": ("패션", ["니트", "스웨터", "풀오버", "knit", "sweater"]),
    "블루종": ("패션", ["블루종", "blouson"]),
    "블레이저": ("패션", ["블레이저", "블레이져", "blazer"]),
    "자켓": ("패션", ["자켓", "재킷", "jacket"]),
    "코트": ("패션", ["코트", "coat"]),
    "패딩": ("패션", ["패딩", "푸퍼", "다운자켓", "padding", "puffer"]),
    "점퍼": ("패션", ["점퍼", "바람막이", "윈드브레이커", "jumper", "windbreaker"]),
    "후드티": ("패션", ["후드티", "후디", "후드집업", "hoodie"]),
    "맨투맨": ("패션", ["맨투맨", "스웻셔츠", "sweatshirt"]),
    "셔츠": ("패션", ["셔츠", "남방", "shirt"]),
    "블라우스": ("패션", ["블라우스", "blouse"]),
    "티셔츠": ("패션", ["티셔츠", "반팔티", "긴팔티", "t shirt", "tee"]),
    "조끼": ("패션", ["조끼", "패딩조끼", "니트조끼", "vest"]),
    "원피스": ("패션", ["원피스", "드레스", "dress"]),
    "스커트": ("패션", ["스커트", "치마", "skirt"]),
    "슬랙스": ("패션", ["슬랙스", "slacks"]),
    "청바지": ("패션", ["청바지", "데님팬츠", "jeans", "denim"]),
    "팬츠": ("패션", ["팬츠", "바지", "pants", "trousers"]),
    "카고팬츠": ("패션", ["카고팬츠", "카고 팬츠", "cargo pants"]),
    "반바지": ("패션", ["반바지", "숏팬츠", "하프팬츠", "버뮤다팬츠"]),
    "레깅스": ("패션", ["레깅스", "leggings"]),
    "트레이닝복": ("패션", ["트레이닝", "조거팬츠", "트랙팬츠", "track pants"]),
    # 신발·잡화
    "스니커즈": ("패션", ["스니커즈", "운동화", "sneakers"]),
    "로퍼": ("패션", ["로퍼", "loafer"]),
    "부츠": ("패션", ["부츠", "첼시부츠", "워커", "boots"]),
    "구두": ("패션", ["구두", "펌프스", "힐", "heels"]),
    "샌들": ("패션", ["샌들", "슬리퍼", "뮬", "sandal"]),
    "가방": ("패션", ["가방", "토트백", "숄더백", "크로스백", "백팩", "에코백", "호보백", "bag"]),
    "지갑": ("패션", ["지갑", "카드지갑", "wallet"]),
    "모자": ("패션", ["모자", "볼캡", "비니", "버킷햇", "beanie", "cap"]),
    "안경": ("패션", ["안경", "안경테", "선글라스", "glasses", "sunglasses"]),
    "목걸이": ("패션", ["목걸이", "necklace"]),
    "귀걸이": ("패션", ["귀걸이", "이어링", "earring"]),
    "반지": ("패션", ["반지", "ring"]),
    "팔찌": ("패션", ["팔찌", "bracelet"]),
    "시계": ("패션", ["시계", "watch"]),
    "벨트": ("패션", ["벨트", "belt"]),
    "넥타이": ("패션", ["넥타이", "necktie"]),
    "머플러": ("패션", ["머플러", "목도리", "스카프", "muffler", "scarf"]),
    "양말": ("패션", ["양말", "삭스", "socks"]),
    # 뷰티
    "립스틱": ("뷰티", ["립스틱", "lipstick"]),
    "립틴트": ("뷰티", ["립틴트", "틴트", "tint"]),
    "립글로스": ("뷰티", ["립글로스", "글로스", "gloss"]),
    "립밤": ("뷰티", ["립밤", "lip balm"]),
    "쿠션": ("뷰티", ["쿠션팩트", "쿠션", "cushion"]),
    "파운데이션": ("뷰티", ["파운데이션", "foundation"]),
    "컨실러": ("뷰티", ["컨실러", "concealer"]),
    "블러셔": ("뷰티", ["블러셔", "블러쉬", "치크", "blush"]),
    "아이섀도우": ("뷰티", ["아이섀도우", "섀도우", "새도우", "아이팔레트", "eyeshadow"]),
    "아이라이너": ("뷰티", ["아이라이너", "라이너", "eyeliner"]),
    "마스카라": ("뷰티", ["마스카라", "mascara"]),
    "선크림": ("뷰티", ["선크림", "선스틱", "선세럼", "자외선차단", "sunscreen"]),
    "토너": ("뷰티", ["토너", "toner"]),
    "세럼": ("뷰티", ["세럼", "에센스", "앰플", "serum", "essence", "ampoule"]),
    "크림": ("뷰티", ["수분크림", "보습크림", "크림", "cream"]),
    "클렌저": ("뷰티", ["클렌저", "클렌징", "폼클렌징", "cleanser"]),
    "마스크팩": ("뷰티", ["마스크팩", "시트마스크", "sheet mask"]),
    "향수": ("뷰티", ["향수", "퍼퓸", "오드퍼퓸", "perfume"]),
    "헤어케어": ("뷰티", ["샴푸", "헤어오일", "트리트먼트", "헤어에센스"]),
    "네일": ("뷰티", ["네일", "매니큐어", "nail"]),
}

# 대표 색상 → (동의어, 대표 RGB)
COLORS: dict[str, tuple[list[str], tuple[int, int, int]]] = {
    "블랙": (["블랙", "검정", "검은색", "black"], (25, 25, 25)),
    "화이트": (["화이트", "흰색", "하얀", "오프화이트", "white"], (245, 245, 245)),
    "아이보리": (["아이보리", "크림색", "에크루", "ivory"], (238, 232, 213)),
    "베이지": (["베이지", "오트밀", "샌드", "beige"], (214, 196, 163)),
    "카멜": (["카멜", "camel"], (190, 140, 85)),
    "브라운": (["브라운", "갈색", "모카", "초코", "brown"], (110, 72, 45)),
    "그레이": (["그레이", "회색", "멜란지", "grey", "gray"], (140, 140, 140)),
    "차콜": (["차콜", "charcoal"], (60, 62, 66)),
    "네이비": (["네이비", "남색", "navy"], (30, 40, 78)),
    "블루": (["블루", "파란", "파랑", "딥블루", "blue"], (45, 95, 190)),
    "스카이블루": (["스카이블루", "하늘색", "소라색", "sky blue"], (150, 195, 230)),
    "민트": (["민트", "mint"], (160, 220, 200)),
    "그린": (["그린", "초록", "녹색", "green"], (45, 130, 70)),
    "카키": (["카키", "올리브", "khaki", "olive"], (110, 108, 62)),
    "옐로우": (["옐로우", "노랑", "노란", "yellow"], (240, 210, 70)),
    "오렌지": (["오렌지", "주황", "orange"], (235, 125, 45)),
    "레드": (["레드", "빨강", "빨간", "red"], (195, 35, 45)),
    "버건디": (["버건디", "와인색", "burgundy"], (110, 25, 45)),
    "핑크": (["핑크", "분홍", "로즈", "pink", "rose"], (235, 150, 175)),
    "코랄": (["코랄", "피치", "coral", "peach"], (245, 130, 110)),
    "퍼플": (["퍼플", "보라", "바이올렛", "purple"], (125, 70, 160)),
    "라벤더": (["라벤더", "라일락", "lavender"], (190, 170, 220)),
    "실버": (["실버", "은색", "silver"], (190, 190, 195)),
    "골드": (["골드", "금색", "gold"], (200, 165, 80)),
}

# 대표 브랜드 → 별칭. LLM 이 찾아낸 브랜드는 사전에 없어도 그대로 사용된다.
BRANDS: dict[str, list[str]] = {
    "무신사 스탠다드": ["무신사 스탠다드", "무신사스탠다드", "무탠다드", "musinsa standard"],
    "유니클로": ["유니클로", "uniqlo"],
    "자라": ["자라", "zara"],
    "H&M": ["h&m", "에이치앤엠"],
    "탑텐": ["탑텐", "topten"],
    "스파오": ["스파오", "spao"],
    "에잇세컨즈": ["에잇세컨즈", "8seconds"],
    "커버낫": ["커버낫", "covernat"],
    "마뗑킴": ["마뗑킴", "matin kim"],
    "디스이즈네버댓": ["디스이즈네버댓", "thisisneverthat"],
    "마르디 메크르디": ["마르디 메크르디", "마르디메크르디", "mardi mercredi"],
    "아더에러": ["아더에러", "ader error"],
    "앤더슨벨": ["앤더슨벨", "andersson bell"],
    "로라로라": ["로라로라", "rolarola"],
    "드파운드": ["드파운드", "depound"],
    "던스트": ["던스트", "dunst"],
    "인사일런스": ["인사일런스", "insilence"],
    "하오칸": ["하오칸", "haokan"],
    "나이키": ["나이키", "nike"],
    "아디다스": ["아디다스", "adidas"],
    "뉴발란스": ["뉴발란스", "new balance"],
    "컨버스": ["컨버스", "converse"],
    "반스": ["반스", "vans"],
    "살로몬": ["살로몬", "salomon"],
    "아식스": ["아식스", "asics"],
    "노스페이스": ["노스페이스", "the north face", "north face"],
    "폴로 랄프로렌": ["폴로 랄프로렌", "랄프로렌", "ralph lauren"],
    "젠틀몬스터": ["젠틀몬스터", "gentle monster"],
    "르메르": ["르메르", "lemaire"],
    "메종키츠네": ["메종키츠네", "maison kitsune"],
    "스투시": ["스투시", "stussy"],
    "칼하트": ["칼하트", "carhartt"],
    "파타고니아": ["파타고니아", "patagonia"],
    "MLB": ["mlb"],
    "캉골": ["캉골", "kangol"],
    "닥터마틴": ["닥터마틴", "dr martens"],
    "구찌": ["구찌", "gucci"],
    "프라다": ["프라다", "prada"],
    "미우미우": ["미우미우", "miu miu"],
    "셀린느": ["셀린느", "celine"],
    "루이비통": ["루이비통", "louis vuitton"],
    "롬앤": ["롬앤", "rom&nd", "romand"],
    "클리오": ["클리오", "clio"],
    "페리페라": ["페리페라", "peripera"],
    "3CE": ["3ce"],
    "에뛰드": ["에뛰드", "etude"],
    "이니스프리": ["이니스프리", "innisfree"],
    "라네즈": ["라네즈", "laneige"],
    "헤라": ["헤라", "hera"],
    "에스쁘아": ["에스쁘아", "espoir"],
    "어뮤즈": ["어뮤즈", "amuse"],
    "힌스": ["힌스", "hince"],
    "데이지크": ["데이지크", "dasique"],
    "웨이크메이크": ["웨이크메이크", "wakemake"],
    "정샘물": ["정샘물", "jungsaemmool"],
    "토니모리": ["토니모리", "tonymoly"],
    "에스트라": ["에스트라", "aestura"],
    "라운드랩": ["라운드랩", "round lab"],
    "아누아": ["아누아", "anua"],
    "토리든": ["토리든", "torriden"],
    "메디힐": ["메디힐", "mediheal"],
    "설화수": ["설화수", "sulwhasoo"],
    "나스": ["나스", "nars"],
    "디올": ["디올", "dior"],
    "샤넬": ["샤넬", "chanel"],
    "입생로랑": ["입생로랑", "ysl"],
    "에스티로더": ["에스티로더", "estee lauder"],
    "조말론": ["조말론", "jo malone"],
    "탬버린즈": ["탬버린즈", "tamburins"],
    "논픽션": ["논픽션", "nonfiction"],
}

# 핏·소재·디테일 단서
FEATURES: list[str] = [
    "브이넥", "라운드넥", "터틀넥", "하이넥", "카라", "오버핏", "세미오버", "레귤러핏", "슬림핏",
    "크롭", "롱", "숏", "와이드", "부츠컷", "스트레이트", "테이퍼드", "하이웨스트", "밴딩",
    "울", "캐시미어", "앙고라", "모헤어", "린넨", "코튼", "가죽", "레더", "스웨이드", "데님",
    "골지", "케이블", "꽈배기", "트위드", "코듀로이", "플리스", "퀼팅", "니트", "시스루",
    "스트라이프", "체크", "도트", "플라워", "무지", "로고", "자수",
    "매트", "글로우", "촉촉", "벨벳", "세미매트", "쿨톤", "웜톤",
]

# 제품 정보를 묻는 댓글 패턴 (제안서의 '관찰된 사실': 질문 댓글이 빈번함)
ASK_PATTERNS: list[str] = [
    "제품명", "제품 정보", "정보 알려", "어디 제품", "어디꺼", "어디 꺼", "어디서 사", "브랜드",
    "뭔가요", "뭐예요", "뭐에요", "무엇인가요", "알려주", "링크", "착장", "정보좀", "정보 좀", "궁금",
]

# 줄임말·은어 (검색어에서 제거할 감탄형 표현)
SLANG_STOPWORDS: list[str] = [
    "꾸안꾸", "존예", "존예템", "핵인싸", "갓성비", "가성비", "인생템", "찐템", "꿀템", "국룰",
    "ootd", "데일리룩", "데일리", "코디", "추천", "fyp", "shorts", "daily", "dailylook", "패션",
    "남자코디", "여자코디", "남자패션", "여자패션", "하울", "언박싱", "리뷰",
]


# 성별 단서 (패션 검색어 앞에 '남성'/'여성'을 붙이는 데 사용)
GENDER_WORDS: dict[str, list[str]] = {
    "남성": ["남자", "남성", "남친", "맨즈", "mens", "menswear"],
    "여성": ["여자", "여성", "여친", "우먼", "womens", "womenswear"],
}

# 영상에서 언급된 쇼핑몰 → 바로가기 순서를 앞으로
MALL_WORDS: dict[str, list[str]] = {
    "무신사": ["무신사", "musinsa"],
    "29CM": ["29cm"],
    "W컨셉": ["w컨셉", "더블유컨셉", "wconcept"],
    "에이블리": ["에이블리", "ably"],
    "지그재그": ["지그재그", "zigzag"],
    "KREAM": ["kream"],
    "올리브영": ["올리브영", "oliveyoung"],
    "쿠팡": ["쿠팡", "coupang"],
    "네이버쇼핑": ["스마트스토어", "smartstore", "네이버쇼핑"],
}

# '제품은 프로필 링크에 있어요' 류의 안내 (링크가 영상 밖에 있음)
PROFILE_LINK_PATTERNS = ["프로필링크", "프로필 링크", "프로필에 링크", "프로필 확인", "링크트리", "linktr", "인포크", "litt.ly"]


def find_gender(text: str) -> str | None:
    t = squash(text)
    score = {g: sum(t.count(squash(w)) for w in words) for g, words in GENDER_WORDS.items()}
    if score["남성"] > score["여성"]:
        return "남성"
    if score["여성"] > score["남성"]:
        return "여성"
    return None


def _mentions(text: str, squashed: str, word: str) -> bool:
    if word.isascii():  # 영문 별칭은 단어 경계로 ('probably' 안의 'ably' 제외)
        return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z])", text.lower()) is not None
    return squash(word) in squashed


def find_malls(text: str) -> list[str]:
    t = squash(text)
    return [m for m, words in MALL_WORDS.items() if any(_mentions(text, t, w) for w in words)]


def has_profile_link_hint(text: str) -> bool:
    t = squash(text)
    return any(squash(p) in t for p in PROFILE_LINK_PATTERNS)


def find_categories(text: str) -> list[str]:
    found: list[str] = []
    for canon, (_, syns) in CATEGORIES.items():
        if any(contains_term(text, s) for s in syns):
            found.append(canon)
    # '크림'이 '수분크림'처럼 더 구체적인 단서와 겹치면 하나로 본다
    return found


def category_group(category: str) -> str | None:
    for canon, (group, syns) in CATEGORIES.items():
        if category == canon or any(contains_term(category, s) for s in syns):
            return group
    return None


def category_synonyms(category: str) -> list[str]:
    for canon, (_, syns) in CATEGORIES.items():
        if category == canon or any(contains_term(category, s) for s in syns):
            return [canon, *syns]
    return [category] if category else []


def find_colors(text: str) -> list[str]:
    return [canon for canon, (syns, _) in COLORS.items() if any(contains_term(text, s) for s in syns)]


def color_synonyms(color: str) -> list[str]:
    for canon, (syns, _) in COLORS.items():
        if color == canon or any(contains_term(color, s) for s in syns):
            return [canon, *syns]
    return [color] if color else []


def canonical_color(color: str) -> str | None:
    for canon, (syns, _) in COLORS.items():
        if color == canon or any(contains_term(color, s) for s in syns):
            return canon
    return None


def find_brands(text: str) -> list[str]:
    return [canon for canon, aliases in BRANDS.items() if any(contains_term(text, a) for a in aliases)]


def brand_aliases(brand: str) -> list[str]:
    for canon, aliases in BRANDS.items():
        if brand == canon or any(contains_term(brand, a) for a in aliases):
            return [canon, *aliases]
    return [brand] if brand else []


def find_features(text: str) -> list[str]:
    return [f for f in FEATURES if contains_term(text, f)]


def is_question(text: str) -> bool:
    t = (text or "").replace(" ", "")
    return any(p.replace(" ", "") in t for p in ASK_PATTERNS) and ("?" in text or "요" in text or "주세요" in text)
