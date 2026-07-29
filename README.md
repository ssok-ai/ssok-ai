# 쏙 AI - AI 포스팅 자동화 플랫폼

> ⚠️ **시크릿 보관 위치:** 운영에 사용되는 모든 시크릿(DB 비밀번호·API 키·PortOne·SMTP 등)은 **AWS Secrets Manager**(`ssok-ai/app-env`, 계정 `348962335324` / `ap-northeast-2`)에 보관됩니다. 코드/리포지토리에 하드코딩된 값은 사용하지 마세요. 서버 `.env`가 유실되면 `just env-print`(루트 `justfile`)로 복원할 수 있습니다.

Flask 기반의 AI 블로그 포스팅 자동화 및 구독 결제 시스템

## 📁 프로젝트 구조

```
alzal_blog/
├── .cursorrules                    # Cursor IDE 설정 파일
├── docs/                          # 코드베이스 정밀 분석 문서 (리팩토링 준비용)
│   ├── README.md                  # 문서 인덱스 + 30초 요약
│   ├── 01-service-overview.md     # 서비스 정체성·비즈니스 모델·사용자 여정
│   ├── 02-features.md             # 전체 기능 인벤토리 (구현 상태 표기)
│   ├── 03-architecture.md         # 기술 아키텍처 (비동기/인프라/프론트)
│   ├── 04-data-model.md           # 데이터 모델 ERD, sql.sql 불일치
│   ├── 05-ai-pipeline.md          # AI 생성 파이프라인·프롬프트 자산
│   ├── 06-payments-credits.md     # 결제/구독/크레딧/프로모션
│   ├── 07-gaps-and-issues.md      # 미구현·보안 이슈·설계-구현 격차
│   └── 08-refactoring-notes.md    # 리팩토링 시 보존 자산·권고
├── CLAUDE.md                      # Claude Code 가이드 (아키텍처 요약·명령어)
├── .env                           # 환경변수 설정 파일
├── alzal_blog.ppk                 # SSH 키 파일
├── 설치 매뉴얼 OK.md               # 설치 가이드 문서
├── app.py                         # Flask 애플리케이션 메인 진입점
├── aws_rds_setup.py               # AWS RDS MySQL 데이터베이스 설정 스크립트
├── config.py                      # Flask 애플리케이션 설정 및 환경별 구성
├── fix_charset.py                 # 데이터베이스 문자셋 수정 유틸리티
├── fix_db_connection.py           # 데이터베이스 연결 문제 해결 스크립트
├── init_ai_writer.py              # AI 작성기 초기 설정 및 프롬프트 데이터 생성
├── init_db.py                     # 데이터베이스 초기화 및 샘플 데이터 생성
├── init_payments.py               # 결제 시스템 초기 설정
├── insert_subscription_plans.sql  # 구독 플랜 초기 데이터 삽입 SQL 스크립트
├── requirements.txt               # Python 패키지 의존성 목록
├── run_aws.py                     # AWS 환경 실행 스크립트
├── test_yt_rapidapi.py            # YouTube API 테스트 스크립트
│
├── app/                           # Flask 애플리케이션 패키지
│   ├── __init__.py                # 애플리케이션 팩토리 및 블루프린트 등록
│   ├── models.py                  # SQLAlchemy 데이터베이스 모델 정의
│   │
│   ├── admin/                     # 관리자 기능 블루프린트
│   │   ├── __init__.py            # 관리자 블루프린트 초기화
│   │   └── routes.py              # 관리자 페이지 라우트 및 API
│   │
│   ├── auth/                      # 인증 관련 블루프린트
│   │   ├── __init__.py            # 인증 블루프린트 초기화
│   │   └── routes.py              # 로그인, 회원가입, 프로필 관리 라우트
│   │
│   ├── blog/                      # 블로그 기능 블루프린트
│   │   ├── __init__.py            # 블로그 블루프린트 초기화
│   │   ├── routes.py              # 블로그 게시글 CRUD 및 댓글 기능
│   │   └── ai_writer.py           # AI 작성기 기능 및 콘텐츠 생성 API
│   │
│   ├── main/                      # 메인 페이지 블루프린트
│   │   ├── __init__.py            # 메인 블루프린트 초기화
│   │   └── routes.py              # 홈페이지, 검색, 가격 페이지 라우트
│   │
│   ├── payments/                  # 결제 시스템 블루프린트
│   │   ├── __init__.py            # 결제 블루프린트 초기화
│   │   └── routes.py              # 포트원 결제, 구독 관리, 크레딧 구매 기능
│   │
│   ├── support/                   # 고객지원 블루프린트
│   │   ├── __init__.py            # 지원 블루프린트 초기화
│   │   └── routes.py              # 헬프센터, 문의 티켓 관리 기능
│   │
│   ├── static/                    # 정적 파일
│   │   ├── business_cards/        # 사용자 명함 이미지
│   │   ├── generated_images/      # AI 생성 이미지 및 GIF (제외됨)
│   │   ├── images/               # 서비스 이미지 자산
│   │   └── js/                   # JavaScript 파일
│   │       ├── ai_writer.js      # AI 작성기 프론트엔드 스크립트
│   │       └── notice_popup.js   # 팝업 공지 프론트 스크립트
│   │
│   ├── templates/                 # Jinja2 템플릿 파일
│   │   ├── base.html             # 기본 레이아웃 템플릿 (TailwindCSS, 디자인 시스템)
│   │   ├── admin/                # 관리자 페이지 템플릿
│   │   │   ├── base.html         # 관리자 전용 레이아웃 (사이드바, Chart.js)
│   │   │   ├── popup_notices.html    # 공지 팝업 목록/토글/삭제
│   │   │   ├── edit_popup_notice.html# 공지 팝업 생성/수정 (Summernote)
│   │   │   ├── dashboard.html    # 관리자 대시보드 (통계, 차트)
│   │   │   ├── users.html        # 사용자 관리 (승인/거부, 크레딧 지급)
│   │   │   ├── contents.html     # AI 콘텐츠 관리 (다운로드, 내보내기)
│   │   │   ├── credits.html      # 크레딧 시스템 관리 (버킷, 만료 현황)
│   │   │   ├── categories.html   # 카테고리 관리 (CRUD)
│   │   │   ├── prompts.html      # AI 프롬프트 템플릿 관리
│   │   │   ├── payments_dashboard.html # 결제/구독 대시보드 (MRR/ARR)
│   │   │   ├── payments_subscriptions.html # 구독 관리
│   │   │   ├── payments_billing_profiles.html # 결제 수단 관리
│   │   │   ├── support_index.html # 고객지원 센터 관리
│   │   │   ├── support_articles.html # FAQ/헬프 문서 관리
│   │   │   ├── support_tickets.html # 문의 티켓 관리
│   │   │   └── admin_ticket_detail.html # 관리자용 티켓 상세
│   │   ├── auth/                 # 인증 관련 템플릿
│   │   │   ├── login.html        # 단계별 UX 로그인 (이메일 인증)
│   │   │   ├── register.html     # 단계별 UX 회원가입 (초대코드/명함)
│   │   │   ├── profile.html      # 사용자 프로필 (통계 포함)
│   │   │   ├── edit_profile.html # 프로필 수정 (비밀번호 변경)
│   │   │   ├── forgot_password.html # 비밀번호 찾기 (이메일로 재설정 링크)
│   │   │   ├── reset_password.html  # 비밀번호 재설정 (토큰 링크)
│   │   │   └── forgot_username.html # 아이디 찾기 (이메일로 아이디 안내)
│   │   ├── blog/                 # 블로그 관련 템플릿
│   │   │   ├── ai_writer.html    # AI 작성기 (5단계 프로세스, 크레딧)
│   │   │   ├── ai_writer_history.html # AI 콘텐츠 히스토리
│   │   │   ├── index.html        # 블로그 메인 (검색, 필터링)
│   │   │   ├── post_detail.html  # 게시글 상세 (마크다운, 댓글)
│   │   │   ├── post_form.html    # 게시글 작성/수정 (Summernote)
│   │   │   ├── category_posts.html # 카테고리별 게시글
│   │   │   ├── tag_posts.html    # 태그별 게시글
│   │   │   └── archive.html      # 아카이브 (월별 분류)
│   │   ├── main/                 # 메인 페이지 템플릿
│   │   │   ├── index.html        # 랜딩 페이지 (Hero, 기능 소개)
│   │   │   ├── pricing.html      # 가격표 (구독 플랜, 포트원 연동)
│   │   │   ├── privacy.html      # 개인정보 처리방침
│   │   │   ├── terms.html        # 이용약관
│   │   │   └── refund.html       # 환불정책
│   │   ├── payments/             # 결제 관련 템플릿
│   │   │   └── billing_key_success.html # 결제 수단 등록 완료
│   │   └── support/              # 고객지원 템플릿
│   │       ├── help_center.html  # 헬프센터 (FAQ 목록, 검색)
│   │       ├── help_article.html # 헬프 문서 상세
│   │       ├── contact.html      # 문의하기 (티켓 생성)
│   │       └── ticket_detail.html # 문의 티켓 상세
│   │
│   └── utils/                     # 유틸리티 모듈
│       ├── __init__.py           # 유틸리티 패키지 초기화
│       ├── ai_generator.py       # Gemini AI 기반 콘텐츠 생성 엔진
│       ├── ai_generator_video_util.py  # Sora 우선 + Veo 폴백 비디오/GIF 유틸리티
│       ├── content_cleanup.py    # AI 콘텐츠 만료 정리 스케줄러
│       ├── credits.py           # 크레딧 버킷 시스템 관리 (무제한 이용권 체크 포함)
│       ├── email_utils.py       # SMTP 이메일 발송 유틸리티
│       ├── email_verification.py # 이메일 인증 토큰 관리
│       ├── markdown_helper.py   # 마크다운 렌더링 및 HTML 필터링
│       ├── promotions.py        # 프로모션 시스템 유틸리티
│       └── subscription_scheduler.py  # 구독 자동 갱신 스케줄러 (프로모션 배수 적용)
│
├── migrations/                    # Alembic 데이터베이스 마이그레이션
│   ├── alembic.ini               # Alembic 설정 파일
│   ├── env.py                    # 마이그레이션 환경 설정
│   ├── README                    # 마이그레이션 가이드
│   ├── script.py.mako           # 마이그레이션 스크립트 템플릿
│   └── versions/                 # 마이그레이션 버전 파일들
│
└── scripts/                       # 관리 스크립트
    └── print_ai_writer_prompts.py # AI 프롬프트 출력 스크립트
```

