# 06. 결제 / 구독 / 크레딧 / 프로모션

핵심 파일: `app/payments/routes.py`(1,000+줄), `app/utils/credits.py`, `app/utils/promotions.py`, `app/utils/subscription_scheduler.py`

## 포트원(PortOne) V2 연동

- 결제대행: **토스페이먼츠** (PortOne V2 채널 경유)
- REST: `https://api.portone.io`, 인증 `Authorization: PortOne {API_SECRET}` (`routes.py:66~75`)
- 클라이언트: `https://cdn.portone.io/v2/browser-sdk.js` (`pricing.html:726`)
- 채널 2개: 단건결제용 `PORTONE_CHANNEL_KEY` / 정기결제(빌링키)용 `PORTONE_BILLING_CHANNEL_KEY`
- ⚠️ store_id, API secret, 채널키, MID 전부 `config.py:59~66` + `routes.py:26~33`에 **실제값 하드코딩 fallback**, 기동 시 로그에 일부 출력

## 단건결제 — 크레딧 구매 (1크레딧 = 2,900원, `routes.py:43`)

```
① POST /payments/credits/purchase/prepare  :687
     payment_id = credit_{uuid} 생성, 금액 반환 (DB 저장 없음)
② 클라이언트: PortOne.requestPayment(CARD)  pricing.html:1626~1665
③ POST /payments/credits/purchase/confirm  :714
     포트원 조회 → status==PAID AND amount.paid==수량×2900 검증 :743
     → add_credit_bucket(source='purchase', 30일)
③' GET /payments/credits/purchase/success  :775  (리다이렉트 백업 경로, 동일 지급 로직 중복)
```

⚠️ **confirm/success 어느 쪽에도 payment_id 기존 지급 여부 체크가 없어 이중 지급 가능** (버킷 reference_id에 payment_id를 넣기만 하고 조회하지 않음).

## 정기결제 — 구독

```
① POST /payments/subscribe  :77            billing_{user_id}_{uuid} 발급
② 클라이언트: PortOne.requestIssueBillingKey(CARD)  pricing.html:1352
③ 빌링 프로파일 생성 — 경로 2개 병존:
     /billing-key/direct   :122  ← 실사용. 클라이언트가 준 billing_key를 검증 없이 신뢰 ⚠️
     /billing-key/callback :181  ← 정식(포트원 ISSUED 검증) 경로지만 사실상 미사용
④ POST /payments/subscription/create  :270
     첫 결제 즉시 실행(빌링키 결제) → paidAt 확인
     → Subscription(active, next_billing_at=+30일)
     → 월 크레딧 지급 (프로모션 배수 적용 :410~467)
```

- **업그레이드** `POST /payments/upgrade` (`:834`): 차액만 즉시 결제. 플랜 레벨 = `(premium이면 +1000) + credits` (`:869~888`), 다운그레이드 차단
- **취소** (`:485`): DB `cancelled`만 — 포트원 빌링키 해지 미호출. next_billing_at까지 이용
- **재활성화** (`:526`): 만료 전이면 active 복구
- **환불: 전무** — 포트원 cancel API 호출 코드가 리포에 하나도 없음. 환불 정책 페이지(refund.html)만 존재

## 웹훅 (`POST /payments/webhook`, `:585`)

- ⚠️ **서명 검증이 주석 처리됨** (`:591~592`) — 위조 웹훅으로 구독 상태 조작 가능
- `Transaction.Paid` → 구독 active. `renew_` 접두 payment_id일 때만 크레딧 지급(스케줄러 누락 백업). **여기엔 reference_id 중복 체크 있음** (`:612~620`)
- `Transaction.Failed` → `payment_failed`

## 자동 갱신 스케줄러 (`subscription_scheduler.py`, 5분 간격)

- 대상: `status=active` AND 빌링프로파일 active AND `next_billing_at <= NOW()`, 20건씩
- 성공: `next_billing_at += 30일` + 크레딧 지급(월간 프로모션 배수)
- 실패: `payment_failed`로 전환 후 **방치** — 재시도 없음, 사용자 알림 없음 (설계문서에는 있으나 미구현)
- 중복 방지: 프로세스 로컬 `_in_progress_ids` set — **멀티워커 시 무효, DB 락 없음 → 중복 결제 위험**

## 구독 플랜

