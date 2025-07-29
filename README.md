# Alzal Blog

현대적이고 아름다운 디자인의 Flask 블로그 플랫폼입니다.

## 🚀 주요 기능

- **현대적인 UI/UX**: TailwindCSS와 Pretendard 폰트를 사용한 세련된 디자인
- **반응형 디자인**: 모든 디바이스에서 완벽하게 작동
- **사용자 인증**: 회원가입, 로그인, 프로필 관리
- **블로그 기능**: 게시글 작성, 카테고리, 태그, 댓글 시스템
- **AI 작성기**: Gemini API를 활용한 자동 블로그 글 생성
- **AI 히스토리 뷰어**: 고도화된 콘텐츠 상세보기 및 관리 기능
- **검색 기능**: 전체 텍스트 검색 지원
- **관리자 기능**: 컨텐츠 관리 및 사용자 관리
- **SEO 최적화**: 검색 엔진 최적화를 위한 메타 태그

## 🛠 기술 스택

- **Backend**: Flask 2.3.3
- **Database**: MySQL (PyMySQL)
- **ORM**: Flask-SQLAlchemy
- **Migration**: Flask-Migrate
- **AI Engine**: Google Gemini API
- **Frontend**: TailwindCSS 4, Font Awesome 6
- **Font**: Pretendard Variable
- **Template Engine**: Jinja2

## 📋 요구사항

- Python 3.8+
- MySQL 5.7+ 또는 MariaDB 10.3+

## 🔧 설치 및 실행

### 1. 저장소 클론

```bash
git clone <repository-url>
cd alzal_blog
```

### 2. 가상환경 생성 및 활성화

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Linux/Mac
python3 -m venv venv
source venv/bin/activate
```

### 3. 의존성 설치

```bash
pip install -r requirements.txt
```

### 4. 환경변수 설정

`.env.example` 파일을 `.env`로 복사하고 설정을 수정하세요:

```bash
cp .env.example .env
```

`.env` 파일 예시:
```
FLASK_APP=app.py
FLASK_ENV=development
FLASK_DEBUG=True
SECRET_KEY=your-secret-key-here

# Gemini API 설정
GEMINI_API_KEY=your-gemini-api-key-here

# AWS RDS MySQL 설정 (기본값)
DB_HOST=alzalai.ct8eam2egaqr.ap-northeast-2.rds.amazonaws.com
DB_PORT=3306
DB_NAME=alzal_blog
DB_USER=alzalai
DB_PASSWORD=Dkfwkf12!

# 로컬 MySQL 사용 시 (주석 해제 후 사용)
# DB_HOST=localhost
# DB_USER=root
# DB_PASSWORD=your-local-password
```

### 5. 데이터베이스 설정 (AWS RDS)

이 프로젝트는 AWS RDS MySQL을 사용하도록 구성되어 있습니다.

#### AWS RDS 연결 테스트:
```bash
python aws_rds_setup.py
```

#### 로컬 MySQL 사용 시:
```sql
CREATE DATABASE alzal_blog CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

그리고 `.env` 파일에서 DB 설정을 로컬로 변경하세요.

### 6. 데이터베이스 초기화

```bash
# 기본 데이터베이스 초기화
python init_db.py

# AI 작성기 초기 설정 (프롬프트 템플릿 등)
python init_ai_writer.py

# 또는 Flask 마이그레이션 사용
flask db init
flask db migrate -m "Initial migration"
flask db upgrade
```

### 7. 애플리케이션 실행

```bash
python app.py
```

또는

```bash
flask run
```

애플리케이션이 `http://localhost:5000`에서 실행됩니다.

## 🤖 AI 작성기 사용법

### 1. AI 작성기 접속
- `http://localhost:5000/blog/ai-writer`로 접속
- 로그인이 필요합니다 (테스트 계정: testuser/password123)

### 2. 블로그 글 작성 과정
1. **1단계**: 글의 뼈대 세우기
   - 포스팅 주제, 타겟 독자, 핵심 메시지, 키워드 입력
2. **2단계**: 신뢰도와 깊이 더하기
   - 병원/기업의 강점과 브랜딩 포인트 입력
3. **3단계**: 옵션 설정
   - 말투, 이미지 생성, 의료법 준수 문구 설정
4. **4단계**: 세부 설정
   - 글 길이, 참고 스타일 입력

### 3. 주요 기능
- **세션 저장/불러오기**: 작성 중인 내용을 저장하고 나중에 불러올 수 있습니다
- **자동 저장**: 입력 내용이 자동으로 저장됩니다
- **실시간 진행 상태**: AI 생성 과정을 실시간으로 확인할 수 있습니다
- **히스토리 관리**: 생성된 모든 콘텐츠를 히스토리에서 관리할 수 있습니다
- **콘텐츠 재생성**: 만족스럽지 않은 결과는 재생성할 수 있습니다

### 4. Gemini API 설정
```bash
# Google AI Studio에서 API 키 발급
# https://aistudio.google.com/app/apikey

# 환경변수 설정
export GEMINI_API_KEY=your-api-key-here

# 또는 .env 파일에 추가
GEMINI_API_KEY=your-api-key-here
```