## 🐍 Python 파일 상세 분석

### 메인 파일들

#### app.py
**역할**: Flask 애플리케이션의 메인 진입점
**함수들**:
- `make_shell_context()`: Flask Shell에서 사용할 컨텍스트 정의
- `deploy()`: 배포를 위한 CLI 명령어

#### config.py
**역할**: Flask 애플리케이션의 환경별 설정 및 구성 관리
**클래스들**:
- `Config`: 기본 설정 클래스 (데이터베이스, AI API, 결제 설정)
- `DevelopmentConfig`: 개발 환경 설정
- `ProductionConfig`: 운영 환경 설정
- `TestingConfig`: 테스트 환경 설정

#### init_db.py
**역할**: 데이터베이스 초기화 및 샘플 데이터 생성 스크립트
**함수들**:
- `create_sample_data()`: 샘플 사용자, 카테고리, 게시글, 댓글 생성
- `init_database()`: 데이터베이스 테이블 생성 및 초기화

### 애플리케이션 구조

#### app/__init__.py
**역할**: Flask 애플리케이션 팩토리 및 확장 초기화
**함수들**:
- `create_app()`: Flask 애플리케이션 생성 및 설정
- `init_charset_settings()`: 데이터베이스 문자셋 설정
- `init_charset()`: CLI 명령어로 문자셋 초기화

