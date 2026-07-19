# 04. 데이터 모델

전부 단일 파일 `app/models.py` (22개 모델 + 연결 테이블 1개 = 23개 테이블).
운영 DB 덤프(`sql.sql`)의 AUTO_INCREMENT 기준 실데이터 규모: **users ≈265, credit_transactions ≈1,380, credit_buckets ≈345, ai_writer_sessions ≈215, email_verification_tokens ≈673**

## 도메인별 ERD

### 사용자/인증

```
User (users)  models.py:6
├─ username*ᵁ, email*ᵁ, password_hash, full_name, bio
├─ is_active, is_admin, is_email_verified
├─ credits (Int — 버킷 합계의 비정규화 캐시, 직접 수정 금지)
├─ approval_status (pending/approved/rejected)
├─ business_card_path (명함 이미지)
├─ unlimited_until (무제한 이용권 만료일)
└─ has_unlimited_access() :47

EmailVerificationToken :70   user 1─N, token 24h
PasswordResetToken     :84   user 1─N, token 1h
```

### 블로그 콘텐츠

```
Category :97 ──1:N── Post :125 ──M:N(post_tags :195)── Tag :173
                      │ title, slugᵁ, content, excerpt, featured_image
                      │ is_published, is_featured, view_count, published_at
                      └──1:N── Comment :201 (is_approved, parent_id 자기참조 대댓글)
```

### AI

```
AIWriterPrompt :236          ★ 프롬프트가 DB에 있음 (코드에 없음)
├─ name, type(title/system_title/content/system_content/system_content_informational/image)
├─ template, variables(JSON), is_active
└─ 시드: init_ai_writer.py (image 타입은 is_active=False)

AIWriterSession :265         위저드 입력 저장
├─ user_id, name, is_completed
├─ step0_data ~ step3_data (JSON)     ← step4/5 컬럼 없음!
│   └─ ⚠️ step5(원장사진)는 step0_data['_step5']에 내장 (ai_writer.py:70~73)
└──1:N── AIGeneratedContent :305
          ├─ request_data(JSON), titles(JSON), selected_title
          ├─ content (마크다운 원문 — HTML은 to_dict()에서 매번 렌더)
          ├─ images(JSON), status(pending/generating/completed/failed/deleted)
          ├─ task_idᵁ (백그라운드 스레드 추적), generation_time, error_message
          └─ 30일 후 자동 소프트 삭제 (content_cleanup)
```

### 결제/구독/크레딧

```
BillingProfile :376          결제수단 (빌링키)
├─ provider(tosspayments), channel_key, mid, customer_id
├─ billing_keyᵁ, status(active/inactive/expired)
└──1:N── Subscription :413
          ├─ plan_code, plan_name, amount, currency(KRW)
          ├─ payment_id, status(active/paused/cancelled/expired/payment_failed)
          └─ next_billing_at (+30일 고정 주기)

SubscriptionPlan :770        플랜 마스터 (DB 완전 동적 — 코드에 시드 없음!)
├─ plan_codeᵁ, plan_type(text_only/premium/custom)
├─ amount, credits, trial_price, msrp_price, per_unit_price
└─ features(JSON), display_order, is_active

CreditBucket :488            크레딧 실체 (버킷 단위)
├─ source(signup_bonus/approval_bonus/admin_grant/purchase/subscription/promotion_immediate...)
├─ reference_id (payment_id 등 — 웹훅 중복지급 방지에 사용)
├─ amount_total(Float), amount_used(Float), expires_at(기본 30일), status(active/expired)
└─ remaining()

CreditTransaction :470       감사 로그 (지급 +, 차감 -)
├─ amount(Float — 소수 허용), reason, details(JSON)
└─ admin_id (관리자 지급 시)
```

### 프로모션

```
Promotion :600
├─ codeᵁ, active, start_at/end_at, usage_limit(NULL=무제한)
├─ 즉시혜택: immediate_credits, immediate_unlimited_days
├─ 배수정책: double_initial_credits, double_initial_period,
│            double_monthly_credits, double_months(NULL=무제한)
└─ is_valid() :632

UserPromotion :675           계정당 활성 1개 제한
├─ status(active/expired/revoked ← 전환 로직 미구현, 사실상 영구 active)
├─ initial_bonus_applied, monthly_bonus_applied_count, last_billing_bonus_at
└─ can_apply_monthly_bonus() :697
```

