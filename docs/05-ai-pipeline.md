# 05. AI 콘텐츠 생성 파이프라인

핵심 파일: `app/utils/ai_generator.py`(2,553줄), `app/blog/ai_writer.py`(1,148줄), `app/utils/openrouter_client.py`, `app/utils/ai_generator_video_util.py`, `app/static/js/ai_writer.js`(2,186줄)

## 사용 모델 (중앙 정의: `openrouter_client.py:19~21`)

| 용도 | 모델 | 경로 | 온도 |
|---|---|---|---|
| 제목 1차 | `claude-sonnet-4-5` | **Anthropic 직접** (structured output) | 0.7 |
| 제목 폴백 | `google/gemini-2.5-flash` | OpenRouter | 1.3 |
| 본문 | `google/gemini-2.5-pro-preview-05-06` ⚠️ 날짜스탬프 프리뷰 ID — 폐기 위험 | OpenRouter | 1.3 |
| 이미지 프롬프트 생성 | 동일 PRO 모델 | OpenRouter | 1.1 |
| 원장사진 합성 판정 | `google/gemini-2.5-flash` | OpenRouter | 0.1 |
| 이미지 생성 | `google/gemini-3.1-flash-image-preview` ("Nano Banana 2") | OpenRouter | 0.4 |
| 영상(이미지→GIF) | `sora-2` → `veo-2.0-generate-001` → 로컬 Ken Burns | OpenAI/Google 직접 | — |
| 자동채움 요약 | `google/gemini-2.5-flash` | OpenRouter | — |

온도 설계 자체가 의도적 자산: 창의(본문 1.3) ↔ 결정(판정 0.1) 분리.

## 생성 파이프라인 전체 흐름 (`_generate_content_background`, `ai_generator.py:228~442`)

```
요청 수신 (1크레딧 사전 체크, ai_writer.py:211)
│
├─[스레드] 유튜브 GIF 생성 (요청 직후 병렬 시작) :257~289
│
├─ ① 제목 5개 생성 :444~568
│    Claude structured output {titles:[5]} → 실패 시 일반 호출 → 전체 실패 시 OpenRouter
│    프롬프트는 DB(AIWriterPrompt: title/system_title)에서 로드 ★
│
├─ ② 본문 생성 :622~730  (titles[0] 자동 선택)
│    ├─ 시스템 프롬프트: writing_type에 따라 system_content / system_content_informational (DB)
│    ├─ generate_images=True면 [IMAGE:설명] 플레이스홀더 10개 삽입 지침 :640~651
│    ├─ 구조 다양성: 7종 형식(Q&A/스토리텔링/문제-해결/비교/체크리스트/전문가/오해와진실)
│    │   중 random.choice 1개 주입 :667~677  ← 반복 생성 시 패턴 중복 방지
│    └─ MEDICAL_KEYWORDS 매칭 시 의료법 준수 8규칙 주입 :693~707 + 면책 HTML 부착 :2522~2538
│
├─ (GIF 스레드 join → 본문 상단에 GIF 삽입 :347~349)
│
├─[스레드] ③ 이미지 생성 :732~982 (본문 직후 병렬)
│    ├─ 이미지 프롬프트: 본문 플레이스홀더 기반 :984~1171 (섹션 제목+문맥 스니펫 포함 JSON)
│    │   플레이스홀더 없으면 기본 10개 생성 :1420~1540, JSON 파싱 실패 시 하드코딩 폴백
│    ├─ 원장사진 있으면 프롬프트별 합성 여부 판정 ("doctor" 분류 호출) :800~814
│    │   └ 합성: 참조 이미지 base64 + "한국인 얼굴 보존/글자 금지" :846~858, 실패 시 일반 생성 폴백
│    └─ ThreadPoolExecutor 최대 10개 동시 생성, JPEG(q85) 저장 → /static/generated_images/
│
├─ (이미지 스레드 join → ④ [IMAGE:...] → ![](url) 마크다운 치환 :1366~1418)
│
└─ ⑤ 완료: status=completed + deduct_credits(1.0) :408~423
     각 단계마다 즉시 커밋 → 폴링이 부분 결과를 볼 수 있음
```

## 프롬프트 자산 (리팩토링 시 최우선 보존 대상)

### ★ 프롬프트 저장이 이원화되어 있다

| 위치 | 내용 |
|---|---|
| **DB `ai_writer_prompts` 테이블** | 제목/본문/시스템 프롬프트 전문 (`type`: title, system_title, content, system_content, system_content_informational). **코드에 없으므로 운영 DB에서 반드시 백업** (`_get_prompt_template`, `ai_generator.py:1173~1189`) |
| 코드 하드코딩 | 이미지 프롬프트 생성 지침(영문+한글 혼용), 합성 판정, 자동채움 요약, 의료법 규칙, 구조 다양성 7종 |

### 코드 내장 프롬프트 핵심 규칙 (도메인 노하우)

