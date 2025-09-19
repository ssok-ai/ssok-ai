# Alzal Blog

## 이메일 인증 기능 추가

회원가입 시 입력한 이메일로 인증 링크가 발송되며, 인증을 완료하기 전까지는 로그인이 제한됩니다.

- 인증 링크: `/auth/verify-email/<token>`
- 회원가입 완료 후 플래시 메시지로 메일 발송 안내가 표시됩니다.
- 로그인 시 인증되지 않은 계정은 "이메일 인증이 필요" 안내와 함께 차단됩니다.

### 환경변수(.env) 설정

다음 값을 `.env`에 추가/수정해 주세요. Gmail을 사용하는 경우 앱 비밀번호를 사용해야 합니다.

```
# SMTP 설정
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_smtp_username@gmail.com
SMTP_PASSWORD=your_app_password_or_smtp_password
SENDER_EMAIL=noreply@your-domain.com

# (선택) 외부 링크 스킴 고정: 배포 환경에서 https 권장
PREFERRED_URL_SCHEME=https

# (선택) 쿠키 도메인 통합이 필요한 경우 설정
# BASE_DOMAIN=your-domain.com
```

### 마이그레이션 적용

모델 변경 사항(`users.is_email_verified` 추가, `email_verification_tokens` 테이블 생성)이 포함되어 있으므로 마이그레이션을 적용해야 합니다.
PowerShell 사용 시 다음 순서로 실행하세요.

```
$env:FLASK_APP="app.py"
flask db upgrade
```

적용 내용:
- `users.is_email_verified` 컬럼 추가 및 인덱스 생성
- 기존 비밀번호가 있는 레거시 사용자 `is_email_verified=1`로 백필(잠금 방지)
- `email_verification_tokens` 테이블 생성(토큰/만료 관리)

### 동작 요약

1) 회원가입 성공 → 인증 토큰 생성(24시간 유효) → 인증 메일 발송
2) 사용자가 메일의 링크 클릭 → 인증 처리 완료 → 로그인 가능
3) 관리자 승인이 필요한 계정은 이메일 인증 완료 후에도 승인 대기 상태면 로그인 제한 메시지 표출

현대적이고 아름다운 디자인의 Flask 블로그 플랫폼입니다.

## 🚀 주요 기능

- **현대적인 UI/UX**: TailwindCSS와 Pretendard 폰트를 사용한 세련된 디자인
- **반응형 디자인**: 모든 디바이스에서 완벽하게 작동
- **전문적인 디자인 시스템**: #ff5106 메인 오렌지 브랜드 컬러 기반의 완전히 일관된 색상 팔레트와 타이포그래피를 갖춘 기업급 UI/UX
- **고급 랜딩페이지**: 시각적 임팩트가 강화된 마케팅 중심 메인 페이지
- **사용자 인증**: 회원가입, 로그인, 프로필 관리
  - 비밀번호 변경: `POST /auth/profile/change-password` (프로필 편집 화면에서 변경 가능)
- **초대 코드 시스템**: "SSOKAI_SUCCESS_JOIN_1205987" 하드코딩된 초대 코드로 즉시 가입 가능
- **병원 원장 승인 시스템**: 초대 코드 없이 명함 업로드 후 관리자 승인을 통한 가입
- **블로그 기능**: 게시글 작성, 카테고리, 태그, 댓글 시스템
- **AI 작성기**: Gemini API를 활용한 자동 블로그 글 생성 (마크다운 지원)
- **AI 히스토리 뷰어**: 고도화된 콘텐츠 상세보기 및 관리 기능 (마크다운 렌더링)
- **이미지별 GIF 생성**: 생성된 이미지를 개별적으로 Google Veo API를 통해 GIF로 변환 (2 크레딧 소모)
  - 동시 여러 요청 시에도 `ai_generated_contents.images`에 빠짐없이 병합 저장되도록 트랜잭션 잠금/재조회 병합 처리 적용
