# 08. 리팩토링 노트 — 보존할 자산과 권고

새 프로젝트(`/Users/hanvit/dev/project/alzalai/alzal-ai`) 설계 시 참고.

## 🏆 반드시 보존해야 할 자산 (돈 주고도 못 사는 것)

### 1. 프롬프트 — 특히 **DB에만 있는 것**
- **`ai_writer_prompts` 테이블의 프롬프트 전문은 코드에 없다.** 운영 DB에서 즉시 백업할 것:
  ```bash
  python scripts/print_ai_writer_prompts.py   # 조회 스크립트 이미 존재
  # 또는 mysqldump alzal_blog ai_writer_prompts
  ```
  type: `title`, `system_title`, `content`, `system_content`, `system_content_informational` (+비활성 `image`)
- 코드 내장 프롬프트 규칙 ([05 문서](05-ai-pipeline.md) 참조): 한국인 강제, 이미지 글자 금지, 얼굴 노출 제어, 의료법 8규칙, 면책 HTML, 자동채움 요약 프롬프트
- **온도 설계**: 제목 0.7 / 본문 1.3 / 이미지프롬프트 1.1 / 판정 0.1 / 이미지 0.4
- **구조 다양성 랜덤 주입** (7종 형식) — 반복 생성 시 패턴 중복 방지 노하우

### 2. 파이프라인 인터페이스 규약
- `[IMAGE:설명]` 플레이스홀더 규약 (본문↔이미지 핵심 인터페이스)
- 제목 `{titles:[5]}` JSON schema + 텍스트 파서 폴백
- 단계별 즉시 커밋 → 폴링이 부분 결과를 보는 UX (사용자 체감 속도)
- 병렬화 구조: GIF는 요청 즉시 / 이미지는 본문 직후 스레드 분기

### 3. 도메인 규칙
- 크레딧 버킷 FIFO + 30일 만료 + 감사 트랜잭션 설계 (사상 자체는 견고)
- 무제한 이용권의 GIF 예외 (원가 방어 — Sora/Veo 비용)
- GIF 접근 가드: 구독자/단건결제자만
- 플랜 레벨 계산 + 다운그레이드 차단 규칙
- 프로모션 배수 정책 (첫 결제 2배/기간 2배/월간 2배 N개월)
- 의료법 준수 로직 (MEDICAL_KEYWORDS 트리거 + 면책 부착)
- 크레딧 소모율: 생성 1.0 / 이미지 재생성 0.1 / GIF 1.0, 1크레딧=2,900원

### 4. 운영에서 검증된 값
- RDS 엔진 옵션 (pool_recycle 120s, pre_ping 등 — 실제 장애 대응 흔적)
- `#timeout 변경 금지` 120초 타임아웃들 (RapidAPI/ffmpeg)
- ffmpeg 원격 스트리밍 컷 → 로컬 다운로드 폴백 순서
- Sora 길이 4/8/12초 보정, 해상도 크롭 로직
- 네이버 블로그 URL 정규화 (`_normalize_naver_blog_url`)
- utf8mb4 강제 설정 체계 (한글 깨짐 재발 방지)

### 5. 데이터 (운영 DB)
- 사용자 ~265명, 크레딧/구독/프로모션 실데이터 — 마이그레이션 계획 필요
- AIWriterSession의 위저드 입력(step0~3 JSON) — 사용자 자산
- SubscriptionPlan / Promotion / SupportArticle / PopupNotice / SystemSetting — **시드 스크립트가 없으므로 DB가 유일한 원본**

## 🔧 아키텍처 교체 권고 (우선순위순)

1. **시크릿 전면 재발급 + 환경변수/시크릿 매니저 일원화**
   - 기존 git 히스토리에 DB 비번·포트원 시크릿·API 키·SSH 키가 전부 남아 있음 → 새 저장소로 옮겨도 **재발급이 유일한 해법**
2. **비동기: threading → 잡 큐(Celery/RQ) 또는 DB 기반 잡 + 진행률 영속화**
   - 현 구조는 단일 프로세스 전제. 진행률 인메모리, 스케줄러 중복 실행 시 중복 결제