#### app/models.py
**역할**: SQLAlchemy 데이터베이스 모델 정의
**주요 모델들**:
- `User`: 사용자 정보 및 권한 관리 모델 (무제한 이용권 만료일 포함)
- `EmailVerificationToken`: 이메일 인증 토큰 모델
- `PasswordResetToken`: 비밀번호 재설정 토큰 모델
- `Post`: 블로그 게시글 모델
- `Category`: 게시글 카테고리 모델  
- `Tag`: 게시글 태그 모델
- `Comment`: 댓글 모델
- `AIWriterPrompt`: AI 작성 프롬프트 템플릿 모델
- `AIWriterSession`: AI 작성 세션 모델
- `AIGeneratedContent`: AI 생성 콘텐츠 모델
- `Subscription`: 구독 관리 모델
- `SubscriptionPlan`: 구독 플랜 마스터 모델 (DB 기반 플랜 관리)
- `BillingProfile`: 결제 수단 프로파일 모델
- `CreditBucket`: 크레딧 만료 관리 버킷 모델
- `Promotion`: 프로모션 코드 마스터 모델
- `UserPromotion`: 사용자별 프로모션 할당/사용 이력 모델
- `SupportTicket`: 고객지원 문의 티켓 모델

### 블루프린트별 라우트

#### app/main/routes.py
**역할**: 메인 페이지 및 일반 사용자 기능 라우트
**함수들**:
- `index()`: 메인 페이지 (최신 게시글, 추천 게시글, 인기 카테고리)
- `about()`: 소개 페이지
- `pricing()`: 가격 페이지 (현재 구독 및 업그레이드 옵션, 사용자 프로모션 정보 포함)
- `check_promo()`: 프로모션 적용 여부 확인 API (GET)
- `apply_promo()`: 프로모션 코드 적용 API (POST)
- `search()`: 검색 페이지
- `api_posts()`: 게시글 API (페이징, 카테고리 필터)
- `_get_available_upgrades()`: 현재 플랜에서 업그레이드 가능한 플랜 계산

#### app/auth/routes.py
**역할**: 사용자 인증 및 계정 관리 라우트
**함수들**:
- `forgot_password()`: 비밀번호 찾기 (이메일로 재설정 링크 전송)
- `forgot_username()`: 아이디 찾기 (이메일로 아이디 안내 메일 전송)
- `reset_password()`: 비밀번호 재설정 (토큰 검증 및 비밀번호 변경)
- `login()`: 로그인 처리 (이메일 인증 확인, 승인 상태 확인)
- `register()`: 회원가입 처리 (초대코드 필수, 명함 업로드 선택, 프로모션 코드, 이메일 인증, 자동 크레딧 지급)
  - **초대코드 입력 필수**: 올바른 초대코드 입력 시 즉시 승인 (`approved`) → **회원가입 직후 signup_bonus 크레딧 자동 지급**
  - 명함 업로드 선택사항: 명함 업로드 시 추가 정보 저장
  - **프로모션 코드 입력 시: 한국어/영문 지원, 즉시 혜택 지급 및 배수 정책 적용**
- `verify_email()`: 이메일 인증 링크 처리
- `logout()`: 로그아웃 처리 (쿠키 삭제)
- `profile()`: 사용자 프로필 페이지 (크레딧 정보 포함)
- `edit_profile()`: 프로필 수정
- `change_password()`: 비밀번호 변경
- `promotions()`: 프로모션 관리 페이지 (코드 입력, 적용된 프로모션 상세 정보)
- `check_username()`: ID 중복 확인 API
- `check_email()`: 이메일 중복 확인 API
- `get_credit_history()`: 크레딧 거래 내역 및 버킷 정보 조회 API
- `delete_account()`: 회원탈퇴 (활성 구독 취소, 빌링 프로파일 비활성화, 계정 비활성화 처리)
  - 지급 reason: signup_bonus(회원가입 시 자동), approval_bonus(관리자 승인 시), admin_grant(관리자), purchase_grant(구매), subscription_grant(구독), subscription_first_month_bonus(첫 달 보너스), subscription_renewal_grant(갱신), subscription_upgrade_grant(업그레이드)
  - 사용 reason: usage (일반 사용, details.feature로 구체적 항목 구분)
  - 사용 상세 feature: ai_writer_generate(블로그 생성), ai_writer_generate_or_regenerate(블로그 생성), image_regeneration(이미지 재생성), gif_generation(GIF 생성)

#### app/blog/routes.py
**역할**: 블로그 게시글 및 댓글 관리 라우트
**함수들**:
- `index()`: 블로그 메인 페이지 (게시글 목록, 검색, 필터링)
- `post_detail()`: 게시글 상세 페이지 (조회수 증가, 댓글, 관련 게시글)
- `category_posts()`: 카테고리별 게시글 목록
- `tag_posts()`: 태그별 게시글 목록
- `archive()`: 아카이브 페이지 (월별 게시글 수)
- `new_post()`: 새 게시글 작성 (관리자만)
- `edit_post()`: 게시글 수정 (작성자/관리자)
- `delete_post()`: 게시글 삭제
- `add_comment()`: 댓글 작성
- `upload_post_image()`: 게시글 이미지 업로드 (Summernote용)
- `_slugify()`: 한글 지원 슬러그 생성
- `_ensure_unique_slug()`: 슬러그 유일성 보장
- `_get_or_create_tags_from_input()`: 태그 문자열을 Tag 객체로 변환

#### app/blog/ai_writer.py
**역할**: AI 작성기 기능 및 콘텐츠 생성 API
**함수들**:
- `index()`: AI 작성기 메인 페이지 (크레딧 정보 포함)
- `get_user_credits()`: 사용자 크레딧 정보 API
- `create_session()`: 새 AI 작성 세션 생성
- `get_session()`: 세션 조회
- `update_session()`: 세션 업데이트
- `delete_session()`: 세션 삭제
- `list_sessions()`: 세션 목록 조회
- `generate_content()`: AI 콘텐츠 생성 시작
- `check_status()`: 생성 상태 확인
- `get_content()`: 생성된 콘텐츠 조회
- `select_title()`: 제목 선택
- `list_contents()`: 콘텐츠 목록 조회
- `regenerate_content()`: 콘텐츠 재생성
- `regenerate_image()`: 단일 이미지 재생성 (0.1 크레딧)
- `gif_from_image()`: 이미지에서 GIF 생성 (Sora→Veo→로컬 폴백, 1 크레딧)
- `download_images_zip()`: 이미지 ZIP 다운로드
- `history()`: 생성 히스토리 페이지
- `autofill_from_youtube()`: 유튜브 링크로 1단계 자동 채움
- `autofill_from_blog()`: 블로그 링크로 1단계 자동 채움 (Jina Reader)
- `upload_director_photo()`: 원장님 사진 업로드
- `_extract_video_id_from_url()`: YouTube URL에서 비디오 ID 추출
- `_extract_json()`: AI 응답에서 JSON 추출
- `_normalize_naver_blog_url()`: 네이버 블로그 URL 정규화