- **이미지 재생성**: 생성된 이미지를 개별적으로 재생성하여 교체
- **유튜브 링크 자동 입력(1단계)**: `/blog/ai-writer`에서 유튜브 URL을 넣으면 1단계(주제/타겟/핵심메시지/키워드)를 자동 채움
- **블로그 링크 자동 입력(1단계)**: 네이버 블로그 URL만으로도 1단계를 자동 채움. `blog.naver.com/...`, `m.blog.naver.com/...` 모두 입력 가능하며, 내부적으로 모바일 형식(`https://m.blog.naver.com/<user>/<postId>`)으로 정규화 후 크롤링하여 초안을 생성
- **유튜브 → GIF(4단계 선택)**: 유튜브 링크와 시작 시각(예: 00:05 또는 00:00:05)을 선택하면 해당 5초 구간을 720p로 변환해 GIF 생성 후 본문 맨 위에 자동 삽입. 시작 시각을 여러 개 선택할 수 있으며, 입력한 순서대로 여러 개의 GIF가 생성·삽입됩니다.
  - 숫자 선택기(HH:MM:SS)로 쉽게 시간 입력 가능
  - 유튜브 미리보기(내장 플레이어) 제공, "현재 시각 추가" 버튼으로 재생 중 시점을 바로 추가
  - **영상 길이 자동 검증**: 유튜브 영상이 로드되면 영상 길이를 자동으로 가져와 UI에 표시하고, 사용자가 입력한 시간이 영상 길이를 초과하는 경우 실시간으로 경고 표시 및 자동 조정
- **유튜브 → GIF 병렬 처리**: 본문/이미지 생성과 동시에 별도 스레드에서 GIF를 추출해 완료 즉시 본문 상단에 삽입되므로 전체 생성 시간이 단축됩니다.
- **GIF URL 보관**: 생성된 GIF의 정적 URL도 `AIGeneratedContent.images` 배열에 정적 이미지들과 함께 병합 저장되어, 히스토리/관리 화면에서 함께 조회할 수 있습니다.
- **이미지 생성 병렬 처리(최대 10개)**: 이미지 프롬프트를 기반으로 최대 10개의 이미지를 동시 요청으로 생성하여 속도를 크게 개선합니다.
- **전문분야 선택(0단계)**: 스크롤 없이 사용할 수 있는 검색형 멀티 셀렉트(최대 3개). 의학과/치과/한방/특수분야를 빠르게 검색·선택하여 템플릿 저장 및 생성 요청에 함께 포함됩니다.
- **정기결제 시스템**: 포트원 V2 + 토스페이먼츠 정기결제 (빌링키 기반 구독, 플랜 업그레이드 지원)
- **크레딧 시스템**: 회원별 크레딧 잔액/거래내역 관리, 회원가입 기본 크레딧 지급, 관리자 크레딧 지급 기능
  - 블로그 AI 생성/재생성 시 1 크레딧 차감, GIF 생성 시 2 크레딧 차감, 이미지 재생성 시 0.1 크레딧 차감
  - 네비게이션/AI 작성기 화면에서 실시간 잔여 크레딧 표시
- **검색 기능**: 전체 텍스트 검색 지원
- **관리자 기능**: 컨텐츠 관리 및 사용자 관리, 병원 원장 승인 관리 (명함 확인 및 승인/거부)
  - **고도화된 결제/구독 관리자 대시보드**: Chart.js 기반 인터랙티브 차트와 고급 통계 분석
    - 주요 지표: MRR/ARR, 고객 생애 가치(CLV), 이탈률, ARPU, 전환율
    - 구독 상태별 분포 도넛 차트, 플랜별 매출 비중 파이 차트
    - 월별 성장 트렌드 라인 차트 (신규/취소/순증가, 매출 토글 가능)
    - 코호트 분석 차트 (월별 신규 가입자 및 유지율 추이)
    - 실시간 업데이트 및 5분마다 자동 새로고침
    - 플랜별 상세 현황 테이블 (활성화율, 매출 비중, 평균 금액 등)
- **SEO 최적화**: 검색 엔진 최적화를 위한 메타 태그

## 🛠 기술 스택

- **Backend**: Flask 2.3.3
- **Database**: MySQL (PyMySQL)
- **ORM**: Flask-SQLAlchemy
- **Migration**: Flask-Migrate
- **AI Engine**: Google Gemini API
- **Payment**: 포트원 V2 + 토스페이먼츠
- **Credits**: 사용자 크레딧(잔액/거래내역) + 전역 설정(가입 기본 크레딧)
- **Markdown**: Python-Markdown 3.5.1, Bleach, Pygments
- **Frontend**: TailwindCSS 4, Font Awesome 6, 포트원 V2 SDK, Chart.js 4.4.0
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

# 포트원 결제 설정
PORTONE_STORE_ID=store-4ff4af41-85e3-4559-8eb8-0d08a2c6ceec
PORTONE_API_SECRET=HANRJfja3s99wdqfE57TZ2pPGk20GYyrVX23RPMwKNHtwdjV8w4V8qJGuK4ldraXzpw3ETZHyBXuPU6N
PORTONE_CHANNEL_KEY=channel-key-542cf125-ad9e-48f7-a58e-3af57f66c891

