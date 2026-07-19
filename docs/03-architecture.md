# 03. 기술 아키텍처

## 스택 요약

| 계층 | 기술 |
|---|---|
| 웹 프레임워크 | Flask 2.3 (앱 팩토리 + 블루프린트 6개) |
| ORM/DB | Flask-SQLAlchemy + PyMySQL → AWS RDS MySQL(실제는 MariaDB 방언 흔적), utf8mb4 |
| 인증 | Flask-Login (세션 기반) |
| LLM | **OpenRouter 단일 게이트웨이** (텍스트/이미지) + Anthropic 직접(제목 1차) + OpenAI Sora / Google Veo (영상) |
| 비동기 | 태스크 큐 없음 — raw `threading.Thread` + 인메모리 진행률 + 클라이언트 폴링 |
| 프론트 | Jinja2 + TailwindCSS CDN(빌드 없음) + vanilla JS, 관리자는 Chart.js/Summernote/jQuery |
| 결제 | 포트원(PortOne) V2 + 토스페이먼츠 |
| 배포 | AWS EC2(추정) + RDS(서울), `app.run()` 개발서버로 구동 (WSGI 서버 없음) |

## 앱 구성 (`app/__init__.py::create_app`)

```
create_app(config_name)
├─ config 로드 (development/production/testing, config.py)
├─ JSON 한글 설정 (ensure_ascii=False)
├─ db/migrate/login_manager 초기화
├─ 블루프린트 등록
│   ├─ main      /            랜딩·가격·검색·약관·팝업공지API
│   ├─ auth      /auth        인증·회원
│   ├─ blog      /blog        블로그 CRUD·댓글
│   ├─ ai_writer /blog        AI 작성기 (blog/ai_writer.py, 자체 라우트)
│   ├─ admin     /admin       백오피스
│   ├─ payments  /payments    결제·구독
│   └─ support   /support     헬프센터·티켓 (등록 실패 시 무시)
├─ set_app_instance(app)          ← AI 백그라운드 스레드용 앱 주입
├─ AI 콘텐츠 정리 스케줄러 시작    (1시간 간격, 30일 만료)
├─ 구독 자동갱신 스케줄러 시작     (5분 간격)
├─ 마크다운 Jinja 필터 등록
├─ www 강제 301 리다이렉트 (BASE_DOMAIN + FORCE_WWW_REDIRECT)
└─ DB 문자셋 SET NAMES utf8mb4 초기화
```

## 비동기 처리 아키텍처 (핵심 제약)

```
POST /blog/api/generate
  → AIGeneratedContent(status=pending, task_id=uuid) 생성
  → threading.Thread(daemon) 시작 ──────────────┐
  → task_id 반환                                │
                                                ▼
프론트: 2초 폴링                     _generate_content_background
GET /blog/api/status/<task_id>        ├─ (스레드) 유튜브 GIF 병렬
  ← DB status + 인메모리 진행률       ├─ 제목 생성 → 커밋
                                      ├─ 본문 생성 → 커밋 (부분 결과 노출)
                                      ├─ (스레드) 이미지 병렬 (내부 ThreadPoolExecutor 최대 10)
                                      ├─ join → 플레이스홀더 치환
                                      └─ 완료 + 크레딧 차감 1.0
```

- 진행률은 **인메모리 dict** `generation_progress` (`ai_generator.py:30`) — 재시작/멀티워커에서 유실. DB에는 status(pending/generating/completed/failed)만.
- 백그라운드 스레드는 요청 컨텍스트가 없으므로 `set_app_instance(app)`로 주입받은 앱의 `app_context()`를 push (`ai_generator.py:2547~2553`).
- 9단계 진행 스텝: `request → title → prompt → content → youtube_gif → image_prompt → images → embed_images → finalize` (`ai_generator.py:35~45`)

**→ 이 구조 전체가 단일 프로세스 가정.** gunicorn 멀티워커로 전환하는 순간 진행률 조회 실패 + 스케줄러 중복 실행(중복 결제 위험)이 발생한다. 리팩토링 시 최우선 교체 대상 (Celery/RQ/DB 기반 잡 등).

## 백그라운드 스케줄러 2종 (둘 다 데몬 스레드)

| 스케줄러 | 주기 | 동작 | 제약 |
|---|---|---|---|
| AI 콘텐츠 정리 (`content_cleanup.py`) | 1시간 | 30일 경과 콘텐츠 소프트 삭제 + 이미지 물리 삭제 | `_scheduler_started` 프로세스 플래그 — 워커별 중복 기동 |
| 구독 갱신 (`subscription_scheduler.py`) | 5분 | `next_billing_at` 도래 구독 20건씩 빌링키 결제 → +30일, 크레딧 지급 | 중복 방지가 프로세스 로컬 set — **멀티워커 시 중복 결제 위험**, 실패 재시도 없음 |

## 외부 API 의존성