#### app/admin/routes.py
**역할**: 관리자 페이지 라우트 및 관리 기능
**함수들**:
- `index()`: 관리자 대시보드 (통계, 최근 콘텐츠/사용자)
- `categories()`: 카테고리 관리 (목록/생성)
- `edit_category()`: 카테고리 수정
- `delete_category()`: 카테고리 삭제
- `prompts()`: AI 프롬프트 관리
- `edit_prompt()`: 프롬프트 수정
- `users()`: 사용자 관리
- `contents()`: AI 콘텐츠 관리
- `credits()`: 크레딧 관리 페이지 (페이징, 검색 기능 포함)
- `update_credit_settings()`: 기본 크레딧 설정 업데이트
- `api_credit_metrics()`: 크레딧 지표 API
- `api_expire_overdue_buckets()`: 만료된 크레딧 버킷 처리
- `api_user_buckets()`: 사용자별 크레딧 버킷 조회 API
- `api_user_credit_transactions()`: 사용자별 크레딧 거래내역 조회 API
- `grant_credits()`: 사용자에게 크레딧 지급
- `toggle_user_status()`: 사용자 활성/비활성 토글
- `approve_user()`: 사용자 승인 (기본 크레딧 지급)
- `reject_user()`: 사용자 승인 거부
- `get_user_detail()`: 사용자 상세 정보 API
- `get_content_detail()`: 콘텐츠 상세 정보 API
- `download_content()`: 개별 콘텐츠 다운로드
- `bulk_download_contents()`: 콘텐츠 일괄 다운로드
- `export_contents()`: 모든 콘텐츠 내보내기
- `payments_dashboard()`: 결제/구독 관리 대시보드
- `payments_subscriptions()`: 구독 관리 화면
- `payments_billing_profiles()`: 결제 수단 관리
- `support_index()`: 지원 센터 개요
- `support_articles()`: 헬프센터 문서 관리
- `support_tickets()`: 문의 티켓 관리
- `admin_ticket_detail()`: 관리자용 티켓 상세
- `api_payments_metrics()`: 결제 지표 API
- `api_cancel_subscription()`: 구독 취소 API
- `promotions()`: 프로모션 목록 페이지
- `new_promotion()`: 프로모션 생성 (즉시 혜택, 첫 결제 2배, 첫 결제 크레딧 기간 2배, 월간 2배 설정)
- `edit_promotion()`: 프로모션 수정
- `delete_promotion()`: 프로모션 삭제
- `toggle_promotion()`: 프로모션 활성/비활성 토글
- `api_promotion_detail()`: 프로모션 상세 API
- `subscription_plans()`: 구독 플랜 목록 페이지
- `new_subscription_plan()`: 새 구독 플랜 생성
- `edit_subscription_plan()`: 구독 플랜 수정
- `delete_subscription_plan()`: 구독 플랜 삭제
- `toggle_plan_status()`: 플랜 활성화/비활성화 토글
- `api_plan_detail()`: 플랜 상세 정보 API
- `api_status()`: API 상태 확인 페이지
- `check_apis()`: 외부 API 연결 테스트 (Anthropic Claude, Gemini, OpenAI Sora, RapidAPI, Jina Reader, Google Veo)
- `_get_int_setting()`: 정수 설정값 조회
- `_set_setting()`: 설정값 저장

#### app/payments/routes.py
**역할**: 포트원 결제 시스템 및 구독 관리
**함수들**:
- `initiate_subscription()`: 정기결제 구독 시작
- `billing_key_direct()`: 빌링키로 직접 빌링 프로파일 생성
- `billing_key_callback()`: 빌링키 발급 완료 콜백
- `create_subscription()`: 구독 생성 및 첫 결제 처리 (프로모션 배수 적용: 크레딧 수량 2배, 크레딧 기간 2배)
- `cancel_subscription()`: 구독 취소
- `my_subscriptions()`: 내 구독 목록 조회
- `webhook()`: 포트원 웹훅 처리
- `get_plans()`: 플랜 정보 조회 API
- `prepare_credit_purchase()`: 개별 크레딧 구매 준비 (결제 ID 생성)
- `confirm_credit_purchase()`: 개별 크레딧 구매 확정 (포트원 검증 후 크레딧 지급)
- `upgrade_subscription()`: 구독 플랜 업그레이드 (프로모션 배수 적용)
- `get_portone_headers()`: 포트원 API 헤더 생성

#### app/support/routes.py
**역할**: 고객지원 및 헬프센터 기능
**함수들**:
- `help_center()`: 헬프센터 문서 목록
- `help_article()`: 헬프센터 문서 상세
- `contact()`: 문의하기 (티켓 생성 및 목록)
- `ticket_detail()`: 티켓 상세 및 댓글
- `update_ticket_status()`: 티켓 상태 변경 API
- `upload_support_image()`: 헬프 문서용 이미지 업로드
- `_slugify()`: 슬러그 생성 헬퍼

### HTML 템플릿 구조

#### 기본 템플릿

**app/templates/base.html**
- 전체 애플리케이션의 기본 레이아웃 템플릿
- TailwindCSS, Font Awesome, Pretendard 폰트 로드
- 브랜드 색상 시스템 및 디자인 토큰 정의
- 네비게이션 바, 플래시 메시지, 푸터 공통 컴포넌트
- SEO 메타태그 및 네이버 사이트 인증

#### 메인 페이지 템플릿 (app/templates/main/)

**index.html**
- 서비스 랜딩 페이지 (Hero 섹션, 기능 소개, 가격 정보)
- 그라디언트 애니메이션 및 반응형 디자인
- 실시간 데모 섹션 및 CTA 버튼