# AWS RDS MySQL 설정 (기본값)
DB_HOST=alzalai.ct8eam2egaqr.ap-northeast-2.rds.amazonaws.com
DB_PORT=3306
DB_NAME=alzal_blog
DB_USER=alzalai
DB_PASSWORD=Dkfwkf12!

# 도메인/리다이렉트 설정 (운영 권장)
# 예) BASE_DOMAIN=ssokai.kr, FORCE_WWW_REDIRECT=true → ssokai.kr 로 접속 시 www.ssokai.kr 로 301 이동
BASE_DOMAIN=ssokai.kr
FORCE_WWW_REDIRECT=true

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

# 결제 시스템 초기 설정 (빌링, 구독 테이블 생성)
python init_payments.py

# 또는 Flask 마이그레이션 사용
flask db init
flask db migrate -m "Initial migration"
flask db upgrade
 
# 크레딧 시스템 추가 후 마이그레이션 (기존 DB 사용 시)
flask db migrate -m "Add user.credits, credit_transactions, system_settings"
flask db upgrade
```

### 7. 애플리케이션 실행

```bash
python app.py  # 리로드 비활성화 상태로 실행됨
```

또는

```bash
# 개발 중에도 자동 리로드/템플릿 자동갱신이 비활성화되도록 구성되어 있습니다.
flask run --no-reload
```

애플리케이션이 `http://localhost:5000`에서 실행됩니다.

#### 리로드 관련 동작
- 코드/파일 구조/템플릿 변경 시 자동 리로드가 발생하지 않도록 전역으로 설정되었습니다.
- 관련 설정: `config.py`의 `TEMPLATES_AUTO_RELOAD=False`, `app/__init__.py`의 `app.jinja_env.auto_reload=False`, `app.run(..., use_reloader=False)`, `run_aws.py`의 운영모드 실행.

### 8. 유튜브 링크 자동 입력 사용법

- 경로: `http://localhost:5000/blog/ai-writer`
- 상단의 "유튜브 링크로 1단계 자동 입력" 영역에 유튜브 URL을 입력 후 자동 입력 버튼 클릭
- 내부적으로 `/blog/ai-writer/api/autofill-from-youtube` API가 RapidAPI `youtube-data16`로 제목/채널 등 메타를 조회해 초안을 생성합니다.
- 환경변수 `RAPIDAPI_KEY`가 설정되어 있으면 사용됩니다. 없을 때도 제한적으로 동작하지만, 키 설정을 권장합니다.

### 8-1. 블로그 링크 자동 입력(네이버) 사용법

- 경로: `http://localhost:5000/blog/ai-writer`
- 1단계에 "블로그 링크로 자동 입력" 입력창에 네이버 블로그 URL을 입력 후 확인 버튼 클릭
- 지원 입력 예시(모두 동일하게 정규화되어 처리됩니다):
  - `https://blog.naver.com/yjno12015/223880803442`
  - `blog.naver.com/yjno12015/223880803442`
  - `https://m.blog.naver.com/yjno12015/223880803442`
  - `https://blog.naver.com/PostView.naver?blogId=yjno12015&logNo=223880803442`
- 정규화 결과: 항상 `https://m.blog.naver.com/yjno12015/223880803442` 형식으로 표시됩니다.
- 내부 동작: Jina Reader API(`https://r.jina.ai/`)로 본문을 추출 → Gemini로 요약하여 `topic/target_audience/key_message/keywords` 자동 완성
- 필요 환경변수: `.env`에 아래를 추가하세요
```
JINA_READER_API_KEY=jina_xxx_your_api_key
```

### 9. FFmpeg 설치(유튜브 → GIF 기능용)
- Windows: `winget install Gyan.FFmpeg` 또는 `https://www.gyan.dev/ffmpeg/builds/` 에서 ffmpeg 다운로드 후 PATH 등록
- macOS: `brew install ffmpeg`
- Linux: 배포판 패키지 관리자 사용 (예: Ubuntu `sudo apt-get install -y ffmpeg`)

#### 환경변수(.env) 추가
```
# RapidAPI - YouTube 720p 영상 다운로드 API 키
RAPIDAPI_KEY_VIDEO_DOWN=your-rapidapi-key
```

