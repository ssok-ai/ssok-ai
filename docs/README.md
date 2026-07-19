# 쏙AI (alzal_blog) 분석 문서

> 2026-07-19 기준. `/Users/hanvit/dev/project/alzalai/alzal-ai` 리팩토링을 앞두고 기존 구현을 정밀 분석한 문서 모음.
> 코드 전수 분석(4개 영역 병렬 분석) 결과를 종합했으며, 모든 주장에 `파일:라인` 근거를 달았다.

## 문서 목록

| 문서 | 내용 |
|---|---|
| [01-service-overview.md](01-service-overview.md) | 서비스 정체성, 비즈니스 모델, 핵심 사용자 여정 |
| [02-features.md](02-features.md) | 전체 기능 인벤토리 (사용자 기능 / 관리자 기능) |
| [03-architecture.md](03-architecture.md) | 기술 아키텍처 — Flask 구조, 비동기 처리, 인프라/배포, 프론트엔드 |
| [04-data-model.md](04-data-model.md) | 데이터 모델 (23개 테이블 ERD), sql.sql과의 불일치 |
| [05-ai-pipeline.md](05-ai-pipeline.md) | AI 콘텐츠 생성 파이프라인 — 모델 호출, 프롬프트 자산, 이미지/GIF |
| [06-payments-credits.md](06-payments-credits.md) | 결제(포트원)/구독/크레딧/프로모션 시스템 |
| [07-gaps-and-issues.md](07-gaps-and-issues.md) | 미구현·불완전·설계-구현 격차·보안 이슈 총정리 |
| [08-refactoring-notes.md](08-refactoring-notes.md) | 리팩토링 시 반드시 보존할 자산과 개선 권고 |

## 30초 요약

**쏙AI**(ssokai.kr)는 **병원(의원) 원장 대상 AI 블로그 원고 자동 생성 SaaS**다.
"블로그 대행 2일 → 30초"가 핵심 가치 제안. 운영사는 주식회사 엘리트 마케팅.

- **제품 코어**: 6단계 위저드(브랜딩→주제→옵션→세부→유튜브GIF→원장사진)로 입력받아, LLM으로 제목 5개·본문·이미지 10장·GIF를 자동 생성. 의료법 준수 프롬프트가 핵심 도메인 자산.
- **수익 모델**: 크레딧(1건=1크레딧=2,900원 단건) + 월 구독(빌링키 정기결제, 포트원 V2/토스페이먼츠) + 프로모션(가입코드·배수혜택).
- **기술**: Flask 앱 팩토리 + 6개 블루프린트, MySQL(AWS RDS, utf8mb4), LLM은 전부 OpenRouter 경유(제목만 Claude 직접 호출), 비동기는 태스크 큐 없이 raw threading, 프론트는 Jinja2 + Tailwind CDN.
- **실사용 규모**(운영 DB 덤프 기준): 사용자 ~265명, 크레딧 트랜잭션 ~1,380건, AI 세션 ~215건.

## 리팩토링 관점 핵심 발견 (요약)

1. **보존해야 할 자산**: DB에 저장된 AI 프롬프트(`AIWriterPrompt` — 코드에 없음!), 의료법 준수 프롬프트, `[IMAGE:...]` 플레이스홀더 규약, 크레딧 버킷 FIFO 설계, 온도(temperature) 설계 → [08 문서](08-refactoring-notes.md)
2. **치명적 보안 부채**: DB 비밀번호·포트원 시크릿·RapidAPI 키·OpenAI 키 평문 커밋, SSH 개인키(.ppk) 커밋, 웹훅 서명 검증 미구현, 크레딧 이중지급 가능 → [07 문서](07-gaps-and-issues.md)
3. **사실상 미구현**: 환불, 결제실패 재시도/알림, 마케팅 트래킹(GA/GTM/Clarity — 스니펫만 메모), AI콘텐츠→블로그 발행, 댓글 모더레이션, 회원 승인 프로세스(무력화됨)
4. **구조적 한계**: 인메모리 진행률/스케줄러 → 멀티워커 불가, migrations 미커밋, 개발서버(app.run)로 운영 구동