**pricing.html**
- 구독 플랜 가격표 (원고만/프리미엄 플랜) - **DB 기반 동적 가격 표시**
- 개별 크레딧 구매 섹션 (단건 결제, 1크레딧=2,900원)
- 허용된 테스트 계정은 전체 섹션 표시, 그 외에는 개별 크레딧 섹션만 표시
- 플랜 비교표 및 업그레이드 옵션 표시
- 비용 계산기 (DB 데이터 기반 실시간 절감액 계산)
- 포트원 결제 연동 스크립트 (정기결제 + 단건결제)

**privacy.html / terms.html / refund.html**
- 개인정보 처리방침, 이용약관, 환불정책 페이지
- 법적 고지사항 및 서비스 이용 규칙

#### 인증 관련 템플릿 (app/templates/auth/)

**login.html**
- 단계별 UX 로그인 페이지 (이메일/구글 버튼 → 폼)
- 이메일 인증 상태 확인 및 재발송 기능
- Remember Me 기능 및 반응형 디자인
- 비밀번호 찾기 링크 제공

**register.html**
- 단계별 UX 회원가입 (이메일/구글 → 회원정보)
- **초대코드 입력 필수**
- 명함 업로드 선택사항
- **프로모션 코드 입력 (선택사항, 한국어/영문 지원)**
- 실시간 ID/이메일 중복 확인

**forgot_password.html**
- 비밀번호 찾기 페이지
- 이메일 입력 및 재설정 링크 전송
- 이메일 형식 검증

**reset_password.html**
- 비밀번호 재설정 페이지 (토큰 기반)
- 새 비밀번호 입력 및 확인
- 실시간 비밀번호 일치 확인
- 토큰 만료 검증 (1시간 유효)

**profile.html / edit_profile.html**
- 사용자 프로필 조회 및 수정
- 통계 정보 (AI 세션, 콘텐츠, 게시글, 댓글 수)
- 보유 크레딧 표시 및 크레딧 히스토리 모달
- 크레딧 거래 내역 (지급/사용) 및 크레딧 버킷 조회
- 비밀번호 변경 폼

**promotions.html**
- 프로모션 코드 입력 및 관리 페이지
- 프로모션 코드 입력 폼 (상단)
- 적용된 프로모션 상세 정보 표시 (하단)
- 즉시 혜택 (크레딧, 무제한 이용권) 표시
- 배수 정책 (첫 결제 2배, 크레딧 기간 2배, 월간 2배) 표시
- 혜택 사용 현황 (사용가능/사용완료) 추적
- 반응형 디자인 (모바일/태블릿/데스크톱)

#### 블로그 템플릿 (app/templates/blog/)

**ai_writer.html**
- AI 작성기 메인 인터페이스 (5단계 작성 프로세스)
- 실시간 크레딧 잔액 표시 (오렌지 그라디언트 뱃지 형태)
- 유튜브/블로그 링크 자동 추출 기능
- 이미지 생성 및 GIF 변환 기능
- 크레딧 소모 시 자동 업데이트 기능

**ai_writer_history.html**
- AI 생성 콘텐츠 히스토리 페이지
- 콘텐츠 상태별 필터링 및 검색
- 개별/일괄 다운로드 기능

**index.html**
- 블로그 메인 페이지 (게시글 목록, 검색, 필터링)
- 카테고리/태그별 필터링
- 페이지네이션 및 사이드바

**post_detail.html**
- 게시글 상세 페이지 (본문, 댓글, 관련 글)
- 마크다운 렌더링 및 코드 하이라이팅
- 소셜 공유 버튼 및 이전/다음 글 네비게이션

**post_form.html**
- 게시글 작성/수정 폼 (관리자 전용)
- Summernote 에디터 통합
- 태그 입력 및 카테고리 선택

**category_posts.html / tag_posts.html / archive.html**
- 카테고리별/태그별 게시글 목록
- 아카이브 페이지 (월별 게시글 분류)

#### 관리자 템플릿 (app/templates/admin/)

**base.html**
- 관리자 페이지 전용 레이아웃
- 사이드바 네비게이션 및 Chart.js 통합
- 반응형 관리자 인터페이스

**dashboard.html**
- 관리자 대시보드 (통계 카드, 차트, 최근 활동)
- 실시간 지표 모니터링
- 사용자/콘텐츠/결제 통계

**users.html**
- 사용자 관리 (목록, 승인/거부, 상태 토글)
- 사용자 상세 정보 모달
- 크레딧 지급 및 관리

**contents.html**
- AI 생성 콘텐츠 관리
- 상태별 필터링 및 일괄 처리
- 콘텐츠 다운로드 및 내보내기

**credits.html**
- 크레딧 시스템 관리
- 버킷별 만료 현황 및 사용 통계
- 사용자별 크레딧 내역 조회
- 사용자별 크레딧 히스토리 팝업 (지급내역, 사용현황, 버킷 상태, 거래 내역)
- 히스토리 팝업 요약 통계:
  - 현재 보유: 현재 사용 가능한 크레딧
  - 총 지급: 지급된 총 크레딧(만료 포함, 거래의 양수 합계)
  - 총 사용: 실제 사용한 크레딧(거래의 음수 절대값 합계)
  - 만료: 만료된 크레딧(만료된 버킷의 잔여 합계)
- 사용자 목록 페이징 처리 (10/20/50/100개 단위)
- 사용자 검색 기능 (이름, 이메일, ID)

**categories.html / edit_category.html**
- 블로그 카테고리 관리 (CRUD)
- 슬러그 자동 생성 및 유일성 보장

**prompts.html / edit_prompt.html**
- AI 프롬프트 템플릿 관리
- 프롬프트 활성화/비활성화

**payments_dashboard.html**
- 결제/구독 종합 대시보드
- MRR/ARR, 신규/취소 구독 통계
- 플랜별 매출 분석

**payments_subscriptions.html / payments_billing_profiles.html**
- 구독 목록 및 상태 관리
- 결제 수단(빌링 프로파일) 관리

**support_index.html / support_articles.html / support_tickets.html**
- 고객지원 센터 관리
- FAQ/헬프 문서 CRUD
- 문의 티켓 처리 및 댓글

**admin_ticket_detail.html**
- 관리자용 티켓 상세 페이지
- 관리자 댓글 작성 및 상태 변경