1. **한국인 강제**: 모든 인물 이미지 "must be Korean" 반복 명시 (`:912~913, 1060, 1464`), 합성 시 "Korean ethnicity 유지, uncanny valley 회피"
2. **이미지 내 글자 절대 금지**: text/letters/logos/watermark — 옷·벽·장비·화면 등 모든 표면 (`:914~916, 1056`)
3. **얼굴 노출 제어**: 원장 사진 없으면 "NEVER show faces, neck/shoulders down only" + 한국어 보강 문장 (`:1018, 1451`)
4. **이미지 프롬프트 생성 금칙**: 성별 명시 금지, gif 금지, 약력 금지 (`:1048~1053`)
5. **의료법 8규칙 + 의료법 제56조 면책 HTML** — 서비스의 법적 방어선
6. **출력 형식 계약**: 제목 `{titles:[5]}` JSON schema(+텍스트 파서 폴백 `:1193~1241`), 이미지 프롬프트 `{image_prompts:[{index,prompt}]}`, 본문↔이미지는 `[IMAGE:설명]` 플레이스홀더 규약(추출 `:1267~1364` ↔ 치환 `:1366~1418`)

## 비동기/상태 관리

- `generate_content_async()` (`:199~226`): task_id=uuid → DB 저장 → 데몬 스레드
- 진행률: 인메모리 `generation_progress` dict, 9단계 스텝(pending/running/done/skipped)
- 폴링: `GET /blog/api/status/<task_id>` (`ai_writer.py:262~283`) — content.to_dict() + 진행률 + 잔여 크레딧. 프론트 2초 간격
- 컨텍스트: `set_app_instance(app)`로 주입된 앱의 `app_context()` 사용

## 유튜브 GIF (본 생성 내 포함, 추가 과금 없음)

`_generate_gifs_from_youtube_many()` (`:1545~1766`) — 다중 시작시각 지원:
1. RapidAPI(ytstream / fast-downloader)로 720p 직링크 확보
2. **ffmpeg 원격 스트리밍 컷** 우선 → 실패 시 로컬 1회 다운로드 후 다구간 재사용
3. palettegen/paletteuse GIF 변환 (fps 12, 높이 480, 5초)
4. moviepy는 최후 폴백 (사실상 도달 불가)
- yt-dlp 경로는 "정책상 비활성화" 주석과 함께 죽어 있음 (`:1835~1836`)
- 단일 버전 `_generate_gif_from_youtube()` (`:1768~2167`, ~400줄)는 현재 미사용 추정 dead code

## 이미지→GIF (Sora/Veo, 별도 1크레딧)

`generate_gif_from_image_with_veo()` (`ai_generator_video_util.py:249~442`) — 이름과 달리 **Sora 우선** 3단 폴백:
1. **OpenAI Sora `sora-2`**: 종횡비별 1280x720/720x1280, 길이 4/8/12초 보정, 5초 폴링, MP4→GIF
2. **Google Veo 2.0** (`GEMINI_API_KEY` 필요, v1beta, 8초 폴링)
3. **로컬 Ken Burns**: 정적 이미지 3초 확대+패닝

라우트 (`ai_writer.py:500~644`):
- **구독 유효기간 내 또는 단건결제(purchase_grant) 보유자만** 접근 (`:511~524`)
- 무제한 이용권도 GIF는 **항상 과금** (credits.py의 유일한 예외)
- 행잠금(`with_for_update`) + 최대 10회 재시도 트랜잭션 (`:570~632`) — 코드베이스에서 가장 동시성을 신경 쓴 부분

## 자동채움 (1단계 입력 자동 생성)

| 소스 | 라우트 | 방식 |
|---|---|---|
| 유튜브 | `POST /api/autofill-from-youtube` (`ai_writer.py:830~927`) | RapidAPI 자막(ko→en→auto) → LLM 요약 → topic/target/message/keywords(해시태그 최대 5개 JSON 강제) |
| 네이버 블로그 | `POST /api/autofill-from-blog` (`:1006~1093`) | 네이버 URL 정규화(`:957~1003`) → Jina Reader 크롤링 → 동일 요약 |

## 크레딧 차감 시점 정리

| 기능 | 비용 | 시점 |
|---|---|---|
| 생성/재생성 | 1.0 | 사전 잔액 체크 → **완료 시** 차감 (`ai_generator.py:408~421`) — 실패 시 미과금 |
| 이미지 재생성 | 0.1 | 성공 직후 (`ai_writer.py:474~480`) |
| 이미지→GIF | 1.0 | 완성 후 잠금 트랜잭션 내 (`:598~604`) |
| 유튜브 GIF | 0 | 생성 1.0에 포함 |

⚠️ 무제한 이용권이어도 생성 완료 시 `deduct_credits(1.0)`가 **무조건 호출**되지만, `credits.py:132~147` 내부에서 무제한이면 amount=0 기록으로 처리되어 결과적으로 정상 동작 (로직이 두 층에 분산된 형태).

## 콘텐츠 정리 스케줄러 (`content_cleanup.py`)

- 30일 경과 & status≠deleted → 이미지 물리 삭제 + `status='deleted'`, `images=[]` 소프트 삭제
- 1시간 간격 데몬 스레드, 첫 실행 10초 지연, 레코드별 개별 커밋

## 실험 스크립트 (프로덕션 아님)

- `sora_video_test.py`: Sora API 검증 (⚠️ OpenAI 키 평문 하드코딩 `:46`)
- `test_yt_rapidapi.py`: ytstream 720p URL 추출 검증 (⚠️ RapidAPI 키 하드코딩 `:7`)