3. **결제 무결성**: 웹훅 서명 검증, payment_id 멱등성(중복 지급 방지), 빌링키 서버 검증(callback 경로 방식), 환불 API
4. **스키마 관리**: Alembic 마이그레이션을 저장소에 커밋, 시드 스크립트 정식화 (플랜/프롬프트/설정 포함)
5. **시간 일원화**: UTC(또는 KST) 단일 기준 + timezone-aware datetime
6. **크레딧 정밀도**: `users.credits` 캐시를 Decimal로 하거나 버킷 합계 조회로 대체
7. **WSGI 서버 + 프로세스 관리** (gunicorn/systemd), 스케줄러는 웹 프로세스에서 분리
8. **프론트 빌드 파이프라인** (Tailwind 단일 버전 빌드), `ai_writer.js` 2,186줄 분리
9. **모델 ID 핀 제거**: `gemini-2.5-pro-preview-05-06` 같은 날짜스탬프 ID를 설정으로 외부화 + 폴백 체인

## ✂️ 새 프로젝트에서 버려도 되는 것

- Dead code 일체 ([07 문서](07-gaps-and-issues.md) ⚪ 섹션): 구버전 GIF 함수 ~400줄, yt-dlp 경로, moviepy 폴백, set_gemini_client, billing-key/callback(방식은 채택하되 현 코드), 승인 프로세스 도달불가 분기
- `fix_charset.py`/`fix_db_connection.py` — 처음부터 utf8mb4로 만들면 불필요 (교훈만 계승)
- `email_verification.py`의 raw SQL 스키마 보장 함수 — 정식 마이그레이션으로 대체
- 테스트 스크립트의 하드코딩 키 (스크립트 자체도 재작성)
- `test_payment` 유저명 하드코딩 분기 (pricing.html)
- 트래킹 소스.md → 새 프로젝트에서는 템플릿에 정식 삽입으로 대체

## ❓ 리팩토링 전 결정이 필요한 열린 질문

1. **회원 승인 프로세스**: 무력화된 승인제(pending/approved)를 살릴 것인가, 초대코드제로 확정하고 제거할 것인가? (초대코드는 DB/환경변수로 이전 필요)
2. **AI 콘텐츠 → 블로그 발행**: 의도된 분리인가, 만들다 만 것인가? (서비스 방향: 외부 블로그용 원고 생성 도구 vs 자체 퍼블리싱 플랫폼)
3. **환불 플로우**: 정책 페이지만 있는 상태 — 법적으로 필요. 포트원 cancel + 크레딧 회수 설계 필요
4. **승인 보너스/approval_bonus**: 승인제 부활 여부에 종속
5. **댓글 모더레이션**: 블로그가 관리자 전용 마케팅 채널이면 댓글 기능 자체 축소 검토
6. **GIF 비용 표기**: 1크레딧(코드)로 통일할지 2크레딧(UI)이 의도였는지
7. **운영 DB 실 스키마 확인**: `credit_transactions.amount`가 int인지 — int면 지금까지 0.1 차감 기록이 손실됐을 수 있음
8. **구독 갱신 주기**: `+30일` 고정 (매월 같은 날짜 아님) — 유지할지 월 단위 앵커로 바꿀지

## 마이그레이션 체크리스트 (기존 → 신규)

- [ ] `ai_writer_prompts` 전문 백업 (최우선)
- [ ] 운영 DB 전체 덤프 + 실 스키마 타입 확인 (특히 credit_transactions.amount)
- [ ] 활성 구독·빌링키·크레딧 버킷 잔량 이관 계획 (빌링키는 포트원 customer 기준이므로 store 유지 시 재사용 가능한지 확인)
- [ ] 시크릿 전량 재발급 (RDS/포트원/OpenRouter/Anthropic/OpenAI/RapidAPI/Jina/SMTP/GA)
- [ ] `alzal_blog.ppk` 폐기, EC2 키 교체
- [ ] 생성 이미지(`/static/generated_images/`)·명함·업로드 파일 이관 (30일 만료 정책 고려)
- [ ] `ssokai.kr` DNS/쿠키 도메인 전환 계획
- [ ] 트래킹 태그 정식 설치 (GA4/GTM/Clarity/네이버 — 새 템플릿에)