**api_status.html**
- API 상태 확인 페이지
- 외부 API 연결 상태 실시간 모니터링 (Anthropic Claude Sonnet 4, Gemini 2.5 Flash, OpenAI Sora-2, RapidAPI YouTube, Jina Reader, Google Veo 2.0)
- 각 API별 모델명/엔드포인트, 응답 시간 측정 및 오류 메시지 표시
- 자동 갱신 기능 (30초 간격)

#### 결제 템플릿 (app/templates/payments/)

**billing_key_success.html**
- 결제 수단 등록 완료 페이지
- 구독 처리 상태 표시 및 진행률 바
- 자동 구독 생성 및 오류 처리

#### 고객지원 템플릿 (app/templates/support/)

**help_center.html**
- 헬프센터 메인 페이지 (FAQ 목록)
- 실시간 문서 검색 기능
- 카테고리별 문서 분류

**help_article.html**
- 헬프 문서 상세 페이지
- 마크다운 콘텐츠 렌더링

**contact.html**
- 문의하기 페이지 (티켓 생성)
- 내 문의 내역 조회

**ticket_detail.html**
- 문의 티켓 상세 및 댓글
- 사용자-관리자 간 소통 인터페이스

### 유틸리티 모듈

#### app/utils/ai_generator.py
**역할**: Gemini AI 기반 콘텐츠 생성 엔진
**주요 기능**: 백그라운드 작업을 통한 AI 글 작성, 이미지 생성, 진행 상태 추적

#### app/utils/ai_generator_video_util.py  
**역할**: Sora 우선 호출 → 실패 시 Veo → 실패 시 로컬 Ken Burns 폴백으로 비디오/GIF 생성
**함수들**:
- `generate_gif_from_image_with_veo()`: 이미지에서 Veo 영상 생성 후 GIF 변환
- `_resolve_local_image_path()`: 이미지 URL을 로컬 경로로 변환
- `_convert_mp4_to_gif()`: MP4를 GIF로 변환 (크기 최적화)
- `_ensure_static_dir()`: 정적 디렉토리 생성 보장

#### app/utils/credits.py
**역할**: 크레딧 버킷 시스템 관리 (만료일 기반 FIFO)
**함수들**:
- `get_available_credits()`: 가용 크레딧 조회 (만료 반영)
- `add_credit_bucket()`: 크레딧 버킷 생성 및 트랜잭션 기록
- `deduct_credits()`: 크레딧 차감 (FIFO 방식, 무제한 이용권 체크 포함)
- `_sync_available_credits()`: 버킷 기준 가용 크레딧 계산 및 동기화

#### app/utils/promotions.py
**역할**: 프로모션 시스템 유틸리티
**함수들**:
- `get_active_promotion()`: 코드로 유효한 프로모션 조회
- `apply_promotion_to_user()`: 사용자에게 프로모션 할당 및 즉시 혜택 지급
- `get_user_promotion()`: 사용자의 활성 프로모션 조회
- `get_credit_multiplier()`: 크레딧 배수 계산 (첫 결제/월간 갱신)
- `mark_initial_bonus_used()`: 첫 결제 배수 사용 완료 마킹
- `increment_monthly_bonus_count()`: 월간 배수 사용 횟수 증가
- `has_unlimited_access()`: 무제한 이용권 보유 여부 확인

#### app/utils/content_cleanup.py
**역할**: AI 콘텐츠 만료 정리 스케줄러
**함수들**:
- `cleanup_expired_ai_contents()`: 오래된 AI 콘텐츠 소프트 삭제 및 이미지 파일 정리
- `start_ai_content_cleanup_scheduler()`: 백그라운드 정리 스케줄러 시작
- `_web_path_to_local_path()`: 웹 경로를 로컬 파일 경로로 변환
- `_delete_files_safely()`: 파일 안전 삭제

#### app/utils/subscription_scheduler.py
**역할**: 구독 자동 갱신 스케줄러
**함수들**:
- `start_subscription_renewal_scheduler()`: 구독 갱신 스케줄러 시작
- `_process_one()`: 개별 구독 갱신 처리 (프로모션 배수 적용)
- `_charge_billing_key()`: 빌링키로 결제 요청
- `_get_portone_headers()`: 포트원 API 헤더 생성

#### app/utils/email_verification.py
**역할**: 이메일 인증 및 비밀번호 재설정 토큰 관리
**함수들**:
- `ensure_email_verification_schema()`: 이메일 인증 스키마 생성
- `create_and_store_token()`: 인증 토큰 생성 및 저장
- `build_verification_email()`: 한국어 인증 이메일 내용 생성
- `send_verification_email()`: 인증 메일 발송
- `build_password_reset_email()`: 비밀번호 재설정 이메일 내용 생성
- `send_password_reset_email()`: 비밀번호 재설정 메일 발송

#### app/utils/email_utils.py
**역할**: SMTP 이메일 발송 유틸리티
**함수들**:
- `send_simple_email()`: 단순 텍스트 이메일 발송
- `send_customer_inquiry_email()`: 고객 문의 메일을 담당자에게 발송 (고객 ID, 이메일, 제목, 카테고리, 긴급도, 내용 포함)

#### app/utils/markdown_helper.py
**역할**: 마크다운 렌더링 및 HTML 필터링
**함수들**:
- `render_markdown()`: 마크다운을 HTML로 변환
- `safe_markdown()`: 안전한 마크다운 렌더링 (HTML 태그 필터링)

## 🔧 주요 기능

### AI 콘텐츠 생성
- Gemini AI 기반 블로그 글 자동 작성
- 유튜브/블로그 링크에서 자동 콘텐츠 추출
- AI 이미지 생성 및 GIF 애니메이션 생성 (Sora 우선 + Veo 폴백)
- 이미지 10장 자동 생성 및 본문 내 자동 삽입 (플레이스홀더 기반)
- 섹션 문맥 기반 이미지 프롬프트/매핑: 각 섹션의 제목·주변 문맥을 반영해 적합한 이미지 생성
- 세션 기반 단계별 작성 프로세스
- 크레딧 기반 사용량 관리