**참고**: 새로운 `google-genai` 패키지를 사용합니다. 이전 `google-generativeai` 패키지와는 다른 API 방식입니다.

## 📁 프로젝트 구조

```
alzal_blog/
├── app/
│   ├── __init__.py          # Flask 애플리케이션 팩토리
│   ├── models.py            # 데이터베이스 모델 (AI 작성기 모델 포함)
│   ├── main/                # 메인 블루프린트
│   │   ├── __init__.py
│   │   └── routes.py
│   ├── auth/                # 인증 블루프린트
│   │   ├── __init__.py
│   │   └── routes.py
│   ├── blog/                # 블로그 블루프린트
│   │   ├── __init__.py
│   │   ├── routes.py
│   │   └── ai_writer.py    # AI 작성기 라우트
│   ├── utils/               # 유틸리티 모듈
│   │   ├── __init__.py
│   │   └── ai_generator.py # AI 콘텐츠 생성 로직
│   ├── static/              # 정적 파일
│   │   └── js/
│   │       └── ai_writer.js # AI 작성기 프론트엔드
│   └── templates/           # Jinja2 템플릿
│       ├── base.html
│       ├── main/
│       ├── auth/
│       └── blog/
│           ├── index.html
│           ├── ai_writer.html      # AI 작성기 메인
│           └── ai_writer_history.html # AI 작성 히스토리 (고도화된 뷰어)
├── migrations/              # 데이터베이스 마이그레이션
├── config.py               # 설정 파일
├── app.py                  # 애플리케이션 엔트리 포인트
├── init_ai_writer.py       # AI 작성기 초기 설정
├── requirements.txt        # Python 의존성
└── README.md              # 프로젝트 문서
```

## 🎨 디자인 특징

- **그라디언트 배경**: 아름다운 보라색-분홍색 그라디언트
- **글래스모피즘**: 투명 효과를 활용한 현대적인 네비게이션
- **카드 호버 효과**: 부드러운 애니메이션과 그림자 효과
- **반응형 그리드**: 모든 화면 크기에 맞는 레이아웃
- **타이포그래피**: Pretendard 폰트로 한글 가독성 최적화

## 🔐 보안 기능

- 비밀번호 해싱 (Werkzeug)
- CSRF 보호
- SQL 인젝션 방지 (SQLAlchemy ORM)
- XSS 방지 (Jinja2 자동 이스케이핑)

## 📱 반응형 지원

- 모바일 우선 설계
- 태블릿 및 데스크톱 최적화
- 모바일 메뉴 및 사용자 인터페이스

## 🚀 배포

### 환경변수 설정

운영환경에서는 다음 환경변수를 설정하세요:

```bash
export FLASK_CONFIG=production
export SECRET_KEY=your-production-secret-key
export DATABASE_URL=mysql+pymysql://user:password@host:port/database
```

### 데이터베이스 초기화

```bash
flask deploy
```

## 🤝 기여하기

1. Fork the Project
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`)
3. Commit your Changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the Branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## 📄 라이센스

이 프로젝트는 MIT 라이센스 하에 배포됩니다. 자세한 내용은 `LICENSE` 파일을 참조하세요.

## 📞 지원

프로젝트에 대한 질문이나 지원이 필요하시면 이슈를 생성해주세요.

## 🆕 최근 업데이트

### AI 히스토리 뷰어 고도화 (2024-12-28)

AI Writer 히스토리 페이지의 상세보기 뷰어를 완전히 재설계하여 사용자 경험을 대폭 개선했습니다.

#### 🎨 새로운 디자인 특징
- **탭 기반 인터페이스**: 콘텐츠, 제목 후보, 이미지, 정보를 깔끔하게 분리
- **현대적인 모달**: 백드롭 블러, 슬라이드 업 애니메이션, 그라디언트 헤더
- **반응형 이미지 그리드**: 생성된 이미지들의 아름다운 카드 레이아웃
- **정보 카드**: 생성 설정과 메타데이터를 구조화된 형태로 표시

#### ⚡ 향상된 기능
- **키보드 단축키**: ESC(닫기), Ctrl+Shift+C(복사), Ctrl+S(다운로드), Ctrl+E(편집), Ctrl+R(재생성), 1-4(탭 전환)
- **개별 이미지 관리**: 각 이미지별 다운로드 및 URL 복사 기능
- **제목 후보 선택**: 생성된 제목 후보들 중 선택 및 변경 가능
- **향상된 다운로드**: 완전한 HTML 형식으로 스타일링된 문서 내보내기
- **편집 모드**: 클릭 한 번으로 AI Writer에서 콘텐츠 편집 가능

#### 🔧 사용성 개선
- **시각적 피드백**: 버튼 애니메이션, 성공 메시지, 진행 상태 표시
- **접근성**: 키보드 네비게이션, 툴팁, 명확한 시각적 계층구조
- **반응형**: 모든 화면 크기에서 최적화된 레이아웃
- **성능**: 이미지 지연 로딩, 효율적인 이벤트 핸들링

이제 사용자들이 생성된 AI 콘텐츠를 더욱 효과적으로 관리하고 활용할 수 있습니다.

---

**Made with ❤️ using Flask & TailwindCSS** 