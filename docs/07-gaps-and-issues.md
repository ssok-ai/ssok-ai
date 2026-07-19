# 07. 미구현 · 불완전 · 이슈 총정리

리팩토링 시 "고칠 것/버릴 것/새로 만들 것"의 근거 목록. 심각도순.

## 🔴 치명 — 보안

| # | 이슈 | 위치 |
|---|---|---|
| 1 | **DB 비밀번호 평문 커밋** (운영 RDS) | `config.py:16`, `run_aws.py:27`, `aws_rds_setup.py`, `fix_charset.py`, `fix_db_connection.py` |
| 2 | **포트원 API Secret·채널키·MID 하드코딩 fallback** + 기동 시 로그 출력 | `config.py:59~66`, `payments/routes.py:26~40` |
| 3 | **SSH 개인키 커밋** | `alzal_blog.ppk` (PuTTY RSA, EC2 접속용 추정) |
| 4 | **OpenAI API 키 평문** | `sora_video_test.py:46` |
| 5 | **RapidAPI 키 평문** — 테스트 파일 + **프로덕션 코드 기본값** | `test_yt_rapidapi.py:7`, `ai_generator.py:2196, 2320` |
| 6 | GA 측정 프로토콜 API 시크릿 평문 | `트래킹 소스.md` |
| 7 | **웹훅 서명 검증 주석 처리** — 위조 웹훅으로 구독 상태 조작 가능 | `payments/routes.py:591~592` |
| 8 | **빌링키 무검증 신뢰** — 실사용 경로가 클라이언트 제공 billing_key를 포트원 확인 없이 저장 | `payments/routes.py:122~164` |
| 9 | **크레딧 이중 지급 가능** — confirm/success 경로에 payment_id 중복 지급 방지 없음 | `payments/routes.py:714, 775` |
| 10 | `SECRET_KEY` 취약 기본값 | `config.py:8` |
| 11 | 초대코드 소스 하드코딩 (회전 불가) | `auth/routes.py:116` |
| 12 | username/email 존재 여부 열거 가능한 공개 API | `auth/routes.py:435~459` |

> ※ 위 시크릿들은 git 히스토리에도 남아 있으므로, 새 저장소(git.pull.codes)로 이관한 현재 **전부 폐기·재발급이 정석**이다.

## 🟠 미구현 (설계·모델만 존재하거나 완전 부재)

| # | 기능 | 상태 |
|---|---|---|
| 1 | **환불/결제취소** | 포트원 cancel API 호출 코드 전무. 크레딧 회수도 없음. 정책 페이지만 존재 |
| 2 | **갱신 실패 재시도·사용자 알림** | 실패 시 `payment_failed` 방치. 설계문서(프로모션_전체플로우.md:313~317)에는 명시 |
| 3 | **마케팅 트래킹** (GA4/GTM/Clarity/네이버/UTM) | 스니펫 메모만 존재, 템플릿 미삽입 — 전부 미설치 |
| 4 | **AI 콘텐츠 → 블로그 발행** | AIGeneratedContent와 Post 간 연결 기능 없음 |
| 5 | **댓글 모더레이션** | `is_approved` 컬럼 존재하나 항상 True + 관리 라우트 없음 |
| 6 | **회원 승인 프로세스** | 초대코드 통과 시 무조건 approved → pending 생성 경로 없음. admin 승인/거부·로그인 pending 게이트는 도달 불가 코드 |
| 7 | 탈퇴 시 재가입 방지 | email/username 무효화 주석으로만 존재 (`auth/routes.py:819~820`) |
| 8 | 프로모션 expired/revoked 상태 전환 | 값만 정의, 전환 로직 없음 |
| 9 | 프로모션 별도 버킷 source (promotion_initial/monthly/unlimited) | 설계문서에만 존재. 무제한 이용권은 감사 기록조차 없음 |
| 10 | 티켓 category/priority 저장 | 폼→메일로만 전달, DB 컬럼 없음 |
| 11 | AIWriterPrompt 생성/삭제 관리 UI | 수정만 가능 |
| 12 | 결제 관련 템플릿 3종 | `billing_key_fail.html`, `subscription_success.html`, `subscription_fail.html` **파일 부재** → 해당 라우트 호출 시 500 (`payments/routes.py:1034,1039,1045`) |
| 13 | 구독 플랜 시드 | `insert_subscription_plans.sql` 파일 부재 (README에는 안내됨) |
| 14 | 이메일 알림 (결제 성공/실패, 크레딧 만료 임박) | 전무 |

## 🟡 구조적 한계 (스케일/운영)