- **완전 DB 동적** (`subscription_plans`) — 코드/시드에 플랜 데이터 없음. 관리자 UI로만 CRUD
- README가 안내하는 `insert_subscription_plans.sql`은 **파일 자체가 없음**
- 체계(설계): 원고만(text_only)/프리미엄(premium) × 30/60/90~100건. `pricing.html:994`에 premium 100건 = 229,000원 fallback 하드코딩
- `credits` 필드를 `post_count`로도 매핑 (하위호환, `routes.py:57`)

## 크레딧 시스템 (`credits.py`)

- **버킷 단위 지급** (기본 30일 만료), `users.credits`는 반올림 정수 캐시
- **FIFO 차감**: 만료임박순(`expires_at ASC, id ASC`), 부족 시 `INSUFFICIENT_CREDITS`
- **무제한 이용권**: `User.unlimited_until` — GIF 제외 차감 면제(amount=0 트랜잭션만 기록)
- 만료는 조회/지급/차감 시 lazy 처리 (별도 배치 없음)
- 모든 변동에 `CreditTransaction` 감사 기록

### reason 카탈로그 (README:225~227)
`signup_bonus`, `approval_bonus`, `admin_grant`, `purchase_grant`, `subscription_grant`, `subscription_first_month_bonus`, `subscription_renewal_grant`, `subscription_upgrade_grant`, `usage`(feature: ai_writer_generate_or_regenerate / image_regeneration / gif_generation)

## 프로모션 시스템

### 혜택 구조 (`Promotion` 모델)
| 종류 | 필드 | 적용 시점 |
|---|---|---|
| 즉시 크레딧 | `immediate_credits` | 코드 적용 즉시 (30일 버킷, source=promotion_immediate) |
| 무제한 이용권 | `immediate_unlimited_days` | 즉시 — `user.unlimited_until`만 갱신 (⚠️ 버킷/트랜잭션 기록 없음 — 감사 추적 불가) |
| 첫 결제 크레딧 2배 | `double_initial_credits` | 구독 첫 결제 |
| 첫 결제 기간 2배 | `double_initial_period` | 버킷 days_valid = 30×2 (`routes.py:416,419`) |
| 월간 크레딧 2배 | `double_monthly_credits` + `double_months` | 갱신 시 (스케줄러/웹훅), N개월 카운트 제어 |

### 플로우
- 발급: 회원가입 시(`auth/routes.py:200~229`) 또는 `/apply-promo`. **계정당 활성 1개 제한**
- 배수 적용: 첫 결제(`routes.py:410~455`, 이후 `mark_initial_bonus_used`), 갱신(`scheduler:107~127`), 업그레이드 차액에도 적용(`routes.py:944~989` — ⚠️ 설계문서 "미적용"과 상충, monthly count까지 증가)

### 설계 문서(프로모션_전체플로우.md) vs 구현 차이
1. 문서의 `promotion_initial`/`promotion_monthly`/`promotion_unlimited` 별도 버킷 source — **미구현** (배수를 subscription_grant 버킷에 합산)
2. 무제한 이용권 감사 기록 — 미구현
3. 갱신 경로에는 기간 배수(period_multiplier) 개념 없음 (첫 결제 전용)
4. `UserPromotion.status`의 expired/revoked — **전환 로직 없음**, 사실상 영구 active
5. 업그레이드 배수 적용 여부 — 문서와 코드 상충 (코드는 적용)

## 마케팅 트래킹 (`트래킹 소스.md`)

네이버 웹로그, GA4(G-XSWQXFKGFE), GTM(GTM-54GLCKKJ), MS Clarity 스니펫이 메모돼 있으나 **템플릿 어디에도 삽입돼 있지 않음 — 전부 미구현**. UTM 파싱/저장 로직도 없음. base.html에는 naver-site-verification 메타만 존재. (⚠️ GA 측정 프로토콜 API 시크릿이 문서에 평문 저장됨)

## 금액/비용 표기 불일치

- GIF 비용: 코드 **1.0** vs `credit_purchase_success.html:69` "2 크레딧" vs 설계문서 "1 크레딧" — 3자 불일치
- MRR/ARR: 활성 구독 amount 단순 합산 근사 (실결제 기준 아님, `admin/routes.py:912~916`)
- `test_payment` 특정 유저명에게만 다른 가격 라벨 노출하는 테스트 분기 (`pricing.html:7,30,619,650`)