### 사용자 관리
- 이메일 인증 기반 회원가입
- **초대코드 필수 입력 시스템**
  - **초대코드 입력 필수**: 올바른 초대코드 입력 시 즉시 승인 및 가입 크레딧 자동 지급
  - **명함 업로드 선택사항**: 명함 업로드 시 추가 정보 저장
- 프로필 및 비밀번호 관리
- **비밀번호 찾기 및 재설정 기능**
  - 이메일 기반 비밀번호 재설정 링크 전송
  - 토큰 기반 보안 인증 (1시간 유효)

### 결제 시스템
- 포트원 V2 기반 토스페이먼츠 정기결제
- **DB 기반 동적 구독 플랜 관리** (원고만/프리미엄)
- 개별 크레딧 구매 기능 (단건 결제)
- **동적 플랜 레벨 계산 기반 업그레이드 시스템**
- 자동 구독 갱신 (DB 플랜 정보 기반 크레딧 지급)
- 3단계 단건 결제 프로세스 (준비→결제창→검증)
- 첫 구독 결제 시 1개월치 추가 크레딧 보너스 자동 지급 (1회 한정)
- 빌링키 발급 재시도 로직 (최대 60초, 60회 시도)
- 상세한 로깅 및 오류 처리 (API 타임아웃, 발급 지연 등)
- PG사 오류 메시지 상세 표시 (pgMessage, pgCode 표시로 결제 실패 원인 명확화)

### 크레딧 시스템  
- 버킷 기반 FIFO 만료 관리
- 30일 만료 정책
- 크레딧 지급 유형:
  - **회원가입 보너스 (`signup_bonus`)**: 초대코드로 회원가입 시 자동 지급 (기본 5 크레딧, 시스템 설정 가능)
  - **구독/구매별 크레딧**: 정기 구독 또는 단건 구매 시 지급
  - **프로모션 크레딧 (`promotion_immediate`)**: 프로모션 코드 입력 시 즉시 지급
- 사용량별 차감 (글 작성: 1, 이미지 재생성: 0.1, GIF 생성: 1)
- 무제한 이용권: 프로모션으로 부여된 무제한 이용권이 있는 경우, GIF 생성을 제외한 모든 기능을 크레딧 차감 없이 사용 가능

### 관리자 기능
- 종합 대시보드 (사용자, 콘텐츠, 결제 통계)
- 사용자 승인/관리
- AI 콘텐츠 관리 및 다운로드
- 크레딧 지급 및 모니터링
- 구독/결제 관리
- **구독 플랜 관리 (CRUD, DB 기반 플랜 생성/수정/삭제, 활성화 토글)**
- 고객지원 티켓 관리
- 공지 팝업 관리 (CRUD, 이미지 업로드, 기간/우선순위, 활성/비활성 토글)
- **프로모션 관리 (CRUD, 즉시 혜택/배수 정책 설정)**
- **API 상태 모니터링 (실시간 연결 테스트 및 응답 시간 측정)**

### 고객지원
- 헬프센터 (FAQ/문서)
- 문의 티켓 시스템 (카테고리, 긴급도 선택 가능)
- 문의 접수 시 담당자에게 자동 메일 발송 (고객 정보, 제목, 카테고리, 긴급도, 내용 포함)
- 관리자-사용자 간 댓글 소통

### 팝업 공지 시스템
- 관리자: 관리자 > 공지 팝업 메뉴에서 생성/수정/삭제/토글
- 필드: 제목, 내용(에디터), 이미지(URL/업로드), 시작/종료일시, 우선순위, 활성
- 프론트: `app/static/js/notice_popup.js`가 `/api/popup-notices/active`로 활성 공지를 요청하여 모달로 표시
- 사용자: '일주일간 보지 않기', '닫기' 버튼 제공 (localStorage/쿠키로 7일간 숨김)

### 프로모션 시스템
- **관리자**: 프로모션 코드 생성 및 관리 (코드, 이름, 설명, 활성 여부, 기간, 사용 한도)
- **즉시 혜택**:
  - 즉시 크레딧 지급: 코드 입력 시 즉시 지정된 크레딧 지급
  - 무제한 이용권: 지정된 일수 동안 GIF 생성을 제외한 모든 기능 무제한 사용
- **배수 정책**:
  - 첫 결제 2배: 프로모션 코드를 입력한 사용자의 최초 구독 결제 시 크레딧 2배 지급 (1회 한정)
  - 월간 충전 2배: 구독 갱신 및 업그레이드 시 크레딧 2배 지급 (무제한 또는 지정된 횟수만큼)
- **사용자 적용 방법**:
  - **회원가입 시 프로모션 코드 입력란에서 입력 (한국어/영문 모두 지원)**
  - 가격 페이지에서 구독/업그레이드 버튼 클릭 시 프로모션 입력 팝업을 통해 입력 (프로모션 미적용 사용자만)
  - **프로모션 전용 페이지 (`/auth/promotions`)**: 사용자 메뉴 → 프로모션에서 접근
    - 프로모션 코드 입력 폼 (상단)
    - 현재 적용된 프로모션 상세 정보 표시 (하단)
    - 즉시 혜택 및 배수 정책 상세 표시
    - 혜택 사용 현황 추적 (반응형 디자인)
  - 프로모션 적용 후 혜택 내역 확인 후 결제 진행
- **적용 제한**: 사용자당 1개의 활성 프로모션만 적용 가능
- **다국어 지원**: 프로모션 코드는 한국어와 영문 모두 지원 (utf8mb4 charset)
- **시간 정책**: 프로모션 코드 등록 시 MySQL 서버 시간(`NOW()`) 사용으로 시간대 일관성 유지

### API 상태 모니터링
- **실시간 연결 테스트**: 6개 외부 API의 연결 상태를 실시간으로 확인
  - **Anthropic (Claude)**: Claude Sonnet 4 모델로 간단한 메시지 테스트
  - **Google Gemini**: Gemini-2.5-Flash 모델로 콘텐츠 생성 테스트
  - **OpenAI (Sora)**: Sora-2 영상 생성 API 연결 확인
  - **RapidAPI (YouTube)**: YouTube 자막 추출 API 연결 확인
  - **Jina Reader**: 블로그 콘텐츠 크롤링 API 연결 확인
  - **Google Veo**: Veo-2.0 이미지→영상 생성 API 연결 확인 (Sora 실패 시 백업)