#### 유튜브 → GIF 문제 해결 팁 (Windows)
- 반드시 `moviepy`, `imageio-ffmpeg`, `Pillow`가 설치되어 있어야 합니다. `pip install -r requirements.txt`로 설치하세요.
- 시스템에 FFmpeg가 설치되어 있지 않아도 `imageio-ffmpeg`가 내장 바이너리를 사용하도록 코드에서 자동 설정하지만, PATH에 FFmpeg를 추가해두면 더 안정적입니다.
- 방화벽/프록시로 인해 유튜브 원본 영상 다운로드가 차단되면 GIF 생성이 실패합니다. 이 경우 네트워크 정책을 확인하거나 다른 네트워크에서 시도하세요.
- `.env`에 `RAPIDAPI_KEY_VIDEO_DOWN`이 누락되면 720p URL을 얻지 못해 기능이 동작하지 않습니다.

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
- **세션 저장/불러오기**: 작성 중인 내용을 수동으로 저장하고 나중에 불러올 수 있습니다
- **마크다운 지원**: 생성된 블로그 글은 마크다운 형식으로 작성되며 자동으로 HTML로 렌더링됩니다
- **실시간 진행 상태**: AI 생성 과정을 실시간으로 확인할 수 있습니다
- **히스토리 관리**: 생성된 모든 콘텐츠를 히스토리에서 관리할 수 있습니다
- **콘텐츠 재생성**: 만족스럽지 않은 결과는 재생성할 수 있습니다
 - **HTML 다운로드 시 도메인 프리픽스 자동 추가**: 다운로드되는 HTML 내 `img`, `source`, `video`의 상대 경로(`/static/...` 등)에 `https://ssokai.kr`가 자동으로 붙습니다.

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

## 💳 정기결제 시스템

### 1. 포트원 V2 + 토스페이먼츠 정기결제

- **빌링키 기반 정기결제**: 카드 정보를 안전하게 저장하고 매월 자동 결제
- **2가지 플랜**: 원고만 플랜 vs 프리미엄 플랜 (30/60/90건 옵션)
- **실시간 결제 처리**: 결제 성공/실패 즉시 반영
- **구독 관리**: 구독 취소, 변경, 이력 조회 기능

### 2. 주요 기능

1. **결제 수단 등록**: 포트원 SDK를 통한 안전한 카드 등록
2. **정기 결제**: 빌링키를 이용한 매월 자동 결제
3. **구독 관리**: 사용자별 구독 상태 및 이력 관리
4. **플랜 업그레이드**: 현재 구독 중인 플랜에서 상위 플랜으로 즉시 업그레이드 (차액 결제)
5. **중복 결제 방지**: 현재 구독 중인 플랜은 재결제 불가, 업그레이드만 허용
6. **웹훅 처리**: 결제 상태 변경 시 실시간 업데이트
7. **구독 자동 갱신 스케줄러**: 앱 부팅 시 백그라운드 스레드가 5분마다 `next_billing_at`이 지난 활성 구독을 자동 결제합니다.

### 3. 결제 플랜

- **원고만 플랜**: 79,000원 (30건) ~ 159,000원 (90건)
- **프리미엄 플랜**: 129,000원 (30건) ~ 199,000원 (90건)
- **포함 기능**: AI 원고 작성, 이미지 생성, SEO 최적화 등

### 4. 보안 및 안정성

- **PCI DSS 준수**: 카드 정보는 포트원에서 안전하게 관리
- **웹훅 검증**: 결제 상태 변경 시 안전한 서버 간 통신
- **오류 처리**: 결제 실패 시 자동 재시도 및 알림

### 5. 구독 자동 갱신 스케줄러 상세

- 위치: `app/utils/subscription_scheduler.py`
- 시작: `app/__init__.py`에서 `start_subscription_renewal_scheduler(app, interval_seconds=300)` 호출
- 동작:
  - 조건: `Subscription.status='active'` AND `next_billing_at <= now` AND 결제수단 활성
  - 처리: 포트원 빌링키 결제 실행 → 성공 시 `next_billing_at += 30일`, 실패 시 `status='payment_failed'`
  - 크레딧 지급: 웹훅(`Transaction.Paid`)에서만 지급해 중복 방지
- 필요 환경변수: `PORTONE_API_SECRET` (.env에 이미 포함)

## 📁 프로젝트 구조