### 지원/시스템

```
SupportArticle :518   FAQ/헬프 문서 (slugᵁ, is_published)
SupportTicket :545    문의 티켓 (status: open/pending/closed)
│                     ⚠️ category/priority 컬럼 없음 — 폼에서 받아 메일로만 전달
└──1:N── SupportTicketComment :575 (is_admin 플래그)

SystemSetting :456    key-value 저장 (default_signup_credits 등)
PopupNotice :726      팝업 공지 (priority, start_at/end_at, is_currently_active())
```

## 크레딧 데이터 흐름 (핵심 불변식)

```
지급: add_credit_bucket() → CreditBucket 생성 + users.credits 동기화 + CreditTransaction(+)
차감: deduct_credits()    → 만료임박순(FIFO) 버킷 소진 + 동기화 + CreditTransaction(-)
                            └ 무제한 이용권 보유 시 GIF 제외 amount=0 기록만
조회: get_available_credits() → 만료 버킷 lazy 처리 + users.credits 재계산
```

- `users.credits`는 **Integer 캐시** — 버킷 합계를 `int(round())` → 0.1 크레딧 차감 시 표시 오차 발생 가능
- 만료 처리는 배치가 아니라 조회/지급/차감 시점의 lazy 처리 (관리자에 수동 일괄 만료 API 별도 존재)
- 시간 기준이 `SELECT NOW()`(DB 시간)와 `datetime.utcnow()`(앱)로 **혼용** — TZ 불일치 시 만료 판정 오류 소지 (`credits.py:16` vs `:154`)

## sql.sql (운영 덤프) vs models.py 불일치

| # | 항목 | sql.sql | models.py | 영향 |
|---|---|---|---|---|
| 1 | `credit_transactions.amount` | **int(11)** (`sql.sql:129`) | **Float** (`models.py:476`) | 0.1 크레딧 기록 시 소수 손실 가능 — 운영 DB 실타입 확인 필수 |
| 2 | `credit_buckets.amount_*` | decimal(10,3) | Float | 호환되나 표현 상이 |
| 3 | `users.unlimited_until` | 별도 ALTER로 추가 (`sql.sql:330`) | 컬럼 정의 | 마이그레이션 히스토리 흔적 |
| 4 | `ai_writer_sessions.step0_data` | 마지막 컬럼(후기 추가), utf8mb4_bin | 정의 순서상 첫 step | 후기 도입 흔적 |
| 5 | `alembic_version` 테이블 | 존재 | 없음(정상) | 과거 Alembic 운영 증거 — 스크립트는 미커밋 |
| 6 | 방언 | MariaDB 흔적(`json_valid` CHECK, `int(11)`, `current_timestamp()`) | MySQL 가정 | 실제 엔진 MariaDB일 가능성 |
| 7 | 콜레이션 | unicode_ci / general_ci / bin **혼재** | — | fix 스크립트별 기준 상이가 원인 |

## 스키마 관리 현황 (리팩토링 전 반드시 인지)

- `migrations/` **미커밋** (.gitignore로 배제). README에는 존재하는 것으로 기재 — 문서와 실물 불일치
- 정식 부트스트랩 진입점 없음: `init_db.py`(블로그 샘플) / `init_ai_writer.py`(프롬프트 5종+testuser) / `init_payments.py`(create_all만) 가 각자 `db.create_all()` 호출
- **시드 없는 모델**: SubscriptionPlan(README가 안내하는 `insert_subscription_plans.sql` 파일 자체가 없음), Promotion, PopupNotice, SupportArticle, SystemSetting → 전부 관리자 UI 수동 등록 의존
- `init_db.py`의 admin 계정은 `approval_status`/`is_email_verified` 미설정 → 생성 직후 로그인 불가 가능성
- `email_verification.py:11~60`에 raw SQL로 컬럼/테이블을 보장하는 부트스트랩 함수 존재 — 마이그레이션 체계 부재의 방증