| 서비스 | 용도 | 키 |
|---|---|---|
| **OpenRouter** | 모든 텍스트/이미지 생성 게이트웨이 (`openrouter_client.py`) | `OPENROUTER_API_KEY` (필수) |
| Anthropic | 제목 1차 생성 (claude-sonnet-4-5, OpenRouter 폴백 있음) | `ANTHROPIC_API_KEY` |
| OpenAI | Sora 2 영상 생성 (이미지→GIF 1순위) | OpenAI 키 |
| Google | Veo 2.0 영상 (2순위 폴백) | `GEMINI_API_KEY` (Veo 전용) |
| RapidAPI | 유튜브 자막 추출(자동채움) + 720p 영상 다운로드(GIF 소스) | `RAPIDAPI_KEY`, `RAPIDAPI_KEY_VIDEO_DOWN` |
| Jina Reader | 네이버 블로그 크롤링(자동채움) | `JINA_READER_API_KEY` |
| PortOne V2 | 결제 (REST api.portone.io + browser SDK) | store_id/secret/채널키 2종 |
| SMTP (Gmail) | 트랜잭션 메일 | SMTP_* |

관리자 `/admin/api/check-apis`가 이들 전부를 실호출로 헬스체크한다 (`admin/routes.py:2112~2356`).

## 인프라/배포

- **RDS**: `ap-northeast-2` (서울), MySQL/MariaDB, 엔진 옵션 튜닝(pool_size 10, recycle 120s, pre_ping) (`config.py:25~38`)
- **EC2 추정 근거**: `alzal_blog.ppk`(PuTTY SSH 개인키 — 커밋됨!), README의 "EC2 25/587 포트 제한 해제", `X-Forwarded-Proto` 참조(ALB/프록시 뒤 배치)
- **구동**: `run_aws.py` — production config + `app.run(0.0.0.0:5000, threaded=True)`. **gunicorn/nginx/systemd 설정 리포에 없음** (개발서버로 운영 중이거나 서버에만 존재)
- **도메인**: `BASE_DOMAIN=ssokai.kr` + `FORCE_WWW_REDIRECT` 시 비www→www 301, 쿠키 도메인 `.ssokai.kr` 공유
- **마이그레이션**: Flask-Migrate 구성 + `flask deploy` CLI는 있으나 **`migrations/` 폴더는 .gitignore로 배제되어 미커밋**. 운영 DB에 `alembic_version` 테이블 존재(스크립트는 서버에만). 실질 부트스트랩은 `init_db.py`/`init_ai_writer.py`/`init_payments.py`의 `db.create_all()` + `sql.sql`

## utf8mb4 / 한글 처리 (반복 이슈였던 흔적)

한글 깨짐이 실제 운영 이슈였고 다중 방어 장치가 쌓여 있다:
1. 연결 URI `?charset=utf8mb4&use_unicode=1` + connect_args
2. 앱 부팅 시 `SET NAMES utf8mb4` 강제 (`__init__.py:132~152`) + `flask init-charset` CLI
3. JSON 응답 `ensure_ascii=False`
4. 사후 복구 스크립트 `fix_charset.py` (전 테이블 CONVERT TO utf8mb4)
5. 단, 스크립트마다 콜레이션 기준이 달라(unicode_ci vs general_ci) 운영 DB에 콜레이션 혼재 발생 (→ [04 문서](04-data-model.md))

## 프론트엔드

- **Tailwind CDN 이원화**: 사용자 base.html은 v4 브라우저 빌드(`@tailwindcss/browser@4`), 관리자는 v3 Play CDN(`cdn.tailwindcss.com`) — 빌드 파이프라인 없음, 런타임 컴파일 의존
- **디자인 시스템** (`base.html:23~441` 인라인 CSS): 브랜드 오렌지 `--brand-primary:#ff5106`, neutral 스케일, glass-effect, 카드/버튼 컴포넌트 클래스, fadeInUp 등 애니메이션, 모바일 미디어쿼리(768/640/475px, 터치 타깃 48px+), Pretendard 폰트, Font Awesome 6
- **JS**: `ai_writer.js` (2,186줄 — 위저드/폴링/결과 렌더 전부), `notice_popup.js` (팝업 공지, localStorage+쿠키 7일 숨김)
- **에디터**: Summernote 0.8.20 + jQuery 3.7.1 (관리자 공지, 블로그 글쓰기)
- **차트**: Chart.js 4.4.0 (관리자 대시보드만)

## 설정/환경변수 (`config.py`)

필수: `OPENROUTER_API_KEY`, `SECRET_KEY`, `DB_*` 5종, SMTP 5종, `PORTONE_*` 5종
선택: `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`(Veo 전용), `RAPIDAPI_KEY`, `RAPIDAPI_KEY_VIDEO_DOWN`, `JINA_READER_API_KEY`, `BASE_DOMAIN`, `FORCE_WWW_REDIRECT`, `FLASK_CONFIG`, `PORT`, `SUPPORT_EMAIL`

⚠️ **모든 필수 키에 실제 운영값이 하드코딩 fallback으로 커밋되어 있음** — 상세는 [07 문서](07-gaps-and-issues.md).