```
alzal_blog/
├── app/
│   ├── __init__.py          # Flask 애플리케이션 팩토리
│   ├── models.py            # 데이터베이스 모델 (AI 작성기, 정기결제 모델 포함)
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
│   │   # 블로그 CRUD 라우트
│   │   # - GET /blog/               : 목록 (페이지네이션)
│   │   # - GET /blog/post/<slug>    : 상세
│   │   # - GET/POST /blog/post/new  : 새 글 작성 (관리자만)
│   │   # - GET/POST /blog/post/<id>/edit : 수정 (작성자/관리자)
│   │   # - POST /blog/post/<id>/delete   : 삭제 (작성자/관리자)
│   ├── payments/            # 결제 블루프린트
│   │   ├── __init__.py
│   │   └── routes.py       # 포트원 V2 정기결제 라우트 (구독, 업그레이드, 웹훅)
│   ├── utils/               # 유틸리티 모듈
│   │   ├── __init__.py
│   │   ├── ai_generator.py # AI 콘텐츠 생성 로직 (Gemini 2.5 Pro, 타입별 시스템 프롬프트)
│   │   └── markdown_helper.py # 마크다운 렌더링 유틸리티
│   ├── static/              # 정적 파일
│   │   └── js/
│   │       └── ai_writer.js # AI 작성기 프론트엔드
│   └── templates/           # Jinja2 템플릿
│       ├── base.html
│       ├── admin/
│       │   ├── base.html                    # 관리자 레이아웃/네비게이션
│       │   ├── payments_dashboard.html      # 결제/구독 대시보드 (통계/차트/분포)
│       │   ├── payments_subscriptions.html  # 구독 관리 (검색/필터/취소/활성화)
│       │   └── payments_billing_profiles.html # 결제수단(빌링 프로파일) 관리
│       ├── main/
│       │   └── pricing.html # 요금제 페이지 (포트원 V2 정기결제, 구독 상태 표시, 업그레이드 기능 포함)
│       ├── auth/
│       ├── payments/        # 결제 관련 템플릿
│       │   └── billing_key_success.html # 빌링키 등록 성공 페이지
│       └── blog/
│           ├── index.html
│           ├── ai_writer.html      # AI 작성기 메인
│           ├── ai_writer_history.html # AI 작성 히스토리 (고도화된 뷰어)
│           # 블로그 CRUD 템플릿 (작성/수정/삭제는 관리자 전용, 에디터: Summernote)
│           ├── post_detail.html
│           ├── post_form.html
│           ├── category_posts.html
│           ├── tag_posts.html
│           └── archive.html
├── migrations/              # 데이터베이스 마이그레이션
├── config.py               # 설정 파일
├── app.py                  # 애플리케이션 엔트리 포인트
├── init_ai_writer.py       # AI 작성기 초기 설정 (타입별 시스템 프롬프트)
├── requirements.txt        # Python 의존성
└── README.md              # 프로젝트 문서
```

## 🆕 업데이트: AI Writer – 원장님 사진 업로드/합성

- `app/templates/blog/ai_writer.html`
  - 5단계 UI 추가: 원장님 사진 1장 업로드(선택), 미리보기/삭제/업로드 버튼 및 `director_photo_path` 히든 필드 포함
- `app/static/js/ai_writer.js`
  - 5단계 초기화(`_initDirectorPhoto`) 및 업로드 처리, 세션 저장/불러오기 연동(`step5_data`에 경로 저장)
  - 생성 요청 바디에 `director_photo_path` 포함되도록 `collectFormData` 수정
- `app/blog/ai_writer.py`
  - `POST /blog/ai-writer/api/upload-director-photo` 라우트 추가 (이미지 저장 경로: `app/static/generated_images/director_photos/<user_id>/`)
  - 세션 업데이트 시 `step5_data`를 `step0_data._step5`에 내장 저장(모델 변경 없이 호환)
- `app/utils/ai_generator.py`
  - 이미지 생성 시 `director_photo_path`가 있으면, AI 판정으로 합성 필요 여부(TRUE/FALSE)를 구해 TRUE일 경우 합성 모델 경로 사용
  - 합성 응답 이미지 바이트 저장 유틸 `_save_image_to_file_bytes` 추가

🛠 변경(2025-08): 원장님 사진 합성 시 OpenAI 제거 → Gemini 스트림 사용

- 기존: 원장님 사진이 포함될 때 OpenAI `gpt-image-1`의 `images.edit` API를 호출해 합성
- 변경: OpenAI 호출 제거. Google Gemini `gemini-2.5-flash-image-preview` 모델의 `generate_content_stream`을 사용해 이미지(InlineData) + 텍스트 프롬프트 조합으로 합성 이미지 생성
- 구현 위치: `app/utils/ai_generator.py`의 `_generate_images()` 내부 분기(원장님 사진 합성 경로)
  - `types.Part.InlineData(mime_type, data)`로 업로드 이미지를 `Content.parts`에 포함
  - `GenerateContentConfig(response_modalities=["IMAGE","TEXT"], temperature=0, top_p=0)`로 스트림 수신
  - 스트림 청크의 `inline_data`에서 바이트 추출 후 기존 저장 유틸로 JPEG 저장