| # | 이슈 | 영향 |
|---|---|---|
| 1 | **인메모리 진행률 + 스레드 기반 비동기** | 멀티워커/재시작 시 진행률 유실, 수평 확장 불가 |
| 2 | **스케줄러 중복 방지가 프로세스 로컬** | gunicorn 멀티워커 시 **중복 결제** 위험 (`subscription_scheduler.py:164~170`) |
| 3 | `migrations/` 미커밋 (.gitignore 배제) | 스키마 변경 추적 불가. 운영 DB에 alembic_version만 존재 |
| 4 | `app.run()` 개발서버로 운영 구동 | WSGI/프로세스 관리 부재 (`run_aws.py`) |
| 5 | 시간 기준 혼용: `SELECT NOW()`(DB) vs `datetime.utcnow()`(앱) | TZ 불일치 시 만료/갱신 판정 오류 (`credits.py:16` vs `:154`) |
| 6 | `users.credits` Integer 캐시 vs 0.1 크레딧 | 반올림 표시 오차 |
| 7 | `credit_transactions.amount` — 운영 DB int(11) vs 모델 Float | 소수 차감 기록 손실 가능성 (`sql.sql:129` vs `models.py:476`) |
| 8 | `MODEL_TEXT_PRO` 날짜스탬프 프리뷰 ID | 모델 폐기 시 본문 생성 전체 실패 (`openrouter_client.py:20`) |
| 9 | 파일 업로드가 CWD 의존 상대경로 (`os.path.join('app','static',...)`) + MIME/용량 검증 없음 | 실행 위치 따라 저장 실패 (`auth:137`, `blog:282,461`, `admin:1306`, `support:150`) |
| 10 | 콜레이션 혼재 (unicode_ci/general_ci/bin) | fix 스크립트별 기준 상이가 원인 |
| 11 | `blog.archive`의 func.year/month | MySQL 전용 (테스트 SQLite와 비호환) |
| 12 | step5 데이터를 step0_data['_step5']에 내장 | 스키마 부채 + 프론트 하위호환 분기 |
| 13 | Tailwind v4(사용자)/v3(관리자) CDN 혼용, 빌드 없음 | 런타임 컴파일 의존, 일관성 리스크 |

## ⚪ Dead code / 미사용

- `set_gemini_client()` — "무시됩니다" stub (`ai_generator.py:2543~2545`)
- `_save_image_to_file()` — 구버전 저장기, bytes 버전만 사용 (`:2413~2505`)
- `_generate_gif_from_youtube()` 단일 버전 ~400줄 — 다구간 버전만 호출됨 (`:1768~2167`)
- yt-dlp 경로 "정책상 비활성화" (`:1835~1836`)
- moviepy 폴백 — ffmpeg 성공 시 도달 불가 (`:2104~2148`)
- `billing-key/callback` 정식 검증 경로 — 실 클라이언트는 direct 사용 (`payments/routes.py:181`)
- `register`의 `if approval_status != 'approved'` 분기 — 항상 approved라 도달 불가 (`auth/routes.py:244~245`)
- 미사용 import (`payments/routes.py:8~9` base64, json 등)
- `gemini_image_gen_model_name` 정의만 하고 미사용 (`ai_generator.py:781`)

## 📄 문서 ↔ 코드 불일치

| 항목 | 문서 | 코드 |
|---|---|---|
| AI 모델 서술 | README "Gemini SDK, Claude Sonnet 4.5, Gemini 3 Pro" | OpenRouter 경유 `gemini-2.5-*`/`gemini-3.1-flash-image` (커밋 2f3bbda 이후) |
| migrations/ | README 트리에 상세 기재 | 실물 없음 |
| `insert_subscription_plans.sql`, `설치 매뉴얼 OK.md` | README에 언급 | 파일 없음 |
| GIF 비용 | 설계문서 1 / 성공페이지 UI 2 | 코드 1.0 |
| 업그레이드 프로모션 배수 | 문서 "미적용" | 코드 적용됨 |

## 기타 관찰

- 명시적 `TODO/FIXME` 태그는 코드에 없음 — 미완성은 "정책상 비활성", "임시", 주석 처리 형태로만 존재
- `ai_generator.py`에 광범위 예외 삼킴 ~93건 (`except Exception: pass` 다수) — 실패가 로그 없이 소실
- `#timeout 변경 금지` 주석과 함께 120초 타임아웃 고정 다수 — 운영 중 튜닝된 값으로 추정 (보존 고려)
- support 블루프린트 등록 실패를 try/except로 무시 (`__init__.py:64~68`) — 초기 도입기 방어 코드