- **상태 표시**: 연결됨(초록), 오류(빨강), API 키 없음(회색)
- **응답 시간 측정**: 각 API의 응답 시간을 밀리초 단위로 표시
- **모델 정보 표시**: 각 API에서 사용하는 실제 모델명 또는 엔드포인트 표시
- **오류 메시지**: API 호출 실패 시 상세한 오류 메시지 제공
- **자동 갱신**: 30초 간격으로 자동 상태 확인 (옵션)
- **수동 새로고침**: 새로고침 버튼으로 즉시 상태 확인

## 🚀 설치 및 실행

### 요구사항
- Python 3.8+
- MySQL 데이터베이스
- Gemini AI API 키
- 포트원 결제 API 키

### 설치
```bash
pip install -r requirements.txt
```

### 환경변수 설정 (.env)
```
SECRET_KEY=your-secret-key
DB_HOST=your-db-host
DB_USER=your-db-user
DB_PASSWORD=your-db-password
GEMINI_API_KEY=your-gemini-api-key
PORTONE_STORE_ID=your-portone-store-id
PORTONE_API_SECRET=your-portone-api-secret
# 단건 결제(크레딧 구매) 채널키
PORTONE_CHANNEL_KEY=your-oneoff-channel-key
# 정기결제(빌링) 채널키 및 토스페이먼츠 MID
PORTONE_BILLING_CHANNEL_KEY=channel-key-71e6a202-3f10-4b99-a63c-b4b269cceeb8
PORTONE_TOSSPAYMENTS_MID=bill_im_ss69up

# 이메일 발송 설정 (필수)
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-app-password  # Gmail 앱 비밀번호 사용 권장
SENDER_EMAIL=noreply@yourdomain.com
SUPPORT_EMAIL=support@yourdomain.com
```

### 데이터베이스 초기화
```bash
python init_db.py
```

### 구독 플랜 데이터 초기화

데이터베이스에 초기 구독 플랜 데이터를 삽입하려면 SQL 스크립트를 실행하세요:

```bash
# MySQL 클라이언트로 직접 실행
mysql -h [호스트] -u [사용자명] -p [데이터베이스명] < insert_subscription_plans.sql

# 또는 MySQL 클라이언트 내에서
source insert_subscription_plans.sql;
```

이 스크립트는 다음 6개의 기본 플랜을 생성합니다:
- 원고만 플랜: 30건, 60건, 90건
- 프리미엄 플랜: 30건, 60건, 100건

**참고**: 관리자 페이지에서 플랜을 직접 추가/수정/삭제할 수 있으므로, 초기 데이터 삽입 후에는 관리자 페이지를 통해 관리하는 것을 권장합니다.
이 스크립트는 기존 하드코딩된 6개 플랜 데이터(원고만 30/60/90건, 프리미엄 30/60/90건)를 DB에 삽입합니다.
기존 플랜이 있으면 업데이트 여부를 확인합니다.

### 실행
```bash
python app.py
```

## 📧 이메일 설정 가이드

### Gmail 사용 시 (권장)

1. **Google 계정 2단계 인증 활성화**
   - Google 계정 설정 → 보안 → 2단계 인증 활성화

2. **앱 비밀번호 생성**
   - Google 계정 → 보안 → 앱 비밀번호
   - 앱 선택: "메일", 기기 선택: "기타(사용자 설정 이름)"
   - 생성된 16자리 비밀번호를 `SMTP_PASSWORD`에 사용

3. **환경변수 설정**
   ```
   SMTP_SERVER=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USER=your-email@gmail.com
   SMTP_PASSWORD=abcd efgh ijkl mnop  # 앱 비밀번호
   ```

### 이메일 발송 실패 원인

1. **환경 변수 미설정**: `SMTP_USER`, `SMTP_PASSWORD` 확인
2. **Gmail 보안 설정**: 앱 비밀번호 사용 필수
3. **방화벽/포트 차단**: 587 포트 열려있는지 확인
4. **스팸 필터**: SPF/DKIM/DMARC 설정 권장
5. **AWS EC2**: 25, 587 포트 제한 해제 요청 필요할 수 있음

### 이메일 발송 테스트

```python
from app.utils.email_utils import send_simple_email

# 테스트 이메일 발송
result = send_simple_email(
    to_email="test@example.com",
    subject="테스트 메일",
    body="이메일 발송 테스트입니다."
)
print(f"발송 결과: {'성공' if result else '실패'}")
```

## 📈 시스템 아키텍처

- **프론트엔드**: Jinja2 템플릿 + TailwindCSS
- **백엔드**: Flask + SQLAlchemy
- **데이터베이스**: MySQL (AWS RDS)
- **이메일**: SMTP (Gmail 앱 비밀번호 권장)
- **AI 엔진**: 
  - **제목 생성 (메인)**: Claude Sonnet 4.5
  - **제목 생성 (폴백)**: Gemini 3 Flash Preview (thinking_level: MEDIUM, temp: 1.3)
  - **본문 생성**: Gemini 3 Pro Preview (thinking_level: HIGH, temp: 1.3)
  - **이미지 프롬프트 생성 (플레이스홀더 기반)**: Gemini 3 Pro Preview (thinking_level: HIGH, temp: 1.1)
  - **이미지 프롬프트 생성 (기본)**: Gemini 3 Pro Preview (thinking_level: HIGH, temp: 1.1)
  - **이미지 생성 (일반)**: Gemini 3 Pro Image Preview (해상도: 1K, 비율: 16:9, temp: 0.4, top_p: 0.95)
  - **원장님 사진 합성 판정**: Gemini 2.5 Flash (temp: 0.1)
  - **원장님 이미지 합성**: Gemini 3 Pro Image Preview (해상도: 1K, temp: 0, top_p: 0)
  - **영상/GIF 생성**: Sora 2 (우선) → Veo 2.0 (폴백)
- **결제**: 포트원 V2 (토스페이먼츠)
- **파일 저장**: 로컬 스토리지
- **팝업**: 전역 JS 로더(notice_popup.js) + 관리자 CRUD

## 📝 라이선스

이 프로젝트는 비공개 소프트웨어입니다.