- 요구사항: 환경변수 `GEMINI_API_KEY` 설정(문서 내 기존 안내 참조), `requirements.txt`에 `google-genai>=0.6.0` 포함됨
- 영향: 사용자는 동일 UI로 사용. 백엔드에서 OpenAI 의존 없이 Gemini만으로 합성 처리됨. 합성 실패 시 기존과 동일하게 Imagen(베이스 생성)로 폴백

주의: 템플릿 저장 시 사진 경로도 함께 복원됩니다. 서버는 정적 디렉토리에 업로드 이미지를 보관합니다.

## 🆕 업데이트: 이미지 → Veo3 영상 → GIF 생성(히스토리 UI)

- `app/utils/ai_generator_video_util.py`
  - `generate_gif_from_image_with_veo(image_url_or_path, prompt=None)` 추가
  - Google `google-genai`의 `generate_videos`(Veo 3 Preview)를 사용해 입력 이미지를 기반으로 짧은 영상 생성 후 MP4→GIF로 변환해 `/static/generated_images/*.gif` 저장, 웹 경로 반환
- `app/blog/ai_writer.py`
  - `POST /blog/ai-writer/api/content/<content_id>/gif-from-image` 라우트 추가
  - 본문/이미지 탭의 단일 이미지 URL을 받아 GIF 생성 후 `AIGeneratedContent.images` 배열에 append하고 JSON 반환
- `app/templates/blog/ai_writer_history.html`
  - 이미지 카드에 "필름" 아이콘 버튼 추가(툴팁: 이 이미지로 GIF 만들기)
  - 클릭 시 위 API 호출 → 성공 시 모달 내 콘텐츠 갱신, GIF가 이미지 목록에 즉시 추가되어 표시

주의사항:
- 환경변수 `GEMINI_API_KEY` 필요
- `requirements.txt`에 이미 `google-genai`, `moviepy`, `imageio-ffmpeg` 포함
- Windows 환경에서 FFmpeg는 `imageio-ffmpeg` 내장 바이너리 사용 혹은 시스템 PATH 등록 권장

### 🔓 무료/유료 이용 정책

- 원장님 이미지 업로드(5단계)는 무료 사용자도 이용할 수 있습니다.
  - 업로드 API: `POST /blog/ai-writer/api/upload-director-photo` (로그인 필요, 모든 사용자 허용)
- 이미지 → GIF 생성 기능은 여전히 유료 구독자 전용입니다.
  - GIF 생성 API: `POST /blog/ai-writer/api/content/<content_id>/gif-from-image` (구독자만 사용 가능, 2 크레딧 소모)
  - 무료 사용자가 시도하면 업그레이드 안내가 표시됩니다.

## 🎨 디자인 특징

- **그라디언트 배경**: 아름다운 보라색-분홍색 그라디언트
- **글래스모피즘**: 투명 효과를 활용한 현대적인 네비게이션
- **카드 호버 효과**: 부드러운 애니메이션과 그림자 효과
- **반응형 그리드**: 모든 화면 크기에 맞는 레이아웃
- **타이포그래피**: Pretendard 폰트로 한글 가독성 최적화
 - **AI 작성기 진행표시 개편**: 수직 리스트 형태에서 수평 스텝퍼(UI Stepper)로 변경하여 현재 단계/완료 단계를 직관적으로 표시 (원형 단계 + 진행 바)

### 유튜브 → GIF(4단계)
- 입력: 유튜브 링크, 시작 시각(HH:MM:SS 숫자 선택기). 시작 시각은 여러 개 입력 가능하며 엔터키 또는 + 버튼으로 행을 추가할 수 있습니다. 기존 텍스트 입력(예: 00:05)도 계속 지원됩니다.
- 동작: 각 시작 시각부터 5초 구간을 720p로 추출하여 GIF 변환, 생성된 블로그 글 상단에 입력 순서대로 모두 자동 삽입
- 의존성: moviepy, imageio-ffmpeg, FFmpeg(시스템 설치 필요)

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



**Made with ❤️ using Flask & TailwindCSS** 

## 💳 크레딧 구매/만료 업데이트

- 개별 크레딧 구매 추가: 1 크레딧 = 2,900원
  - 엔드포인트: `POST /payments/credits/purchase` (JSON: `{ "quantity": 5 }`)
  - 결제 성공 시 즉시 크레딧 지급, 지급일 기준 30일 후 소멸
  - 프런트: `templates/main/pricing.html`의 "개별 크레딧 구매" 섹션에서 구매 가능
- 만료 관리: `CreditBucket` 모델 신설, FIFO 차감
  - 유틸: `app/utils/credits.py`
    - `add_credit_bucket()` 지급, `deduct_credits()` 차감, `get_available_credits()` 조회
- 차감 경로 업데이트: `app/blog/ai_writer.py`, `app/utils/ai_generator.py`가 버킷 기준으로 차감하도록 변경됨
- 스키마 변경: `CreditTransaction.amount` 타입 Float로 변경, `CreditBucket` 테이블 추가 (마이그레이션 필요) 

## 🆕 업데이트: 가격 표시 개선 및 타임 세일 타이머

- 위치: `app/templates/main/pricing.html`
- 변경 사항:
  - 요금 카드에 가격 3단 표시(체험단 가격 → 쏙 AI 정가 → 현재 할인가) 및 할인율 배지 표기 추가
    - 원고만 플랜: 체험단 가격/정가/할인가 및 각 대비 할인율을 동적 표시
    - 프리미엄 플랜: 체험단 가격/정가(정가 값이 정의된 경우) 및 각 대비 할인율 동적 표시
  - 상단에 데일리 타임 세일 배너와 자정까지 카운트다운 타이머(`dealTimer`) 추가
  - 스크립트의 가격 데이터 구조를 `original` → `trial/msrp/price`로 개편
    - `pricingData.textOnly`: `{ trial, msrp, price, perUnit }`
    - `pricingData.premium`: `{ trial, msrp, price, perUnit }`
  - 초기 진입 시 가격/할인/버튼 상태가 즉시 반영되도록 `updateTextOnlyPricing()`, `updatePremiumPricing()`를 페이지 로드 시 실행

## 🧹 AI 생성 콘텐츠 만료/정리

- 30일 경과한 AI 생성 콘텐츠는 DB에서 실제 삭제하지 않고 `status='deleted'`로 소프트 삭제 처리합니다.
- 소프트 삭제 시, 해당 콘텐츠의 `images` 컬럼에 저장된 모든 정적 파일(`/static/generated_images/...`)은 로컬 디스크에서 실제로 삭제됩니다.
- 구현 위치
  - 모델: `app/models.py`의 `AIGeneratedContent.status`에 `deleted` 상태 추가
  - 정리 유틸: `app/utils/content_cleanup.py`
    - `cleanup_expired_ai_contents(days=30)` 만료/파일삭제 실행
    - `start_ai_content_cleanup_scheduler(app, interval_seconds=3600, days=30)` 백그라운드 스케줄러
  - 앱 초기화: `app/__init__.py`에서 스케줄러 자동 시작(1시간 주기)
- 사용자 UI
  - 히스토리 화면(`templates/blog/ai_writer_history.html`) 상태 배지에 `삭제됨` 추가 및 스타일 정의
- 참고
  - DB 레코드는 유지되며, 상태값으로만 삭제됨을 표시합니다.
  - 파일 경로는 `/static/...` → `app/static/...`로 변환해 안전 삭제합니다.

## 🆕 업데이트: 고객지원(헬프센터/문의하기)

- 경로/메뉴
  - 기본 메뉴: 상단/모바일/푸터에 헬프센터(`/support/help-center`), 로그인 시 문의하기(`/support/contact`) 링크 추가
  - 관리자: 사이드바에 고객지원 메뉴 추가(헬프 문서/문의 관리)
- 모델(`app/models.py`)
  - `SupportArticle`: 헬프 문서(마크다운 렌더링 지원)
  - `SupportTicket`: 사용자 문의 티켓(상태: open/pending/closed)
  - `SupportTicketComment`: 티켓 댓글(관리자 여부 플래그 포함)
- 사용자 블루프린트(`app/support/`)
  - `GET /support/help-center`: 공개 문서 목록
  - `GET /support/help-center/<slug>`: 문서 상세
  - `GET/POST /support/contact`: 문의 생성 + 내 문의 목록(로그인 필요)
  - `GET/POST /support/contact/ticket/<id>`: 티켓 상세/댓글(본인 또는 관리자)
- 관리자(`app/admin/routes.py`)
  - `GET /admin/support`: 고객지원 개요
  - `GET/POST /admin/support/articles`: 문서 목록/생성
  - `GET/POST /admin/support/articles/<id>/edit`: 문서 수정
  - `POST /admin/support/articles/<id>/delete`: 문서 삭제
  - `GET /admin/support/tickets`: 문의 목록(상태 필터)
  - `GET/POST /admin/support/tickets/<id>`: 문의 상세/관리자 댓글
- 템플릿
  - 사용자: `templates/support/*.html`
  - 관리자: `templates/admin/support_*.html`, `templates/admin/admin_ticket_detail.html`
- 사용법
  - 헬프 문서는 관리자에서 생성 후 공개 체크 시 노출됩니다.
  - 사용자는 로그인 후 문의를 생성/열람/댓글 가능, 관리자는 상태 변경/답변 가능
- 마이그레이션
  - 새 테이블 3개 추가: `support_articles`, `support_tickets`, `support_ticket_comments`
  - 아래 명령으로 마이그레이션 적용:
    - `flask db migrate -m "Add support center models"`
    - `flask db upgrade`

## 🆕 업데이트: AI Writer 글쓰기 유형 선택(전환/정보성)

- 위치
  - 템플릿: `app/templates/blog/ai_writer.html` (전환용/정보성 버튼 및 `writingType` 히든 필드 추가)
  - 프론트엔드: `app/static/js/ai_writer.js` (`writing_type` 토글/수집 및 생성 요청에 포함)
 - 백엔드: `app/utils/ai_generator.py` (`_generate_blog_content`에서 본문은 `content` 공용, 시스템은 `writing_type`에 따라 `system_content`/`system_content_informational` 분기)
  - 테스트 스크립트: `scripts/print_ai_writer_prompts.py` (DB의 프롬프트 현황 출력)

- 사용법
  - 화면 상단의 글쓰기 유형에서 전환용/정보성을 선택하세요. 기본값은 전환용입니다.
 - 생성 요청 시 `writing_type`이 함께 전송되어, 본문 프롬프트는 항상 `content`를 사용하고, 시스템 프롬프트는 `system_content`(전환용)/`system_content_informational`(정보성)로 선택됩니다. 정보성용 시스템 프롬프트가 없으면 `system_content`로 폴백합니다.

- 프롬프트 점검
  - Windows PowerShell:
    - `python scripts/print_ai_writer_prompts.py`
 - 출력: `type=title, system_title, content, system_content, system_content_informational, image` 별 프롬프트 목록 및 미리보기

- 비고
 - 신규 프롬프트 타입: `system_content_informational`(정보성 시스템 템플릿)
  - 필요 시 SQL로 추가 후 관리 페이지에서 수정하세요.

## 📋 법적 문서 및 약관

- **이용약관**: `/terms` - 서비스 이용에 관한 전반적인 약관 및 조건
- **개인정보 처리방침**: `/privacy` - 개인정보 수집, 이용, 보관에 관한 정책
- **환불정책**: `/refund` - 구독 서비스 및 크레딧 구매에 대한 상세한 환불 조건
- **사업자 정보**: 푸터에 사업자등록번호(730-88-03692) 포함된 완전한 사업자 정보 표시
- **위치**: 모든 법적 문서는 푸터 하단에 링크로 제공되며, `app/main/routes.py`에서 라우트 관리
- **템플릿**: `app/templates/main/terms.html`, `privacy.html`, `refund.html`에서 각각 관리

## 🆕 업데이트: 로그아웃 안정성 개선 (2025-09)

- 설정(`config.py`)
  - `BASE_DOMAIN` 설정 시 세션/리멤버 쿠키 도메인을 `.{BASE_DOMAIN}`로 통일: `SESSION_COOKIE_DOMAIN`, `REMEMBER_COOKIE_DOMAIN`
  - 운영 환경에서 `SESSION_COOKIE_SECURE=True`, `REMEMBER_COOKIE_SECURE=True` 활성화 (HTTPS 권장)
- 인증 라우트(`app/auth/routes.py`)
  - 로그인: `remember` 값 불리언 안전 변환 처리(체크박스 on/true/1 인식)
  - 로그아웃: `logout_user()` 후 서버 세션 비우고, `remember_token` 및 세션 쿠키를 도메인/경로 포함해 명시적으로 삭제
  - 영향: www/비www, 서브도메인 간 이동/리다이렉트 후에도 로그아웃 상태가 일관되게 반영됨