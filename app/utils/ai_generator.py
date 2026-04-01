import threading
import uuid
import time
import os
import traceback
from datetime import datetime
from flask import current_app
from app import db
from app.models import AIGeneratedContent, AIWriterPrompt, User, CreditTransaction
from app.utils.credits import deduct_credits, get_available_credits
from openai import OpenAI, APIError, RateLimitError # OpenAI 추가
import re
import random
import requests
from io import BytesIO

# 의료 관련 키워드 (의료법 준수 자동 적용 판단용)
MEDICAL_KEYWORDS = [
    '병원', '의원', '클리닉', '치과', '피부과', '성형', '임플란트', '시술',
    '수술', '치료', '진료', '의료', '한의원', '약국', '건강검진', '재활',
    '교정', '보톡스', '필러', '라식', '라섹', '탈모', '비만', '다이어트',
    '정형외과', '내과', '외과', '산부인과', '소아과', '안과', '이비인후과',
    'hospital', 'clinic', 'dental', 'medical', 'surgery', 'treatment',
]

# ----------------------------
# Progress tracking (in-memory)
# ----------------------------
# task_id -> { steps: [ {key, name, status} ], updated_at }
generation_progress = {}

# OpenAI API 클라이언트 초기화
openai_client = OpenAI(api_key=os.environ.get('OPENAI_API_KEY'))

DEFAULT_STEPS = [
    {"key": "request", "name": "요청 접수", "status": "pending"},
    {"key": "title", "name": "제목 생성", "status": "pending"},
    {"key": "prompt", "name": "본문 프롬프트 구성", "status": "pending"},
    {"key": "content", "name": "본문 작성", "status": "pending"},
    {"key": "youtube_gif", "name": "유튜브 GIF 생성", "status": "pending"},
    {"key": "image_prompt", "name": "이미지 프롬프트", "status": "pending"},
    {"key": "images", "name": "이미지 생성", "status": "pending"},
    {"key": "embed_images", "name": "본문에 이미지 삽입", "status": "pending"},
    {"key": "finalize", "name": "완료", "status": "pending"},
]

def _init_progress(task_id: str):
    generation_progress[task_id] = {
        "steps": [dict(step) for step in DEFAULT_STEPS],
        "updated_at": datetime.utcnow().isoformat(),
    }

def _set_step(task_id: str, key: str, status: str):
    prog = generation_progress.get(task_id)
    if not prog:
        _init_progress(task_id)
        prog = generation_progress.get(task_id)
    for step in prog["steps"]:
        if step["key"] == key:
            step["status"] = status
            break
    prog["updated_at"] = datetime.utcnow().isoformat()

def get_progress(task_id: str):
    return generation_progress.get(task_id)

# Claude API 재시도 함수
def call_claude_with_retry(client, max_retries=3, delay=30, **kwargs):
    """
    Claude API 호출을 재시도하는 함수
    """
    for attempt in range(max_retries):
        try:
            if kwargs.get('stream', False):
                # 스트리밍 모드
                response = client.messages.create(**kwargs)
                return response
            else:
                # 일반 모드
                response = client.messages.create(**kwargs)
                return response
            
        except Exception as e:
            error_str = str(e)
            
            # 서버 에러 체크
            if ('500' in error_str or 
                'internal error' in error_str.lower() or
                'server error' in error_str.lower()):
                
                if attempt < max_retries - 1:
                    wait_time = delay * (attempt + 1)
                    print(f"Claude API 서버 에러 발생. {attempt + 1}/{max_retries} 재시도 중... {wait_time}초 후 재시도: {error_str}")
                    time.sleep(wait_time)
                    continue
                else:
                    print(f"Claude API 최대 재시도 횟수({max_retries})에 도달했습니다: {error_str}")
                    raise e
            else:
                # 다른 종류의 에러는 즉시 발생
                print(f"Claude API 호출 에러: {error_str}")
                raise e
    
    # 여기에 도달하면 안 됨

# Gemini API 재시도 함수
def call_gemini_with_retry(client, max_retries=3, delay=30, **kwargs):
    """
    Gemini API 호출을 재시도하는 함수
    500 INTERNAL 에러에 대해 최대 max_retries번 재시도
    """
    from google.genai import types
    
    for attempt in range(max_retries):
        try:
            # API 호출 방식에 따라 분기
            if 'prompt' in kwargs and 'config' in kwargs and hasattr(kwargs['config'], 'number_of_images'):
                # 이미지 생성 호출
                response = client.models.generate_images(**kwargs)
            elif 'contents' in kwargs:
                # 텍스트 생성 호출 (새로운 방식)
                response = client.models.generate_content(**kwargs)
            else:
                # 기본 호출
                response = client.models.generate_content(**kwargs)
            
            return response
            
        except Exception as e:
            error_str = str(e)
            
            # 500 INTERNAL 에러 또는 서버 에러 체크
            if ('500 INTERNAL' in error_str or 
                'INTERNAL' in error_str or 
                'internal error' in error_str.lower() or
                'server error' in error_str.lower()):
                
                if attempt < max_retries - 1:
                    wait_time = delay * (attempt + 1)  # 지수 백오프: 30초, 60초, 90초
                    print(f"Gemini API 서버 에러 발생. {attempt + 1}/{max_retries} 재시도 중... {wait_time}초 후 재시도: {error_str}")
                    time.sleep(wait_time)
                    continue
                else:
                    print(f"Gemini API 최대 재시도 횟수({max_retries})에 도달했습니다: {error_str}")
                    raise e
            else:
                # 500 에러가 아닌 경우 즉시 재발생
                print(f"Gemini API 재시도 불가 에러: {error_str}")
                raise e
    
    # 여기에 도달하면 안 됨
    raise Exception("Gemini API 최대 재시도 횟수 초과")

class AIContentGenerator:
    """AI 콘텐츠 생성기"""
    
    def __init__(self, gemini_client=None, app=None):
        """
        초기화
        Args:
            gemini_client: Gemini API 클라이언트
            app: Flask 앱 인스턴스
        """
        self.gemini_client = gemini_client
        self.gemini_model_name = "gemini-2.5-pro"
        self.app = app
        
        # Claude 클라이언트 초기화
        self.claude_client = None
        self._init_claude_client()
        
        # OpenAI 클라이언트 초기화
        self.openai_client = None
        self._init_openai_client()
    
    def _init_claude_client(self):
        """Claude API 클라이언트 초기화"""
        try:
            import anthropic
            import os
            
            # 환경변수에서 직접 API 키 가져오기
            api_key = os.environ.get('ANTHROPIC_API_KEY')
            
            # Flask 앱 컨텍스트에서도 시도
            if not api_key and self.app:
                try:
                    with self.app.app_context():
                        api_key = current_app.config.get('ANTHROPIC_API_KEY')
                except:
                    pass
            
            # current_app에서도 시도 (앱 컨텍스트가 있는 경우)
            if not api_key:
                try:
                    from flask import current_app
                    api_key = current_app.config.get('ANTHROPIC_API_KEY')
                except:
                    pass
            
            if api_key:
                self.claude_client = anthropic.Anthropic(api_key=api_key)
                print("✅ Claude API 클라이언트가 초기화되었습니다.")
            else:
                print("❌ ANTHROPIC_API_KEY가 설정되지 않았습니다.")
                
        except ImportError:
            print("❌ anthropic 패키지가 설치되지 않았습니다. pip install anthropic을 실행하세요.")
        except Exception as e:
            print(f"❌ Claude API 클라이언트 초기화 실패: {e}")
    
    def _init_openai_client(self):
        """OpenAI API 클라이언트 초기화"""
        try:
            import os
            
            # 환경변수에서 직접 API 키 가져오기
            api_key = os.environ.get('OPENAI_API_KEY')
            
            # Flask 앱 컨텍스트에서도 시도
            if not api_key and self.app:
                try:
                    with self.app.app_context():
                        api_key = current_app.config.get('OPENAI_API_KEY')
                except:
                    pass
            
            # current_app에서도 시도 (앱 컨텍스트가 있는 경우)
            if not api_key:
                try:
                    from flask import current_app
                    api_key = current_app.config.get('OPENAI_API_KEY')
                except:
                    pass
            
            if api_key:
                self.openai_client = OpenAI(api_key=api_key)
                print("✅ OpenAI API 클라이언트가 초기화되었습니다.")
            else:
                print("❌ OPENAI_API_KEY가 설정되지 않았습니다.")
                
        except ImportError:
            print("❌ openai 패키지가 설치되지 않았습니다. pip install openai를 실행하세요.")
        except Exception as e:
            print(f"❌ OpenAI API 클라이언트 초기화 실패: {e}")
        
    def generate_content_async(self, content_id):
        """
        백그라운드에서 콘텐츠 생성 시작
        Args:
            content_id: AIGeneratedContent의 ID
        Returns:
            task_id: 백그라운드 작업 ID
        """
        task_id = str(uuid.uuid4())
        
        # 작업 ID 저장
        app_context = self.app.app_context() if self.app else current_app.app_context()
        with app_context:
            content = AIGeneratedContent.query.get(content_id)
            if content:
                content.task_id = task_id
                content.status = 'pending'
                db.session.commit()
        # init progress
        _init_progress(task_id)
        _set_step(task_id, 'request', 'done')
        
        # 백그라운드 스레드 시작
        thread = threading.Thread(target=self._generate_content_background, args=(content_id, task_id))
        thread.daemon = True
        thread.start()
        
        return task_id
    
    def _generate_content_background(self, content_id, task_id):
        """
        백그라운드에서 실제 콘텐츠 생성
        Args:
            content_id: AIGeneratedContent의 ID
            task_id: 작업 ID
        """
        start_time = time.time()
        
        try:
            # Flask 앱 컨텍스트 설정
            if self.app:
                app_context = self.app.app_context()
            else:
                from flask import current_app
                app_context = current_app._get_current_object().app_context()
                
            with app_context:
                content = AIGeneratedContent.query.get(content_id)
                if not content:
                    print(f"Content not found: {content_id}")
                    return
                
                # 상태 업데이트
                content.status = 'generating'
                db.session.commit()
                
                request_data = content.request_data
                
                # GIF 병렬 처리: 요청 데이터를 기반으로 즉시 시작
                gif_thread = None
                gif_result = {"urls": []}
                try:
                    youtube_url_for_gif = (request_data or {}).get('youtube_url_for_gif') or ''
                    youtube_start_at = (request_data or {}).get('youtube_start_at') or ''
                    youtube_start_at_list = (request_data or {}).get('youtube_start_at_list') or []
                    if isinstance(youtube_start_at_list, str) and youtube_start_at_list.strip():
                        youtube_start_at_list = [youtube_start_at_list.strip()]

                    if youtube_url_for_gif and (youtube_start_at_list or youtube_start_at):
                        _set_step(task_id, 'youtube_gif', 'running')
                        starts = [s.strip() for s in (youtube_start_at_list if youtube_start_at_list else [youtube_start_at]) if isinstance(s, str) and s.strip()]

                        def _gif_worker():
                            try:
                                print(f"[{task_id}] 유튜브 GIF 생성(병렬) 시작...")
                                urls = self._generate_gifs_from_youtube_many(youtube_url_for_gif, starts, task_id)
                                gif_result['urls'] = urls or []
                                print(f"[{task_id}] 유튜브 GIF 생성(병렬) 완료: {len(gif_result['urls'])}개")
                            except Exception as gif_err:
                                print(f"[{task_id}] 유튜브 GIF 생성(병렬) 실패: {gif_err}")
                                gif_result['urls'] = []
                            finally:
                                _set_step(task_id, 'youtube_gif', 'done')

                        gif_thread = threading.Thread(target=_gif_worker, daemon=True)
                        gif_thread.start()
                    else:
                        _set_step(task_id, 'youtube_gif', 'skipped')
                except Exception as _gif_init_err:
                    print(f"[{task_id}] GIF 병렬 처리 시작 실패: {_gif_init_err}")
                    _set_step(task_id, 'youtube_gif', 'done')
                
                # 1단계: 제목 생성
                _set_step(task_id, 'title', 'running')
                print(f"[{task_id}] 제목 생성 시작...")
                titles = self._generate_titles(request_data)
                content.titles = titles
                db.session.commit()
                print(f"[{task_id}] 제목 생성 완료: {len(titles)}개")
                _set_step(task_id, 'title', 'done')
                
                # 2단계: 본문 생성 (첫 번째 제목 사용)
                _set_step(task_id, 'prompt', 'running')
                _set_step(task_id, 'prompt', 'done')
                _set_step(task_id, 'content', 'running')
                print(f"[{task_id}] 본문 생성 시작...")
                selected_title = titles[0] if titles else request_data.get('topic', '제목 없음')
                content.selected_title = selected_title
                
                blog_content = self._generate_blog_content(request_data, selected_title)
                content.content = blog_content
                db.session.commit()
                print(f"[{task_id}] 본문 생성 완료")
                _set_step(task_id, 'content', 'done')
                
                # 2.5단계: (이전) GIF 병렬 준비 블록은 요청 수신 직후로 이동됨

                # 3단계: 이미지 생성 (옵션) - 본문 직후 병렬 시작, 나중에 합류하여 삽입
                images_thread = None
                images_result = {"list": []}
                if request_data.get('generate_images', False):
                    try:
                        _set_step(task_id, 'image_prompt', 'running')
                        _set_step(task_id, 'image_prompt', 'done')
                        _set_step(task_id, 'images', 'running')
                        print(f"[{task_id}] 이미지 생성(병렬) 시작...")

                        def _images_worker():
                            try:
                                imgs = self._generate_images(request_data, selected_title, content_plan=blog_content, task_id=task_id)
                                images_result['list'] = imgs or []
                                print(f"[{task_id}] 이미지 생성(병렬) 완료: {len(images_result['list'])}개")
                            except Exception as img_error:
                                print(f"[{task_id}] 이미지 생성(병렬) 실패: {img_error}")
                                images_result['list'] = []

                        images_thread = threading.Thread(target=_images_worker, daemon=True)
                        images_thread.start()
                    except Exception as img_start_err:
                        print(f"[{task_id}] 이미지 병렬 처리 시작 실패: {img_start_err}")
                        _set_step(task_id, 'images', 'done')
                else:
                    _set_step(task_id, 'image_prompt', 'skipped')
                    _set_step(task_id, 'images', 'skipped')
                    _set_step(task_id, 'embed_images', 'skipped')

                # 본문 생성 직후: GIF 병렬 작업 합류 및 본문 상단 삽입
                try:
                    if gif_thread is not None:
                        print(f"[{task_id}] GIF 작업 합류(join) 대기...")
                        gif_thread.join()
                        if gif_result.get('urls'):
                            # 이미 본문에 포함된 GIF URL은 중복 삽입 방지
                            existing = content.content or ''
                            unique_urls = []
                            for u in gif_result['urls']:
                                if u not in existing:
                                    unique_urls.append(u)
                            if unique_urls:
                                header_md = "\n\n" + "\n".join([f"![video preview]({u})" for u in unique_urls]) + "\n\n"
                                content.content = header_md + (content.content or '')
                                db.session.commit()
                                print(f"[{task_id}] 유튜브 GIF 삽입 완료: {len(unique_urls)}개 (중복 제외)")

                            # GIF URL들을 images(JSON) 필드에도 병합 저장
                            try:
                                current_images = content.images or []
                                merged_images = list(current_images)
                                for u in gif_result['urls']:
                                    if u and (u not in merged_images):
                                        merged_images.append(u)
                                if merged_images != current_images:
                                    content.images = merged_images
                                    db.session.commit()
                                print(f"[{task_id}] GIF URL 병합 저장 완료: images={len(content.images or [])}개")
                            except Exception as _gif_images_err:
                                print(f"[{task_id}] GIF URL images 병합 저장 실패: {_gif_images_err}")
                except Exception as _join_err:
                    print(f"[{task_id}] GIF 합류 처리 중 오류: {_join_err}")

                # 이미지 병렬 작업 합류 및 본문 내 플레이스홀더 치환
                if images_thread is not None:
                    try:
                        print(f"[{task_id}] 이미지 작업 합류(join) 대기...")
                        images_thread.join()
                        # 기존 images(JSON)에 GIF가 있을 수 있으므로 덮어쓰지 말고 병합 저장
                        try:
                            existing_images = content.images or []
                        except Exception:
                            existing_images = []
                        merged_images = list(existing_images)
                        for url in (images_result['list'] or []):
                            if url and (url not in merged_images):
                                merged_images.append(url)
                        content.images = merged_images
                        if images_result['list']:
                            _set_step(task_id, 'embed_images', 'running')
                            base_content_for_images = content.content or blog_content
                            # 플레이스홀더 치환은 생성된 정적 이미지들만 사용 (GIF는 헤더에 이미 삽입됨)
                            updated_content = self._replace_image_placeholders(base_content_for_images, images_result['list'])
                            content.content = updated_content
                            print(f"[{task_id}] 이미지 플레이스홀더 치환 완료")
                            _set_step(task_id, 'embed_images', 'done')
                        _set_step(task_id, 'images', 'done')
                    except Exception as _img_join_err:
                        print(f"[{task_id}] 이미지 합류/치환 처리 중 오류: {_img_join_err}")
                        _set_step(task_id, 'images', 'done')
                        _set_step(task_id, 'embed_images', 'done')
                
                # 완료 처리 + 크레딧 차감 (완료 시 1 크레딧 소모)
                content.status = 'completed'
                content.completed_at = datetime.utcnow()
                content.generation_time = time.time() - start_time
                
                # 사용자 크레딧 차감 (버킷 FIFO)
                user = User.query.get(content.user_id)
                if user:
                    new_balance = deduct_credits(
                        user_id=user.id,
                        amount=1.0,
                        reason='usage',
                        details={'feature': 'ai_writer_generate_or_regenerate', 'content_id': content.id}
                    )
                
                db.session.commit()
                _set_step(task_id, 'finalize', 'done')
                
                print(f"[{task_id}] 콘텐츠 생성 완료! 소요시간: {content.generation_time:.2f}초")
                
        except Exception as e:
            print(f"[{task_id}] 콘텐츠 생성 실패: {e}")
            traceback.print_exc()
            
            try:
                app_context = self.app.app_context() if self.app else current_app.app_context()
                with app_context:
                    content = AIGeneratedContent.query.get(content_id)
                    if content:
                        content.status = 'failed'
                        content.error_message = str(e)
                        content.generation_time = time.time() - start_time
                        db.session.commit()
            except Exception as db_error:
                print(f"[{task_id}] DB 업데이트 실패: {db_error}")
    
    def _generate_titles(self, request_data):
        """
        블로그 제목 생성
        Args:
            request_data: 사용자 입력 데이터
        Returns:
            list: 생성된 제목 리스트
        """
        try:
            # 프롬프트 템플릿 가져오기
            prompt_template = self._get_prompt_template('title')
            
            # 프롬프트 생성
            prompt = prompt_template.format(
                topic=request_data.get('topic', ''),
                target_audience=request_data.get('target_audience', ''),
                key_message=request_data.get('key_message', ''),
                keywords=request_data.get('keywords', ''),
                tone=request_data.get('tone', 'friendly')
            )
            
            print(f"🔍 제목 생성 - Claude 클라이언트 상태: {self.claude_client is not None}")
            if not self.claude_client:
                # Claude 클라이언트 재초기화 시도
                print("Claude 클라이언트 재초기화 시도 중...")
                self._init_claude_client()
                
                if not self.claude_client:
                    raise Exception("Claude API 클라이언트가 설정되지 않았습니다. API 키를 확인해주세요.")
            
            # 제목용 시스템 프롬프트 가져오기
            system_prompt = self._get_prompt_template('system_title')
            
            # JSON Schema 정의 (structured output)
            import json
            response_schema = {
                "type": "object",
                "properties": {
                    "titles": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "description": "생성된 블로그 제목"
                        },
                        "description": "생성된 블로그 제목 5개"
                    }
                },
                "required": ["titles"],
                "additionalProperties": False
            }
            
            # Claude API 호출 (structured output 사용)
            try:
                response = call_claude_with_retry(
                    self.claude_client,
                    model="claude-sonnet-4-5",
                    max_tokens=4000,
                    temperature=0.7,
                    system=system_prompt,
                    messages=[
                        {"role": "user", "content": prompt}
                    ],
                    output_config={
                        "format": {
                            "type": "json_schema",
                            "schema": response_schema
                        }
                    }
                )
                
                # 구조화된 응답에서 제목들 추출
                if hasattr(response, 'content') and response.content:
                    content_text = response.content[0].text
                    try:
                        response_data = json.loads(content_text)
                        titles = response_data.get('titles', [])
                        print(f"[제목 생성 - Claude] 구조화된 응답에서 추출: {titles}")
                        if titles and len(titles) >= 3:
                            return titles[:5]
                    except json.JSONDecodeError as e:
                        print(f"[제목 생성 - Claude] JSON 파싱 실패, 텍스트 파싱으로 fallback: {e}")
                        # JSON 파싱 실패 시 기존 텍스트 파싱으로 fallback
                        titles = self._parse_titles_from_response(content_text)
                        return titles
                else:
                    raise Exception("Claude API 응답 형식이 올바르지 않습니다.")
                    
            except (TypeError, AttributeError, KeyError) as e:
                error_str = str(e)
                # output_config 관련 오류인지 확인
                if 'output_config' in error_str or 'unexpected keyword' in error_str:
                    # structured output이 지원되지 않는 경우 기존 방식으로 fallback
                    print(f"[제목 생성 - Claude] Structured output 미지원, 기존 방식 사용: {e}")
                    response = call_claude_with_retry(
                        self.claude_client,
                        model="claude-sonnet-4-5",
                        max_tokens=4000,
                        temperature=0.7,
                        system=system_prompt,
                        messages=[
                            {"role": "user", "content": prompt}
                        ]
                    )
                    
                    # 응답에서 제목들 추출
                    content_text = response.content[0].text if hasattr(response, 'content') and response.content else str(response)
                    titles = self._parse_titles_from_response(content_text)
                    return titles
                else:
                    # 다른 오류는 그대로 전파
                    raise
            
        except Exception as e:
            print(f"Claude API로 제목 생성 실패: {e}")
            
            # Gemini API로 fallback 시도
            if self.gemini_client:
                print("Gemini API로 fallback 시도 중...")
                try:
                    return self._generate_titles_with_gemini(request_data)
                except Exception as gemini_error:
                    print(f"Gemini API fallback도 실패: {gemini_error}")
            
            traceback.print_exc()
            raise Exception(f"제목 생성에 실패했습니다: {str(e)}")
    
    def _generate_titles_with_gemini(self, request_data):
        """
        Gemini API를 사용한 제목 생성 (fallback)
        Args:
            request_data: 사용자 입력 데이터
        Returns:
            list: 생성된 제목 리스트
        """
        try:
            # 프롬프트 템플릿 가져오기
            prompt_template = self._get_prompt_template('title')
            
            # 프롬프트 생성
            prompt = prompt_template.format(
                topic=request_data.get('topic', ''),
                target_audience=request_data.get('target_audience', ''),
                key_message=request_data.get('key_message', ''),
                keywords=request_data.get('keywords', ''),
                tone=request_data.get('tone', 'friendly')
            )
            
            # Gemini API 호출 (structured output 사용)
            from google.genai import types
            import json
            
            # 제목용 시스템 프롬프트 가져오기
            system_prompt = self._get_prompt_template('system_title')
            
            # JSON Schema 정의
            response_schema = types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "titles": types.Schema(
                        type=types.Type.ARRAY,
                        items=types.Schema(
                            type=types.Type.STRING,
                            description="생성된 블로그 제목"
                        ),
                        description="생성된 블로그 제목 5개"
                    )
                },
                required=["titles"]
            )
            
            # 제목 생성 모델
            model = "gemini-3-flash-preview"
            contents = [
                types.Content(
                    role="user",
                    parts=[
                        types.Part.from_text(text=prompt),
                    ],
                ),
            ]
            tools = [
                types.Tool(googleSearch=types.GoogleSearch(
                )),
            ]
            generate_content_config = types.GenerateContentConfig(
                temperature=1.3,
                thinking_config=types.ThinkingConfig(
                    thinking_level="MEDIUM",
                ),
                tools=tools,
                response_mime_type="application/json",
                response_schema=response_schema,
                system_instruction=[
                    types.Part.from_text(text=system_prompt)
                ],
            )
            
            response = call_gemini_with_retry(
                self.gemini_client,
                model=model,
                contents=contents,
                config=generate_content_config
            )
            
            # 구조화된 응답에서 제목들 추출
            content_text = response.text if hasattr(response, 'text') else str(response)
            
            try:
                response_data = json.loads(content_text)
                titles = response_data.get('titles', [])
                print(f"[제목 생성 - Gemini] 구조화된 응답에서 추출: {titles}")
                if titles and len(titles) >= 3:
                    print("✅ Gemini API fallback으로 제목 생성 성공")
                    return titles[:5]
                else:
                    # 빈 배열인 경우 기존 파싱으로 fallback
                    print("[제목 생성 - Gemini] 빈 배열, 텍스트 파싱으로 fallback")
                    titles = self._parse_titles_from_response(content_text)
                    return titles
            except json.JSONDecodeError as e:
                print(f"[제목 생성 - Gemini] JSON 파싱 실패, 텍스트 파싱으로 fallback: {e}")
                # JSON 파싱 실패 시 기존 텍스트 파싱으로 fallback
                titles = self._parse_titles_from_response(content_text)
                print("✅ Gemini API fallback으로 제목 생성 성공")
                return titles
            
        except Exception as e:
            print(f"Gemini API fallback 실패: {e}")
            raise e
    
    def _generate_blog_content(self, request_data, selected_title):
        """
        블로그 본문 생성
        Args:
            request_data: 사용자 입력 데이터
            selected_title: 선택된 제목
        Returns:
            str: 생성된 블로그 본문
        """
        try:
            # 프롬프트 템플릿 가져오기 (본문은 공용 content 사용)
            prompt_template = self._get_prompt_template('content')
            
            # 브랜딩 정보 가져오기
            branding_info = request_data.get('branding_info', '')
            
            # 이미지 생성 옵션에 따라 플레이스홀더 지침 추가
            image_placeholder_instruction = ""
            if request_data.get('generate_images', False):
                image_placeholder_instruction = """

**중요: 이미지 플레이스홀더 삽입 지침**
- 적절한 위치에 이미지 플레이스홀더를 삽입하세요
- 플레이스홀더 형식: [IMAGE:이미지설명]
- 예시: [IMAGE:임플란트 시술 과정을 보여주는 이미지]
- 섹션별로 고르게 배치하여 총 10개의 플레이스홀더를 삽입하세요
- 섹션 수가 적더라도 총 10개를 충족하도록 배치하세요
- 플레이스홀더는 관련 내용이 설명된 후에 배치하세요
- 이미지 설명은 구체적이고 명확하게 작성하세요
"""
            
            # 프롬프트 생성
            prompt = prompt_template.format(
                selected_title=selected_title,
                topic=request_data.get('topic', ''),
                target_audience=request_data.get('target_audience', ''),
                key_message=request_data.get('key_message', ''),
                keywords=request_data.get('keywords', ''),
                branding_info=branding_info,
                tone=request_data.get('tone', 'friendly'),
                length=request_data.get('length', 'medium'),
                reference_style=request_data.get('reference_style', '')
            ) + image_placeholder_instruction

            # 콘텐츠 구조 다양성 지침 추가 (패턴 반복 방지)
            structure_variations = [
                "이번 글은 질문-답변(Q&A) 형식으로 작성해주세요. 독자가 궁금해할 질문들을 소제목으로 활용하세요.",
                "이번 글은 스토리텔링 형식으로 작성해주세요. 실제 사례나 시나리오를 중심으로 전개하세요.",
                "이번 글은 문제-해결 형식으로 작성해주세요. 독자의 고민을 먼저 제시하고, 해결 방안을 단계별로 설명하세요.",
                "이번 글은 비교/분석 형식으로 작성해주세요. 여러 옵션이나 방법을 비교하며 장단점을 설명하세요.",
                "이번 글은 체크리스트/가이드 형식으로 작성해주세요. 독자가 따라할 수 있는 실용적인 단계를 제시하세요.",
                "이번 글은 전문가 인사이트 형식으로 작성해주세요. 일반인이 모르는 전문적인 관점을 공유하세요.",
                "이번 글은 오해와 진실 형식으로 작성해주세요. 흔한 오해를 먼저 제시하고 올바른 정보를 설명하세요.",
            ]
            selected_structure = random.choice(structure_variations)
            prompt += f"\n\n**[글 구조 지침]**\n{selected_structure}\n이전에 작성된 다른 글들과 구조가 겹치지 않도록, 독창적인 흐름과 소제목을 사용해주세요."

            if not self.gemini_client:
                raise Exception("Gemini API 클라이언트가 설정되지 않았습니다. API 키를 확인해주세요.")
            
            # Gemini API 호출 (새로운 방식)
            from google.genai import types
            
            # 콘텐츠용 시스템 프롬프트 가져오기 (전환/정보성 분기)
            system_prompt_type = 'system_content'
            if (request_data.get('writing_type') or '').strip().lower() == 'informational':
                system_prompt_type = 'system_content_informational'
            try:
                system_prompt = self._get_prompt_template(system_prompt_type)
            except Exception:
                # 신규 시스템 프롬프트가 없다면 기본 system_content로 폴백
                system_prompt = self._get_prompt_template('system_content')

            # 의료법 준수 규칙 추가 (의료 관련 주제일 경우)
            topic_text = request_data.get('topic', '')
            if any(kw in topic_text for kw in MEDICAL_KEYWORDS):
                system_prompt += """

[의료법 준수 필수 규칙]
의료 관련 콘텐츠 작성 시 반드시 아래 규칙을 준수하세요:

1. 환자유도 금지: "지금 바로 예약하세요", "오늘 방문하세요", "전화주세요" 등 직접적인 환자 유도 문구를 사용하지 마세요.
2. 과장광고 금지: "최고", "최초", "유일", "100% 성공", "부작용 없는" 등 과장된 표현을 사용하지 마세요.
3. 치료 효과 보장 금지: 특정 시술/치료의 효과를 보장하는 표현을 사용하지 마세요. "개인에 따라 결과가 다를 수 있습니다"와 같은 단서를 포함하세요.
4. 비교광고 금지: 다른 의료기관이나 의료인을 비방하거나 비교하는 내용을 포함하지 마세요.
5. 경제적 유인 금지: "할인", "무료 상담", "이벤트 가격" 등 경제적 이익으로 환자를 유인하는 표현을 사용하지 마세요.
6. 전후 사진 주의: "전후 비교 사진"을 텍스트로 묘사하거나 요구하지 마세요.
7. 전문의 상담 안내: 글 끝에 "자세한 내용은 전문의와 상담하시기 바랍니다" 형태의 안내를 포함하세요.
8. CTA 제한: "상담 문의는 아래 연락처로 해주세요" 정도의 중립적 표현만 허용됩니다. 긴급성이나 압박감을 주는 CTA는 금지합니다.
"""

            # 블로그 본문 생성 모델
            model = "gemini-3-pro-preview"
            contents = [
                types.Content(
                    role="user",
                    parts=[
                        types.Part.from_text(text=prompt),
                    ],
                ),
            ]
            tools = [
                types.Tool(googleSearch=types.GoogleSearch(
                )),
            ]
            generate_content_config = types.GenerateContentConfig(
                temperature=1.3,
                thinking_config=types.ThinkingConfig(
                    thinking_level="HIGH",
                ),
                tools=tools,
                response_mime_type="text/plain",
                system_instruction=[
                    types.Part.from_text(text=system_prompt)
                ],
            )
            
            response = call_gemini_with_retry(
                self.gemini_client,
                model=model,
                contents=contents,
                config=generate_content_config
            )
            
            # 응답에서 본문 추출
            content_text = response.text if hasattr(response, 'text') else str(response)
            
            # 의료법 준수 문구 추가 (의료 관련 주제일 경우 자동 포함)
            topic = request_data.get('topic', '')
            is_medical = request_data.get('include_disclaimer', False) or any(kw in topic for kw in MEDICAL_KEYWORDS)
            if is_medical:
                content_text += self._get_medical_disclaimer()
            
            return content_text
            
        except Exception as e:
            print(f"본문 생성 실패: {e}")
            traceback.print_exc()
            raise Exception(f"본문 생성에 실패했습니다: {str(e)}")
    
    def _generate_images(self, request_data, selected_title, content_plan=None, task_id=None):
        """
        이미지 생성 (Imagen 모델 사용)
        Args:
            request_data: 사용자 입력 데이터
            selected_title: 선택된 제목
            content_plan: 생성된 본문 내용 (이미지 프롬프트 생성용)
        Returns:
            list: 생성된 이미지 URL 리스트 (파일 경로)
        """
        try:
            if not self.gemini_client:
                raise Exception("Gemini API 클라이언트가 설정되지 않았습니다. API 키를 확인해주세요.")
            
            from google.genai import types
            import base64
            import tempfile
            import os
            import uuid
            import json
            from datetime import datetime
            
            # 본문 내용이 있으면 이미지 프롬프트를 AI로 생성, 없으면 기본 프롬프트 사용
            if content_plan:
                image_prompts_list = self._generate_image_prompts_from_content(content_plan, request_data)
            else:
                # 기본 이미지 프롬프트 생성 (이 안에서 합성 여부 TRUE/FALSE를 결정하여 request_data에 저장)
                image_prompts_list = self._generate_default_image_prompts(selected_title or (request_data.get('topic', '') or ''), request_data)

            # 디버그: 생성된 이미지 프롬프트 전체 출력
            try:
                print(f"🧪 생성될 이미지 프롬프트 {len(image_prompts_list)}개:")
                for _i, _pp in enumerate(image_prompts_list, 1):
                    try:
                        _s = str(_pp).replace('\n', ' ').strip()
                    except Exception:
                        _s = str(_pp)
                    # 가독성을 위해 길이 제한
                    if len(_s) > 500:
                        _s_preview = _s[:500] + ' …'
                    else:
                        _s_preview = _s
                    print(f"  [{_i}] {_s_preview}")
            except Exception as _pe:
                print(f"프롬프트 디버그 출력 실패: {_pe}")

            # 원장님 사진 업로드 경로 (프롬프트별 합성 여부는 각 프롬프트에서 개별 판정)
            director_photo_path = (request_data or {}).get('director_photo_path') or ''
            
            images = []
            gemini_image_gen_model_name = "gemini-3.1-flash-image-preview"  # 이미지 생성 모델 (텍스트 입력 또는 텍스트+이미지 합성)

            # 이미지 프롬프트 리스트를 사용하여 이미지 생성 (동시 최대 10개)
            max_images = min(len(image_prompts_list), 10)

            from concurrent.futures import ThreadPoolExecutor, as_completed

            def generate_single(idx_prompt_pair):
                idx, prompt_text = idx_prompt_pair
                try:
                    if not prompt_text or not isinstance(prompt_text, str):
                        return (idx, None)
                    # 프롬프트별 합성 필요성(TRUE/FALSE) 판정
                    use_composite_for_prompt = False
                    if director_photo_path:
                        try:
                            print(f"🔍 이미지 {idx+1}: 원장님 사진 합성 필요성 판정 시작")
                            print(f"📝 판정 대상 프롬프트: {str(prompt_text)}")
                            
                            from google.genai import types as _types
                            classify_prompt = (
                                "아래 프롬프트를 참고하여, 원장님 얼굴이 필요한지 판단해주세요. doctor등과 같은 단어가 있으면 true, 없으면 false를 반환해주세요."
                                "한국어로 'true' 또는 'false'만 소문자로 반환하고, 다른 설명은 하지 마.\n\n"
                                f"이미지 프롬프트: {str(prompt_text)}\n"
                            )
                            
                            print(f"🤖 Gemini API로 합성 판정 요청 중...")
                            cls_resp = call_gemini_with_retry(
                                self.gemini_client,
                                model="gemini-2.5-flash",
                                contents=[_types.Content(role="user", parts=[_types.Part.from_text(text=classify_prompt)])],
                                config=_types.GenerateContentConfig(temperature=0.1, response_mime_type="text/plain"),
                            )
                            
                            cls_text = (getattr(cls_resp, 'text', None) or str(cls_resp) or '').strip().lower()
                            print(f"📋 Gemini 판정 응답: '{cls_text}'")
                            
                            use_composite_for_prompt = ('true' in cls_text) and ('false' not in cls_text)
                            print(f"✅ 최종 합성 판정 결과: {use_composite_for_prompt}")
                            
                        except Exception as _cse:
                            print(f"❌ 프롬프트별 합성 판정 실패(idx={idx}): {_cse}")
                            print(f"🔄 기본값으로 설정: 합성 사용 안함")
                            use_composite_for_prompt = False

                    # 합성 여부에 따른 분기(프롬프트별)
                    if use_composite_for_prompt and director_photo_path:
                        print(f"이미지 {idx+1}/{max_images}: Gemini 이미지 합성 API 사용 (원장님 사진 포함)")
                        try:
                            # 사용자 업로드 이미지를 로컬 파일로 로드
                            local_path = director_photo_path
                            if local_path.startswith('/'):
                                local_path = os.path.join('app', local_path.lstrip('/'))
                            if not os.path.isabs(local_path):
                                local_path = os.path.abspath(local_path)
                            print(f"📁 원장님 사진 로컬 경로 해석: {local_path} (exists={os.path.exists(local_path)})")
                            if not os.path.exists(local_path):
                                # 정적 경로 변형 대비 시도
                                alt = os.path.join('app', 'static', 'generated_images', os.path.basename(local_path))
                                local_path = alt if os.path.exists(alt) else local_path
                                print(f"📁 대체 경로 시도: {local_path} (exists={os.path.exists(local_path)})")

                            import mimetypes as _mimetypes
                            import io as _io
                            with open(local_path, 'rb') as _f:
                                _image_bytes = _f.read()
                            _mime_type = _mimetypes.guess_type(local_path)[0] or 'image/jpeg'

                            # Gemini generate_content (논-스트림) 구성 (이미지+텍스트 → 이미지 응답)
                            from google.genai import types as _types
                            _blob = _types.Blob(mime_type=_mime_type, data=_image_bytes)
                            _composite_prompt = (
                                "Generate a photorealistic image based on the scene described below. "
                                "The person in the attached reference photo must appear in the generated image. "
                                "CRITICAL REQUIREMENTS for the person:\n"
                                "- Preserve the EXACT facial features, skin tone, and overall appearance from the reference photo\n"
                                "- Maintain natural body proportions — do NOT stretch, shrink, or distort any body parts\n"
                                "- The person is Korean — keep their Korean ethnicity and appearance\n"
                                "- The face must look natural and human — avoid uncanny valley effects\n"
                                "- Match the lighting on the face with the scene's lighting\n\n"
                                "STRICT: The image must contain NO text, letters, words, logos, or written content of any kind "
                                "on any surface including clothing, walls, equipment, or badges.\n\n"
                                f"Scene description: {str(prompt_text)}"
                            )
                            _contents = [
                                _types.Content(
                                    role="user",
                                    parts=[
                                        _types.Part(inline_data=_blob),
                                        _types.Part.from_text(text=_composite_prompt),
                                    ],
                                )
                            ]
                            _config = _types.GenerateContentConfig(
                                temperature=0.4,
                                response_modalities=["IMAGE", "TEXT"],
                                image_config=_types.ImageConfig(
                                    image_size="1K",
                                ),
                            )

                            # 재시도 래퍼 사용
                            image_generation_response = call_gemini_with_retry(
                                self.gemini_client,
                                model="gemini-3.1-flash-image-preview",
                                contents=_contents,
                                config=_config,
                            )

                            # 응답에서 이미지 파트 추출
                            img_part_data = None
                            try:
                                if (
                                    getattr(image_generation_response, 'candidates', None) and
                                    image_generation_response.candidates[0].content and
                                    image_generation_response.candidates[0].content.parts
                                ):
                                    for _part in image_generation_response.candidates[0].content.parts:
                                        _inline = getattr(_part, 'inline_data', None)
                                        if (
                                            _inline is not None and
                                            hasattr(_inline, 'mime_type') and isinstance(_inline.mime_type, str) and _inline.mime_type.startswith('image/') and
                                            hasattr(_inline, 'data')
                                        ):
                                            img_part_data = _inline.data
                                            break
                            except Exception as _parse_e:
                                print(f"Gemini 응답 파싱 실패: {_parse_e}")

                        except Exception as e:
                            print(f"Gemini 이미지 생성 실패: {e}")
                            img_part_data = None

                        if img_part_data:
                            try:
                                print(f"🖼️ 합성 응답 이미지 바이트 길이: {len(img_part_data)}")
                            except Exception:
                                pass
                            # 파일 저장
                            current_task_id = task_id or str(uuid.uuid4())
                            image_filename = self._generate_image_filename(current_task_id, idx+1)
                            # 바이트를 파일로 저장 (JPEG 변환)
                            try:
                                from PIL import Image as _PIL, ImageFile as _ImageFile
                                import io
                                _ImageFile.LOAD_TRUNCATED_IMAGES = True
                                img = _PIL.open(io.BytesIO(img_part_data))
                                if img.mode in ('RGBA','LA','P'):
                                    bg = _PIL.new('RGB', img.size, (255,255,255))
                                    if img.mode == 'P':
                                        img = img.convert('RGBA')
                                    bg.paste(img, mask=img.split()[-1] if img.mode=='RGBA' else None)
                                    img = bg
                                path = self._save_image_to_file_bytes(img, image_filename)
                                if path:
                                    return (idx, f"/static/generated_images/{image_filename}")
                            except Exception as _save_e:
                                print(f"합성 이미지 저장 실패: {_save_e}")
                        # 합성 실패 시 일반 Imagen으로 폴백
                        print("합성 실패, Imagen 폴백 시도")
                    else:
                        print(f"이미지 {idx+1}/{max_images}: Gemini 3 Pro Image Preview API 사용")
                    prompt_preview = str(prompt_text)[:100]
                    print(f"프롬프트: {prompt_preview}...")

                    # 이미지 생성 프롬프트에 한국인 지시 + 글자 금지 + 다양성 강화
                    _final_prompt = (
                        f"{str(prompt_text)}\n\n"
                        "STRICT RULES:\n"
                        "1. All people in this image must be Korean. Do not generate Western or non-Korean faces.\n"
                        "2. The image must contain ABSOLUTELY NO TEXT, letters, words, logos, watermarks, signs, "
                        "banners, labels, captions, or any form of written content in ANY language. "
                        "This includes text on clothing, walls, equipment, screens, or any surface.\n"
                        "3. Generate a unique, creative composition. Avoid generic stock-photo-style images."
                    )

                    # Gemini 이미지 생성 (텍스트만으로)
                    from google.genai import types as _types
                    _contents = [
                        _types.Content(
                            role="user",
                            parts=[
                                _types.Part.from_text(text=_final_prompt),
                            ],
                        )
                    ]
                    _config = _types.GenerateContentConfig(
                        temperature=0.4,
                        top_p=0.95,
                        response_modalities=["IMAGE", "TEXT"],
                        image_config=_types.ImageConfig(
                            image_size="1K",
                            aspect_ratio="16:9",
                        ),
                    )

                    image_response = call_gemini_with_retry(
                        self.gemini_client,
                        model=gemini_image_gen_model_name,
                        contents=_contents,
                        config=_config,
                    )

                    # 응답에서 이미지 파트 추출
                    img_part_data = None
                    try:
                        if (
                            getattr(image_response, 'candidates', None) and
                            image_response.candidates[0].content and
                            image_response.candidates[0].content.parts
                        ):
                            for _part in image_response.candidates[0].content.parts:
                                _inline = getattr(_part, 'inline_data', None)
                                if (
                                    _inline is not None and
                                    hasattr(_inline, 'mime_type') and isinstance(_inline.mime_type, str) and _inline.mime_type.startswith('image/') and
                                    hasattr(_inline, 'data')
                                ):
                                    img_part_data = _inline.data
                                    break
                    except Exception as _parse_e:
                        print(f"Gemini 응답 파싱 실패: {_parse_e}")

                    if img_part_data:
                        try:
                            print(f"🖼️ 이미지 바이트 길이: {len(img_part_data)}")
                        except Exception:
                            pass
                        # 파일 저장
                        current_task_id = task_id or str(uuid.uuid4())
                        image_filename = self._generate_image_filename(current_task_id, idx+1)
                        # 바이트를 파일로 저장 (JPEG 변환)
                        try:
                            from PIL import Image as _PIL, ImageFile as _ImageFile
                            import io
                            _ImageFile.LOAD_TRUNCATED_IMAGES = True
                            img = _PIL.open(io.BytesIO(img_part_data))
                            if img.mode in ('RGBA','LA','P'):
                                bg = _PIL.new('RGB', img.size, (255,255,255))
                                if img.mode == 'P':
                                    img = img.convert('RGBA')
                                bg.paste(img, mask=img.split()[-1] if img.mode=='RGBA' else None)
                                img = bg
                            path = self._save_image_to_file_bytes(img, image_filename)
                            if path:
                                return (idx, f"/static/generated_images/{image_filename}")
                        except Exception as _save_e:
                            print(f"이미지 저장 실패: {_save_e}")
                except Exception as e:
                    print(f"이미지 {idx+1} 생성 실패: {e}")
                return (idx, None)

            with ThreadPoolExecutor(max_workers=max_images or 1) as executor:
                futures = [executor.submit(generate_single, (i, image_prompts_list[i] if i < len(image_prompts_list) else image_prompts_list[0])) for i in range(max_images)]
                results = []
                for fut in as_completed(futures):
                    try:
                        idx, url = fut.result()
                        results.append((idx, url))
                    except Exception as e:
                        print(f"이미지 Future 처리 실패: {e}")
                # 원래 인덱스 순서로 정렬 후 URL만 추출
                results.sort(key=lambda x: x[0])
                for _, url in results:
                    if url:
                        images.append(url)

            if not images:
                print("이미지 생성 실패: 생성된 이미지가 없습니다")
                return []
            return images
            
        except Exception as e:
            print(f"이미지 생성 전체 실패: {e}")
            traceback.print_exc()
            return []
    
    def _generate_image_prompts_from_content(self, content_plan, request_data):
        """
        본문 내용에서 플레이스홀더를 추출하고 이미지 프롬프트를 생성
        Args:
            content_plan: 생성된 본문 내용
            request_data: 사용자 입력 데이터
        Returns:
            list: 생성된 이미지 프롬프트 리스트
        """
        try:
            if not self.gemini_client:
                print(f"Warning: Gemini 클라이언트가 설정되지 않았습니다.")
                # Fallback: 기본 프롬프트 반환
                return [f"Professional blog image related to {request_data.get('topic', 'the topic')}"]
            
            from google.genai import types
            import json
            import re
            
            # 본문에서 이미지 플레이스홀더 추출
            placeholders = self._extract_image_placeholders(content_plan)
            
            if not placeholders:
                print("⚠️ 본문에서 이미지 플레이스홀더를 찾을 수 없습니다. 기본 이미지 프롬프트를 생성합니다.")
                # 플레이스홀더가 없는 경우 기본 방식으로 이미지 프롬프트 생성
                return self._generate_default_image_prompts(content_plan, request_data)
            
            print(f"📍 발견된 이미지 플레이스홀더: {len(placeholders)}개")
            for i, placeholder in enumerate(placeholders, 1):
                print(f"  {i}. {placeholder}")
            
            # 플레이스홀더를 기반으로 이미지 프롬프트 생성
            # 원장님 사진이 없는 경우 얼굴이 보이지 않고 가운에 글자도 없게 하는 강화된 제약
            no_face_clause_en = ""
            try:
                if not ((request_data or {}).get('director_photo_path')):
                    no_face_clause_en = "\n- If no director photo is provided, NEVER show faces or heads. Frame from neck/shoulders down only\n- Medical uniforms and white coats must be COMPLETELY blank with NO text, logos, badges, or any written content\n- Crop tightly to avoid any facial features or head area\n환하게 미소 짓고 있는 원장님의 프로필 와 같은 내용이 들어가도 절대 얼굴이 보이면 안됩니다."
            except Exception:
                pass

            # 섹션/문맥 포함 플레이스홀더 수집
            ph_with_ctx = self._collect_placeholders_with_context(content_plan) or []
            # ph_with_ctx가 비어있거나 개수가 다르면 텍스트만으로도 진행 가능하도록 폴백
            use_ctx = len(ph_with_ctx) == len(placeholders) and len(ph_with_ctx) > 0

            import json as _json
            placeholders_input_json = ""
            if use_ctx:
                # 컨텍스트 JSON을 프롬프트에 포함
                compact_items = []
                for item in ph_with_ctx:
                    compact_items.append({
                        "index": int(item.get("index", 0)),
                        "placeholder_text": str(item.get("placeholder_text", ""))[:300],
                        "section_title": str(item.get("section_title", ""))[:200],
                        "context_snippet": str(item.get("context_snippet", ""))[:600],
                    })
                placeholders_input_json = _json.dumps({"placeholders": compact_items}, ensure_ascii=False)

            # 줄바꿈 처리를 위한 변수
            placeholder_list = "\n".join([f"{i+1}. {placeholder}" for i, placeholder in enumerate(placeholders)]) if not use_ctx else ""
            placeholders_json_section = f"INPUT_PLACEHOLDERS_JSON:\n{placeholders_input_json}" if use_ctx else ""

            prompt_for_image_generation = f"""
Based on the following image placeholders found in the blog content, generate detailed image prompts for each placeholder.{" Use the provided section_title and context_snippet for each item to tailor the prompt precisely to the section's meaning and nearby context." if use_ctx else ""}

대표 원장 사진이 필요하다면, 해당 프롬프트에 원장님 사진을 포함해달라고 하는 프롬프트를 원문 프롬프트 뒤에 생성해주세요.
원장님은 여자인지 남자인지 모르니까 성별에대한건 명시하지마세요.
이미지에는 글자가 절대 들어가면 안됩니다.
만약 원장님 사진이 들어가야 한다면, 한국인인것을 명시해주세요.
gif 파일은 절대 생성하지 마세요.
약력도 넣지 마세요.

**CRITICAL REQUIREMENTS:**
- Images must NOT contain any text, letters, words, or written content whatsoever
- All image prompts must be written in English
- Focus on visual elements, objects, scenes, and compositions only
- Avoid any textual overlays, signs, banners, or readable content in the images
- EVERY prompt that includes people MUST explicitly specify "Korean" ethnicity (e.g., "a Korean doctor", "Korean patient", "Korean woman"). Never leave ethnicity unspecified.
{no_face_clause_en}

**Image Placeholders to convert:**{("" if not use_ctx else " (see JSON below)")}
{placeholder_list}

{placeholders_json_section}

**Context (Blog Topic):** {request_data.get('topic', '')}
**Target Audience:** {request_data.get('target_audience', '')}

Generate comprehensive, detailed prompts in English that describe visual scenes, product presentations, lifestyle contexts, and atmospheric elements without any textual components.

Return your response in the following JSON format:
{{
    "image_prompts": [
        {{"index": 0, "prompt": "Detailed English prompt tailored to placeholder 0"}},
        {{"index": 1, "prompt": "Detailed English prompt tailored to placeholder 1"}},
        ...
    ]
}}

IMPORTANT REQUIREMENTS:
- Return ONLY valid JSON, no code blocks or markdown formatting
- Generate exactly {len(placeholders)} items in image_prompts
- Each item MUST be an object with fields: index (number), prompt (string)
- The index MUST match the input order (0..{len(placeholders)-1})
- Make each prompt specific to its corresponding placeholder{" using section_title and context_snippet" if use_ctx else ""}
            """
                        
            # 이미지 프롬프트 생성 모델
            model = "gemini-3-pro-preview"
            contents = [
                types.Content(
                    role="user",
                    parts=[
                        types.Part.from_text(text=prompt_for_image_generation),
                    ],
                ),
            ]
            tools = [
                types.Tool(googleSearch=types.GoogleSearch()),
            ]
            generate_content_config = types.GenerateContentConfig(
                temperature=1.1,
                thinking_config=types.ThinkingConfig(
                    thinking_level="HIGH",
                ),
                tools=tools,
                response_mime_type="text/plain",
            )
            
            print("🎨 플레이스홀더 기반 이미지 프롬프트 생성 중...")
            response = call_gemini_with_retry(
                self.gemini_client,
                model=model,
                contents=contents,
                config=generate_content_config
            )
            
            # 응답에서 JSON 파싱
            content_text = response.text if hasattr(response, 'text') else str(response)
            print(f"이미지 프롬프트 생성 응답: {content_text[:200]}...")
            
            try:
                # JSON 파싱 시도
                json_start = content_text.find('{')
                json_end = content_text.rfind('}') + 1
                if json_start != -1 and json_end != -1:
                    json_str = content_text[json_start:json_end]
                    response_data = json.loads(json_str)
                    if isinstance(response_data, dict) and 'image_prompts' in response_data:
                        raw_prompts = response_data['image_prompts']
                        # index, prompt 형태 우선 처리
                        indexed_items = []
                        image_prompts_list = []
                        has_index = False
                        for item in raw_prompts:
                            if isinstance(item, dict) and ('prompt' in item):
                                if 'index' in item:
                                    try:
                                        idx_val = int(item.get('index', 0))
                                        indexed_items.append((idx_val, str(item.get('prompt', ''))))
                                        has_index = True
                                    except Exception:
                                        image_prompts_list.append(str(item.get('prompt', '')))
                                else:
                                    image_prompts_list.append(str(item.get('prompt', '')))
                            elif isinstance(item, str):
                                image_prompts_list.append(item)
                            else:
                                image_prompts_list.append(str(item))

                        if has_index and indexed_items:
                            indexed_items.sort(key=lambda x: x[0])
                            image_prompts_list = [p for _, p in indexed_items]

                        print(f"✅ {len(image_prompts_list)}개의 이미지 프롬프트 생성 완료")
                        return image_prompts_list
                    else:
                        raise ValueError("올바른 JSON 형식이 아닙니다")
                else:
                    raise ValueError("JSON을 찾을 수 없습니다")
                        
            except (json.JSONDecodeError, ValueError) as e:
                print(f"JSON 파싱 실패: {e}")
                # Fallback: 섹션 문맥 기반 간단 프롬프트 생성
                fallback_prompts = []
                neckdown_suffix = " (neck-down composition, no faces visible)" if not ((request_data or {}).get('director_photo_path')) else ""
                if use_ctx and ph_with_ctx:
                    for item in ph_with_ctx:
                        sec = (item.get("section_title") or "").strip()
                        ph = (item.get("placeholder_text") or "").strip()
                        ctx = (item.get("context_snippet") or "").strip()
                        if len(ctx) > 300:
                            ctx = ctx[:300] + " …"
                        prompt_text = (
                            f"High-quality, professional medical/healthcare image for the section '{sec}'. "
                            f"Depict: {ph}. Context: {ctx}. No text elements.{neckdown_suffix}"
                        ).strip()
                        fallback_prompts.append(prompt_text)
                else:
                    for placeholder in placeholders:
                        simple_prompt = f"Professional medical/healthcare image representing: {placeholder}{neckdown_suffix}"
                        fallback_prompts.append(simple_prompt)

                if fallback_prompts:
                    print(f"✅ Fallback으로 {len(fallback_prompts)}개의 이미지 프롬프트 생성")
                    return fallback_prompts
                else:
                    # 최종 fallback
                    return [f"Professional blog image related to {request_data.get('topic', 'the topic')}"]
            
        except Exception as e:
            print(f"이미지 프롬프트 생성 실패: {e}")
            traceback.print_exc()
            # Fallback: 기본 프롬프트 반환
            return [f"Professional blog image related to {request_data.get('topic', 'the topic')}"]
    
    def _get_prompt_template(self, prompt_type):
        """
        프롬프트 템플릿 가져오기 (DB에서만)
        Args:
            prompt_type: 프롬프트 타입 (title, content, image, system)
        Returns:
            str: 프롬프트 템플릿
        """
        try:
            prompt = AIWriterPrompt.query.filter_by(type=prompt_type, is_active=True).first()
            if prompt:
                return prompt.template
            else:
                raise Exception(f"{prompt_type} 타입의 활성화된 프롬프트가 DB에 없습니다.")
        except Exception as e:
            print(f"프롬프트 템플릿 조회 실패: {e}")
            raise Exception(f"프롬프트 템플릿을 가져올 수 없습니다: {str(e)}")
    

    
    def _parse_titles_from_response(self, response_text):
        """
        API 응답에서 제목들을 파싱
        Args:
            response_text: API 응답 텍스트
        Returns:
            list: 파싱된 제목 리스트
        """
        import re
        titles = []
        lines = response_text.strip().split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # 구분선 패턴 체크 (---, ===, --- 등) - 먼저 제외
            if re.match(r'^[-=~_]{2,}$', line):
                # 구분선은 제목이 아님
                continue
            
            # 번호가 있는 줄에서 제목 추출
            if line[0].isdigit() or line.startswith('•') or line.startswith('*'):
                # 번호 패턴 제거 (1., 2., 3. 등)
                title = re.sub(r'^\d+[\.\)]\s*', '', line)
                # 불릿 포인트 제거
                for prefix in ['•', '*']:
                    if title.startswith(prefix):
                        title = title[len(prefix):].strip()
                        break
                
                if title and len(title.strip()) >= 2:
                    titles.append(title)
            
            # '-'로 시작하는 경우: 구분선이 아닌 실제 제목인지 확인
            elif line.startswith('-'):
                # '-' 다음이 공백이거나 또 '-'가 아니고, 실제 텍스트가 있는 경우만 제목으로 인식
                # 예: "- 제목" (O), "---" (X), "--" (X)
                stripped = line[1:].strip()
                if stripped and not stripped.startswith('-') and len(stripped) >= 2:
                    # '-' 다음에 실제 제목이 있음
                    titles.append(stripped)
        
        # 최소 3개는 보장
        while len(titles) < 3:
            titles.append(f"제목 {len(titles) + 1}")
        
        return titles[:5]  # 최대 5개
    

    
    def _extract_image_placeholders(self, content):
        """
        본문에서 이미지 플레이스홀더 추출
        Args:
            content: 본문 내용
        Returns:
            list: 추출된 플레이스홀더 설명 리스트
        """
        import re
        
        # [IMAGE:설명] 형태의 플레이스홀더 찾기
        pattern = r'\[IMAGE:([^\]]+)\]'
        matches = re.findall(pattern, content, re.IGNORECASE)
        
        # 중복 제거하고 순서 유지
        placeholders = []
        for match in matches:
            if match.strip() not in placeholders:
                placeholders.append(match.strip())
        
        return placeholders

    def _collect_placeholders_with_context(self, content: str):
        """
        본문에서 플레이스홀더별 섹션 제목과 주변 문맥을 수집
        - 섹션: 마크다운 헤더(#, ##, ###)를 우선 사용, 없으면 직전 비어있지 않은 제목성 라인 사용
        - 문맥: 플레이스홀더가 포함된 문단과 인접 문단을 합쳐 1~2개로 스니펫 구성
        Returns:
            list[dict]: [ {index, placeholder_text, section_title, context_snippet}, ... ]
        """
        import re

        if not content:
            return []

        lines = content.splitlines()

        # 문단 나누기: 빈 줄 기준
        paragraphs = []
        current_para = []
        for ln in lines:
            if ln.strip() == "":
                if current_para:
                    paragraphs.append("\n".join(current_para).strip())
                    current_para = []
            else:
                current_para.append(ln)
        if current_para:
            paragraphs.append("\n".join(current_para).strip())

        # 각 문단의 대표 헤더(섹션 제목) 추적
        def extract_header(text: str) -> str:
            # 마크다운 헤더 라인 추출
            for l in text.splitlines():
                s = l.strip()
                if s.startswith("#"):
                    # '#', '##', '###' 등 제거
                    return s.lstrip("#").strip()
            return ""

        # 라인 기반으로 섹션 타이틀을 유지하면서 플레이스홀더 위치 찾기
        section_title = ""
        line_section_titles = []
        for l in lines:
            s = l.strip()
            if s.startswith("#"):
                section_title = s.lstrip("#").strip()
            line_section_titles.append(section_title)

        # 문단별로 플레이스홀더 검색
        placeholder_pattern = re.compile(r'\[IMAGE:([^\]]+)\]', re.IGNORECASE)
        results = []
        index_counter = 0
        line_index = 0

        # 문단 시작 라인 인덱스 계산
        para_start_line_indexes = []
        acc = 0
        for p in paragraphs:
            # 문단의 라인 수
            cnt = len(p.splitlines())
            # 다음 비어있는 줄 하나를 감안하면 정확한 매핑이 어려울 수 있으나,
            # 섹션 타이틀은 대략적인 근접 라인에 의해 충분히 매핑 가능
            para_start_line_indexes.append(acc)
            # 문단+빈줄 가정(+1)은 하지 않음. 이미 빈줄은 분리됨.
            acc += cnt + 1  # 실제 라인 추정(완벽 매칭은 아니어도 섹션 타이틀 근사치로 충분)

        for pi, para in enumerate(paragraphs):
            # 해당 문단의 대표 섹션 타이틀 추정
            approx_line = para_start_line_indexes[pi] if pi < len(para_start_line_indexes) else 0
            sec = ""
            if line_section_titles:
                approx_line = max(0, min(approx_line, len(line_section_titles) - 1))
                sec = line_section_titles[approx_line] or extract_header(para) or ""
            else:
                sec = extract_header(para) or ""

            # 현재 문단에서 플레이스홀더 매칭
            for m in placeholder_pattern.finditer(para):
                ph_text = (m.group(1) or "").strip()

                # 문맥 스니펫: 현재 문단 + 이전 문단(있으면) 중 핵심 1~2개 합성
                ctx_candidates = []
                if pi > 0:
                    ctx_candidates.append(paragraphs[pi - 1])
                ctx_candidates.append(para)
                # 간단한 길이 제한
                ctx_snippet = "\n".join(ctx_candidates).strip()
                if len(ctx_snippet) > 800:
                    ctx_snippet = ctx_snippet[:800] + " …"

                results.append({
                    "index": index_counter,
                    "placeholder_text": ph_text,
                    "section_title": sec,
                    "context_snippet": ctx_snippet
                })
                index_counter += 1

        return results
    
    def _replace_image_placeholders(self, content, images):
        """
        본문의 이미지 플레이스홀더를 실제 이미지 마크다운으로 치환
        Args:
            content: 본문 내용
            images: 생성된 이미지 URL 리스트
        Returns:
            str: 이미지가 삽입된 본문
        """
        import re
        
        if not images:
            # 이미지가 없으면 플레이스홀더만 제거
            pattern = r'\[IMAGE:[^\]]+\]'
            return re.sub(pattern, '', content, flags=re.IGNORECASE)
        
        # 플레이스홀더 찾기
        pattern = r'\[IMAGE:([^\]]+)\]'
        placeholders = re.findall(pattern, content, re.IGNORECASE)
        
        # 플레이스홀더를 이미지 마크다운으로 치환
        updated_content = content
        image_index = 0
        
        for placeholder in placeholders:
            if image_index < len(images):
                # 이미지 마크다운 생성
                image_url = images[image_index]
                image_markdown = f'\n\n![{placeholder}]({image_url})\n*{placeholder}*\n\n'
                
                # 첫 번째 매칭되는 플레이스홀더를 이미지로 치환
                placeholder_pattern = rf'\[IMAGE:{re.escape(placeholder)}\]'
                updated_content = re.sub(
                    placeholder_pattern, 
                    image_markdown, 
                    updated_content, 
                    count=1, 
                    flags=re.IGNORECASE
                )
                
                image_index += 1
            else:
                # 이미지가 부족하면 플레이스홀더 제거
                placeholder_pattern = rf'\[IMAGE:{re.escape(placeholder)}\]'
                updated_content = re.sub(
                    placeholder_pattern, 
                    '', 
                    updated_content, 
                    count=1, 
                    flags=re.IGNORECASE
                )
        
        return updated_content
    
    def _generate_default_image_prompts(self, content_plan, request_data):
        """
        플레이스홀더가 없을 때 기본 이미지 프롬프트 생성
        Args:
            content_plan: 본문 내용
            request_data: 사용자 입력 데이터
        Returns:
            list: 기본 이미지 프롬프트 리스트
        """
        try:
            if not self.gemini_client:
                # Fallback: 주제 기반 기본 프롬프트
                topic = request_data.get('topic', 'healthcare')
                return [
                    f"Professional Korean medical consultation scene related to {topic}",
                    f"Modern Korean healthcare facility interior for {topic}",
                    f"Medical equipment and tools used in {topic}",
                    f"Clean treatment room setup for {topic} procedures in a Korean clinic",
                    f"Close-up of Korean hands demonstrating {topic} tools (no faces)",
                    f"Reception or waiting area ambiance in a Korean clinic aligned with {topic}",
                    f"Sterile instrument tray prepared for {topic}",
                    f"Step-by-step demonstration props for {topic} (no text)",
                    f"Korean lifestyle context showing outcome of {topic} (no faces)",
                    f"Minimalist medical illustration style for {topic} (no text)",
                ]
            
            from google.genai import types
            import json

            # 원장님 사진이 없는 경우, 얼굴이 보이지 않고 가운에 글자도 없게 하는 강화된 제약
            no_face_clause = ""
            try:
                if not ((request_data or {}).get('director_photo_path')):
                    no_face_clause = "\n- If no director photo is provided, NEVER show faces or heads. Frame from neck/shoulders down only\n- Medical uniforms and white coats must be COMPLETELY blank with NO text, logos, badges, or any written content\n- Crop tightly to avoid any facial features or head area\n 환하게 미소 짓고 있는 원장님의 프로필 와 같은 내용이 들어가도 절대 얼굴이 보이면 안됩니다."
            except Exception:
                pass

            # 기본 이미지 프롬프트 생성을 위한 프롬프트
            prompt_for_image_generation = f"""
Based on this blog content about "{request_data.get('topic', '')}", generate 10 relevant image prompts.

**CRITICAL REQUIREMENTS:**
- Images must NOT contain any text, letters, words, or written content whatsoever
- All image prompts must be written in English
- Focus on visual elements, objects, scenes, and compositions only
- Avoid any textual overlays, signs, banners, or readable content in the images
- EVERY prompt that includes people MUST explicitly specify "Korean" ethnicity (e.g., "a Korean doctor", "Korean patient", "Korean woman"). Never leave ethnicity unspecified.
{no_face_clause}

**Blog Topic:** {request_data.get('topic', '')}
**Target Audience:** {request_data.get('target_audience', '')}
**Content:** {content_plan}

Generate comprehensive, detailed prompts in English that describe visual scenes, product presentations, lifestyle contexts, and atmospheric elements without any textual components.

Return your response in the following JSON format:
{{
    "image_prompts": [
        "Professional medical scene 1",
        "Healthcare facility interior 2", 
        "Medical consultation scene 3"
    ]
}}

IMPORTANT REQUIREMENTS:
- Return ONLY valid JSON, no code blocks or markdown formatting
- Generate exactly 10 diverse, high-quality image prompts
- Each prompt should be specific to the blog topic and content
            """
            
            # 기본 이미지 프롬프트 생성 모델
            model = "gemini-3-pro-preview"
            contents = [
                types.Content(
                    role="user",
                    parts=[
                        types.Part.from_text(text=prompt_for_image_generation),
                    ],
                ),
            ]
            generate_content_config = types.GenerateContentConfig(
                temperature=1.1,
                thinking_config=types.ThinkingConfig(
                    thinking_level="HIGH",
                ),
                response_mime_type="text/plain",
            )
            
            print("🎨 기본 이미지 프롬프트 생성 중...")
            response = call_gemini_with_retry(
                self.gemini_client,
                model=model,
                contents=contents,
                config=generate_content_config
            )
            
            # 응답에서 JSON 파싱
            content_text = response.text if hasattr(response, 'text') else str(response)
            
            try:
                json_start = content_text.find('{')
                json_end = content_text.rfind('}') + 1
                if json_start != -1 and json_end != -1:
                    json_str = content_text[json_start:json_end]
                    response_data = json.loads(json_str)
                    if isinstance(response_data, dict) and 'image_prompts' in response_data:
                        return response_data['image_prompts']
            except:
                pass
            
            # Fallback
            topic = request_data.get('topic', 'healthcare')
            neckdown_suffix = " (neck-down composition, no faces visible, blank white medical coat with no text)" if not ((request_data or {}).get('director_photo_path')) else ""
            korean_prefix = "Korean "
            return [
                f"Professional {korean_prefix}medical consultation scene related to {topic}{neckdown_suffix}",
                f"Modern {korean_prefix}healthcare facility interior for {topic}{neckdown_suffix}",
                f"Medical equipment and tools used in {topic}{neckdown_suffix}",
                f"Clean treatment room setup for {topic} in a {korean_prefix}clinic{neckdown_suffix}",
                f"Close-up of {korean_prefix}hands demonstrating {topic} tools{neckdown_suffix}",
                f"Reception or waiting area ambiance in a {korean_prefix}clinic aligned with {topic}{neckdown_suffix}",
                f"Sterile instrument tray prepared for {topic}{neckdown_suffix}",
                f"Step-by-step demonstration props for {topic} (no text){neckdown_suffix}",
                f"Outcome-oriented {korean_prefix}lifestyle context for {topic} (no faces){neckdown_suffix}",
                f"Minimalist medical illustration style for {topic} (no text){neckdown_suffix}",
            ]

        except Exception as e:
            print(f"기본 이미지 프롬프트 생성 실패: {e}")
            # 최종 Fallback
            topic = request_data.get('topic', 'healthcare')
            neckdown_suffix = " (neck-down composition, no faces visible, blank white medical coat with no text)" if not ((request_data or {}).get('director_photo_path')) else ""
            korean_prefix = "Korean "
            return [
                f"Professional {korean_prefix}medical consultation scene related to {topic}{neckdown_suffix}",
                f"Modern {korean_prefix}healthcare facility interior for {topic}{neckdown_suffix}",
                f"Medical equipment and tools used in {topic}{neckdown_suffix}",
                f"Clean treatment room setup for {topic} in a {korean_prefix}clinic{neckdown_suffix}",
                f"Close-up of {korean_prefix}hands demonstrating {topic} tools{neckdown_suffix}",
                f"Reception or waiting area ambiance in a {korean_prefix}clinic aligned with {topic}{neckdown_suffix}",
                f"Sterile instrument tray prepared for {topic}{neckdown_suffix}",
                f"Step-by-step demonstration props for {topic} (no text){neckdown_suffix}",
                f"Outcome-oriented {korean_prefix}lifestyle context for {topic} (no faces){neckdown_suffix}",
                f"Minimalist medical illustration style for {topic} (no text){neckdown_suffix}",
            ]

    # -----------------------------
    # YouTube → 5s GIF 생성 유틸
    # -----------------------------
    def _generate_gifs_from_youtube_many(self, youtube_url: str, start_list, task_id: str):
        """
        하나의 원본 영상 URL을 한 번만 확보/다운로드하여 여러 시작구간 GIF를 만듭니다.
        1) 스트리밍 원격 컷(ffmpeg -ss -t -i remote)으로 모두 시도
        2) 필요 시 한 번만 로컬로 다운로드하고, 그 파일을 재사용하여 여러 구간 컷/팔레트/사용
        """
        try:
            if not start_list:
                return []

            # ffmpeg 경로 설정 공통
            try:
                import imageio_ffmpeg, shutil
                ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
                system_ffmpeg = shutil.which('ffmpeg')
                if system_ffmpeg and os.path.exists(system_ffmpeg):
                    ffmpeg_exe = system_ffmpeg
                try:
                    from moviepy.config import change_settings
                    change_settings({"FFMPEG_BINARY": ffmpeg_exe})
                except Exception:
                    os.environ["IMAGEIO_FFMPEG_EXE"] = ffmpeg_exe
            except Exception as _e:
                print(f"ffmpeg 경로 설정 경고: {_e}")

            video_id = self._extract_video_id(youtube_url)
            if not video_id:
                return []

            # 한 번만 영상 원본 URL 확보
            video_url = self._fetch_youtube_fastdown_url(video_id)
            if not video_url:
                video_url = self._fetch_youtube_720p_url(video_id)
            if not video_url:
                print("720p 영상 URL을 찾지 못했습니다")
                return []

            # 우선 원격 컷으로 모두 시도 → 실패가 많으면 로컬 다운로드 1회 수행 후 재사용
            save_dir = os.path.join("app", "static", "generated_images")
            os.makedirs(save_dir, exist_ok=True)

            def make_filename(start_seconds: int):
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                return os.path.join(save_dir, f"gif_{task_id[:8]}_{timestamp}_{start_seconds}.gif")

            def run_ffmpeg(args, label):
                import subprocess, time as _t
                t0 = _t.time()
                try:
                    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
                    elapsed = _t.time() - t0
                    err_tail = (p.stderr.decode(errors='ignore')[-240:] if p.stderr else '').strip()
                    print(f"ffmpeg {label} OK in {elapsed:.2f}s | tail=\n{err_tail}")
                    return True
                except Exception as sub_err:
                    elapsed = _t.time() - t0
                    tail = ''
                    try:
                        tail = sub_err.stderr.decode(errors='ignore')[-240:].strip()
                    except Exception:
                        pass
                    print(f"ffmpeg {label} FAIL in {elapsed:.2f}s -> {repr(sub_err)} | tail=\n{tail}")
                    return False

            generated = []
            done_starts = set()
            remote_failed = False

            # 1) 원격 컷 공통 옵션
            common_headers = (
                "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120 Safari/537.36\r\n"
                "Accept: */*\r\nAccept-Language: en-US,en;q=0.9,ko;q=0.8\r\n"
                "Referer: https://www.youtube.com/\r\nOrigin: https://www.youtube.com\r\n"
                "Connection: keep-alive\r\n"
            )

            for start_str in start_list:
                start_seconds = self._parse_hhmmss_to_seconds(start_str)
                if start_seconds is None:
                    continue
                gif_path = make_filename(start_seconds)
                trimmed = gif_path.replace('.gif', '_trim.mp4')
                palette = gif_path.replace('.gif', '_palette.png')

                # 원격 컷 시도
                ok_trim = run_ffmpeg([
                    ffmpeg_exe, '-y',
                    '-user_agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
                    '-headers', common_headers,
                    '-ss', str(start_seconds), '-i', video_url, '-t', '5',
                    '-an', '-vf', 'fps=12,scale=-2:480:flags=lanczos', '-pix_fmt', 'yuv420p',
                    trimmed
                ], label=f'trim_remote@{start_seconds}')
                if not ok_trim:
                    # 최소 헤더 재시도
                    ok_trim = run_ffmpeg([
                        ffmpeg_exe, '-y',
                        '-user_agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
                        '-ss', str(start_seconds), '-i', video_url, '-t', '5',
                        '-an', '-vf', 'fps=12,scale=-2:480:flags=lanczos', '-pix_fmt', 'yuv420p',
                        trimmed
                    ], label=f'trim_remote_min@{start_seconds}')

                ok = False
                if ok_trim and os.path.exists(trimmed) and os.path.getsize(trimmed) > 0:
                    ok_pal = run_ffmpeg([ffmpeg_exe, '-y', '-i', trimmed, '-vf', 'fps=12,scale=-2:480:flags=lanczos,palettegen', palette],
                                        label=f'palettegen_remote@{start_seconds}')
                    if ok_pal and os.path.exists(palette) and os.path.getsize(palette) > 0:
                        os.makedirs(os.path.dirname(gif_path), exist_ok=True)
                        ok_use = run_ffmpeg([
                            ffmpeg_exe, '-y', '-i', trimmed, '-i', palette,
                            '-lavfi', 'fps=12,scale=-2:480:flags=lanczos[x];[x][1:v]paletteuse=new=1',
                            '-gifflags', '+transdiff', gif_path
                        ], label=f'paletteuse_remote@{start_seconds}')
                        ok = ok_use and os.path.exists(gif_path) and os.path.getsize(gif_path) > 0

                # 정리
                try:
                    if os.path.exists(trimmed):
                        os.unlink(trimmed)
                    if os.path.exists(palette):
                        os.unlink(palette)
                except Exception:
                    pass

                if ok:
                    generated.append(f"/static/generated_images/{os.path.basename(gif_path)}")
                    done_starts.add(start_seconds)
                else:
                    remote_failed = True
                    break  # 한 번 실패 시 전부 로컬 다운로드 경로로 전환

            if generated and not remote_failed and len(generated) == len(start_list):
                return generated

            # 2) 로컬 다운로드 1회 → 여러 구간 재사용
            tmp_path = None
            try:
                import tempfile, requests, time as _t
                with tempfile.NamedTemporaryFile(delete=False, suffix='.mp4') as tmp:
                    tmp_path = tmp.name
                # 다운로드 (강화 헤더 → UA → 무헤더 순)
                headers_full = {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120 Safari/537.36',
                    'Accept': '*/*',
                    'Accept-Language': 'en-US,en;q=0.9,ko;q=0.8',
                    'Referer': 'https://www.youtube.com/',
                    'Origin': 'https://www.youtube.com',
                    'Connection': 'keep-alive',
                    'Range': 'bytes=0-'
                }
                def http_download(hdrs):
                    with requests.get(video_url, stream=True, timeout=120, headers=hdrs) as resp:
                        resp.raise_for_status()
                        with open(tmp_path, 'wb') as f:
                            for chunk in resp.iter_content(chunk_size=1024*1024):
                                if chunk:
                                    f.write(chunk)
                try:
                    http_download(headers_full)
                except Exception:
                    try:
                        http_download({'User-Agent': headers_full['User-Agent']})
                    except Exception:
                        http_download({})

                if not (tmp_path and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 0):
                    return generated

                # 다구간 처리
                for start_str in start_list:
                    start_seconds = self._parse_hhmmss_to_seconds(start_str)
                    if start_seconds is None:
                        continue
                    # 이미 원격 경로로 생성된 구간은 스킵하여 중복 방지
                    if start_seconds in done_starts:
                        continue
                    gif_path = make_filename(start_seconds)
                    trimmed = gif_path.replace('.gif', '_trim.mp4')
                    palette = gif_path.replace('.gif', '_palette.png')

                    ok_trim = run_ffmpeg([ffmpeg_exe, '-y', '-ss', str(start_seconds), '-i', tmp_path, '-t', '5', '-c', 'copy', trimmed],
                                         label=f'trim_copy@{start_seconds}')
                    if not ok_trim or not os.path.exists(trimmed) or os.path.getsize(trimmed) <= 0:
                        ok_trim = run_ffmpeg([
                            ffmpeg_exe, '-y', '-ss', str(start_seconds), '-i', tmp_path, '-t', '5',
                            '-an', '-vf', 'fps=12,scale=-2:480:flags=lanczos', '-pix_fmt', 'yuv420p', trimmed
                        ], label=f'trim_reencode@{start_seconds}')

                    if ok_trim and os.path.exists(trimmed) and os.path.getsize(trimmed) > 0:
                        ok_pal = run_ffmpeg([ffmpeg_exe, '-y', '-i', trimmed, '-vf', 'fps=12,scale=-2:480:flags=lanczos,palettegen', palette],
                                            label=f'palettegen@{start_seconds}')
                        if ok_pal and os.path.exists(palette) and os.path.getsize(palette) > 0:
                            os.makedirs(os.path.dirname(gif_path), exist_ok=True)
                            ok_use = run_ffmpeg([
                                ffmpeg_exe, '-y', '-i', trimmed, '-i', palette,
                                '-lavfi', 'fps=12,scale=-2:480:flags=lanczos[x];[x][1:v]paletteuse=new=1',
                                '-gifflags', '+transdiff', gif_path
                            ], label=f'paletteuse@{start_seconds}')
                            if ok_use and os.path.exists(gif_path) and os.path.getsize(gif_path) > 0:
                                generated.append(f"/static/generated_images/{os.path.basename(gif_path)}")
                                done_starts.add(start_seconds)

                    # 중간파일 정리
                    try:
                        if os.path.exists(trimmed):
                            os.unlink(trimmed)
                        if os.path.exists(palette):
                            os.unlink(palette)
                    except Exception:
                        pass

                return generated
            finally:
                try:
                    if tmp_path and os.path.exists(tmp_path):
                        os.unlink(tmp_path)
                except Exception:
                    pass
        except Exception as e:
            print(f"다중 GIF 생성 실패: {e}")
            return []

    def _generate_gif_from_youtube(self, youtube_url: str, start_at: str, task_id: str) -> str:
        """
        YouTube 링크와 시작 시각으로 5초 구간 GIF를 생성하여 정적 디렉토리에 저장하고 URL을 반환
        Args:
            youtube_url: 유튜브 전체 URL 또는 영상 ID 유사 문자열
            start_at: 'MM:SS' 또는 'HH:MM:SS'
            task_id: 현재 작업 ID (파일명 트래킹용)
        Returns:
            str: 생성된 GIF의 정적 URL (실패 시 빈 문자열)
        """
        try:
            # ffmpeg 경로 설정 (시스템 ffmpeg 우선, 없으면 imageio-ffmpeg)
            try:
                import imageio_ffmpeg
                import shutil
                ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
                system_ffmpeg = shutil.which('ffmpeg')
                if system_ffmpeg and os.path.exists(system_ffmpeg):
                    ffmpeg_exe = system_ffmpeg
                    print(f"FFmpeg(시스템) 경로: {ffmpeg_exe} (exists=True)")
                else:
                    print(f"FFmpeg(imageio) 경로: {ffmpeg_exe} (exists={os.path.exists(ffmpeg_exe)})")
                try:
                    from moviepy.config import change_settings
                    change_settings({"FFMPEG_BINARY": ffmpeg_exe})
                except Exception:
                    os.environ["IMAGEIO_FFMPEG_EXE"] = ffmpeg_exe
            except Exception as _e:
                print(f"ffmpeg 경로 설정 경고: {_e}")
            overall_t0 = time.time()
            video_id = self._extract_video_id(youtube_url)
            print(f"YouTube ID: {video_id}", flush=True)
            if not video_id:
                print("YouTube ID 추출 실패")
                return ''

            print("RapidAPI(fast-downloader) 영상 URL 조회 시작", flush=True)
            video_url = self._fetch_youtube_fastdown_url(video_id)
            print(f"fast-downloader URL 조회 결과: {'OK' if video_url else 'FAIL'}", flush=True)
            if not video_url:
                print("fast-downloader 실패, ytstream로 폴백 시도", flush=True)
                video_url = self._fetch_youtube_720p_url(video_id)
                print(f"ytstream URL 폴백 결과: {'OK' if video_url else 'FAIL'}", flush=True)
            if video_url:
                try:
                    print(f"video_url: {video_url[:120]}...", flush=True)
                except Exception:
                    pass
            if not video_url:
                print("720p 영상 URL을 찾지 못했습니다")
                # 현재는 RapidAPI URL이 없으면 이후 단계에서 실패함 (yt-dlp 미사용 정책)

            start_seconds = self._parse_hhmmss_to_seconds(start_at)
            print(f"시작 시각 파싱 결과: {start_seconds}s", flush=True)
            if start_seconds is None:
                print(f"시작 시각 파싱 실패: {start_at}")
                return ''

            end_seconds = start_seconds + 5

            # 저장 경로 (동일 초에 여러 개 생성 시 중복 방지를 위해 시작초 포함)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"gif_{task_id[:8]}_{timestamp}_{start_seconds}.gif"
            save_dir = os.path.join("app", "static", "generated_images")
            os.makedirs(save_dir, exist_ok=True)
            gif_path = os.path.join(save_dir, filename)

            # A) yt-dlp 경로 제거됨: 정책상 yt-dlp 미사용
            print("yt-dlp 경로 비활성화됨(정책)", flush=True)

            # B) 원격 입력에서 직접 5초 컷 시도 (전체 파일 다운로드 없이)
            try:
                if not video_url:
                    print("remote 컷 스킵: video_url 없음", flush=True)
                    raise Exception("skip_remote_cut_no_url")
                import subprocess
                trimmed_mp4_remote = os.path.join(save_dir, f"gif_{task_id[:8]}_{timestamp}_trim.mp4")
                palette_png_remote = os.path.join(save_dir, f"gif_{task_id[:8]}_{timestamp}_palette.png")

                def run_cmd_remote(args, label):
                    t0 = time.time()
                    try:
                        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
                        elapsed = time.time() - t0
                        err_tail = (p.stderr.decode(errors='ignore')[-240:] if p.stderr else '').strip()
                        print(f"ffmpeg(remote) {label} OK in {elapsed:.2f}s | stderr_tail=\n{err_tail}")
                        return True
                    except Exception as sub_err:
                        elapsed = time.time() - t0
                        if hasattr(sub_err, 'stderr') and sub_err.stderr:
                            err_tail = sub_err.stderr.decode(errors='ignore')[-240:].strip()
                        else:
                            err_tail = ''
                        print(f"ffmpeg(remote) {label} FAIL in {elapsed:.2f}s -> {repr(sub_err)} | stderr_tail=\n{err_tail}")
                        return False

                print("원격 입력으로 5초 컷 시도(ffmpeg)", flush=True)
                # 일부 환경(AWS 등)에서 googlevideo 403 방지를 위해 헤더 강화
                common_header_lines = (
                    "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36\r\n"
                    "Accept: */*\r\n"
                    "Accept-Language: en-US,en;q=0.9,ko;q=0.8\r\n"
                    "Referer: https://www.youtube.com/\r\n"
                    "Origin: https://www.youtube.com\r\n"
                    "Connection: keep-alive\r\n"
                )
                ok_trim = run_cmd_remote([
                    ffmpeg_exe, '-y',
                    '-user_agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    '-headers', common_header_lines,
                    '-ss', str(start_seconds), '-i', video_url, '-t', '5',
                    '-an', '-vf', 'fps=12,scale=-2:480:flags=lanczos', '-pix_fmt', 'yuv420p',
                    trimmed_mp4_remote
                ], label='trim_remote')

                # 헤더 민감 이슈가 있을 수 있어 최소 헤더(U-A만)로 재시도
                if (not ok_trim) or (not os.path.exists(trimmed_mp4_remote)) or (os.path.getsize(trimmed_mp4_remote) == 0):
                    print("remote 컷 재시도(UA만)", flush=True)
                    ok_trim = run_cmd_remote([
                        ffmpeg_exe, '-y',
                        '-user_agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                        '-ss', str(start_seconds), '-i', video_url, '-t', '5',
                        '-an', '-vf', 'fps=12,scale=-2:480:flags=lanczos', '-pix_fmt', 'yuv420p',
                        trimmed_mp4_remote
                    ], label='trim_remote_minimal')

                fast_done_remote = False
                if ok_trim and os.path.exists(trimmed_mp4_remote) and os.path.getsize(trimmed_mp4_remote) > 0:
                    ok_pal = run_cmd_remote([
                        ffmpeg_exe, '-y', '-i', trimmed_mp4_remote, '-vf', 'fps=12,scale=-2:480:flags=lanczos,palettegen', palette_png_remote
                    ], label='palettegen_remote')
                    if ok_pal and os.path.exists(palette_png_remote) and os.path.getsize(palette_png_remote) > 0:
                        try:
                            os.makedirs(os.path.dirname(gif_path), exist_ok=True)
                        except Exception as mkd_err:
                            print(f"GIF 저장 디렉토리 생성 실패: {mkd_err}")
                            ok_pal = False
                        if ok_pal:
                            ok_use = run_cmd_remote([
                                ffmpeg_exe, '-y', '-i', trimmed_mp4_remote, '-i', palette_png_remote,
                                '-lavfi', 'fps=12,scale=-2:480:flags=lanczos[x];[x][1:v]paletteuse=new=1',
                                '-gifflags', '+transdiff', gif_path
                            ], label='paletteuse_remote')
                            if ok_use and os.path.exists(gif_path) and os.path.getsize(gif_path) > 0:
                                print(f"GIF 저장 완료(ffmpeg remote): {gif_path} (size={os.path.getsize(gif_path)} bytes)")
                                fast_done_remote = True

                try:
                    if os.path.exists(trimmed_mp4_remote):
                        os.unlink(trimmed_mp4_remote)
                    if os.path.exists(palette_png_remote):
                        os.unlink(palette_png_remote)
                except Exception:
                    pass

                if fast_done_remote:
                    total_elapsed = time.time() - overall_t0
                    print(f"GIF 전체 소요시간(ffmpeg remote 경로): {total_elapsed:.2f}s")
                    return f"/static/generated_images/{filename}"
            except Exception as e_remote:
                print(f"ffmpeg 원격 컷 경로 실패: {repr(e_remote)}")

            # 원격 URL을 임시 MP4로 저장 후 처리 (ffmpeg 필요) - 다운로드 성공시에만 진행
            tmp_path = None
            try:
                if not video_url:
                    print("다운로드 스킵: video_url 없음", flush=True)
                    return ''
                import tempfile

                # 원격 파일 다운로드 (필수)
                with tempfile.NamedTemporaryFile(delete=False, suffix='.mp4') as tmp:
                    tmp_path = tmp.name
                print(f"임시 파일 생성: {tmp_path}", flush=True)
                try:
                    dl_t0 = time.time()
                    total_bytes = 0
                    def http_download_with_headers(hdrs, label):
                        nonlocal total_bytes
                        print(f"HTTP 다운로드 시도({label})", flush=True)
                        with requests.get(
                            video_url,
                            stream=True,
                            timeout=120, #timeout 변경 금지
                            headers=hdrs
                        ) as resp:
                            resp.raise_for_status()
                            try:
                                cl = resp.headers.get('Content-Length')
                                print(f"다운로드 응답 수신: status={resp.status_code}, content-length={cl}", flush=True)
                            except Exception:
                                pass
                            with open(tmp_path, 'wb') as f:
                                for chunk in resp.iter_content(chunk_size=1024 * 1024):
                                    if chunk:
                                        f.write(chunk)
                                        total_bytes += len(chunk)

                    # 1차: 강화 헤더
                    headers_full = {
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                        'Accept': '*/*',
                        'Accept-Language': 'en-US,en;q=0.9,ko;q=0.8',
                        'Referer': 'https://www.youtube.com/',
                        'Origin': 'https://www.youtube.com',
                        'Connection': 'keep-alive',
                        'Range': 'bytes=0-',
                    }
                    try:
                        http_download_with_headers(headers_full, 'full-headers')
                    except Exception as e1:
                        print(f"HTTP 다운로드 실패(full-headers): {e1}")
                        # 2차: UA만
                        try:
                            headers_min = {
                                'User-Agent': headers_full['User-Agent']
                            }
                            http_download_with_headers(headers_min, 'ua-only')
                        except Exception as e2:
                            print(f"HTTP 다운로드 실패(ua-only): {e2}")
                            # 3차: 헤더 없음
                            try:
                                http_download_with_headers({}, 'no-headers')
                            except Exception as e3:
                                print(f"HTTP 다운로드 실패(no-headers): {e3}")
                                raise e3
                    dl_elapsed = time.time() - dl_t0
                    print(f"다운로드 완료 바이트: {total_bytes} bytes, 소요 {dl_elapsed:.2f}s", flush=True)
                except Exception as dl_err:
                    print(f"영상 다운로드 실패: {dl_err}")
                    # 다운로드 실패 시 바로 중단 (원격 URL 직접 열기 시도하지 않음)
                    try:
                        if tmp_path and os.path.exists(tmp_path):
                            os.unlink(tmp_path)
                    except Exception:
                        pass
                    return ''

                # 다운로드 파일 유효성 점검
                try:
                    if not (tmp_path and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 0):
                        print("다운로드된 파일이 없거나 비어 있습니다")
                        try:
                            if tmp_path and os.path.exists(tmp_path):
                                os.unlink(tmp_path)
                        except Exception:
                            pass
                        return ''
                    print(f"다운로드 완료: {tmp_path} (size={os.path.getsize(tmp_path)} bytes)")
                except Exception as stat_err:
                    print(f"임시 파일 점검 실패: {stat_err}")
                    try:
                        if tmp_path and os.path.exists(tmp_path):
                            os.unlink(tmp_path)
                    except Exception:
                        pass
                    return ''

                # 로컬 임시 파일만 사용
                src = tmp_path

                # 빠른 경로: ffmpeg로 5초 구간을 먼저 잘라내고 팔레트 기반으로 GIF 생성
                try:
                    import subprocess
                    trimmed_mp4 = src.replace('.mp4', '_trim.mp4')
                    palette_png = src.replace('.mp4', '_palette.png')

                    def run_cmd(args, label):
                        t0 = time.time()
                        try:
                            p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
                            elapsed = time.time() - t0
                            err_tail = (p.stderr.decode(errors='ignore')[-240:] if p.stderr else '').strip()
                            print(f"ffmpeg {label} OK in {elapsed:.2f}s | stderr_tail=\n{err_tail}")
                            return True
                        except Exception as sub_err:
                            elapsed = time.time() - t0
                            if hasattr(sub_err, 'stderr') and sub_err.stderr:
                                err_tail = sub_err.stderr.decode(errors='ignore')[-240:].strip()
                            else:
                                err_tail = ''
                            print(f"ffmpeg {label} FAIL in {elapsed:.2f}s -> {repr(sub_err)} | stderr_tail=\n{err_tail}")
                            return False

                    # 1) 무재인코딩 빠른 컷 (키프레임 의존)
                    ok = run_cmd([
                        ffmpeg_exe, '-y', '-ss', str(start_seconds), '-i', src, '-t', '5', '-c', 'copy', trimmed_mp4
                    ], label='trim_copy')
                    if not ok or not os.path.exists(trimmed_mp4) or os.path.getsize(trimmed_mp4) <= 0:
                        print("copy 컷 실패, 재인코딩 컷 시도")
                        # 2) 재인코딩 컷 (안정적)
                        ok = run_cmd([
                            ffmpeg_exe, '-y', '-ss', str(start_seconds), '-i', src, '-t', '5',
                            '-an', '-vf', 'fps=12,scale=-2:480:flags=lanczos', '-pix_fmt', 'yuv420p',
                            trimmed_mp4
                        ], label='trim_reencode')

                    fast_done = False
                    if ok and os.path.exists(trimmed_mp4) and os.path.getsize(trimmed_mp4) > 0:
                        # 팔레트 생성 → 적용하여 GIF 생성
                        ok_pal = run_cmd([
                            ffmpeg_exe, '-y', '-i', trimmed_mp4, '-vf', 'fps=12,scale=-2:480:flags=lanczos,palettegen', palette_png
                        ], label='palettegen')
                        if ok_pal and os.path.exists(palette_png) and os.path.getsize(palette_png) > 0:
                            try:
                                os.makedirs(os.path.dirname(gif_path), exist_ok=True)
                            except Exception as mkd_err:
                                print(f"GIF 저장 디렉토리 생성 실패: {mkd_err}")
                                ok_pal = False
                            if ok_pal:
                                ok_use = run_cmd([
                                    ffmpeg_exe, '-y', '-i', trimmed_mp4, '-i', palette_png,
                                    '-lavfi', 'fps=12,scale=-2:480:flags=lanczos[x];[x][1:v]paletteuse=new=1',
                                    '-gifflags', '+transdiff', gif_path
                                ], label='paletteuse')
                                if ok_use and os.path.exists(gif_path) and os.path.getsize(gif_path) > 0:
                                    print(f"GIF 저장 완료(ffmpeg): {gif_path} (size={os.path.getsize(gif_path)} bytes)")
                                    fast_done = True

                    # 중간 파일 정리
                    try:
                        if os.path.exists(trimmed_mp4):
                            os.unlink(trimmed_mp4)
                        if os.path.exists(palette_png):
                            os.unlink(palette_png)
                    except Exception:
                        pass

                    if fast_done:
                        total_elapsed = time.time() - overall_t0
                        print(f"GIF 전체 소요시간(ffmpeg 경로): {total_elapsed:.2f}s")
                        return f"/static/generated_images/{filename}"
                except Exception as ff_err:
                    print(f"ffmpeg 빠른 경로 실패: {repr(ff_err)}")

                print(f"VideoFileClip 로드 시도: {src} (exists={os.path.exists(src)})", flush=True)
                # moviepy는 일부 환경에서 import 시 외부 도구 확인 중 오류를 낼 수 있어, 필요한 시점 직전에 import
                try:
                    from moviepy.editor import VideoFileClip
                    print("moviepy import 성공", flush=True)
                except Exception as imp_err:
                    print(f"moviepy import 실패: {repr(imp_err)}")
                    if tmp_path and os.path.exists(tmp_path):
                        os.unlink(tmp_path)
                    return ''

                mp_load_t0 = time.time()
                clip = VideoFileClip(src, audio=False)
                print(f"VideoFileClip 로드 완료: {time.time() - mp_load_t0:.2f}s", flush=True)
                dur = clip.duration or 0
                if start_seconds >= dur:
                    print("시작 시간이 영상 길이를 초과")
                    clip.close()
                    if tmp_path and os.path.exists(tmp_path):
                        os.unlink(tmp_path)
                    return ''

                sub_t0 = time.time()
                sub = clip.subclip(start_seconds, min(end_seconds, dur))
                print(f"subclip 생성 완료: {time.time() - sub_t0:.2f}s", flush=True)
                # GIF 용량 최적화: fps 10
                # cross-platform 안정성을 위해 imageio 백엔드 사용
                # 저장 디렉토리 확인
                try:
                    os.makedirs(os.path.dirname(gif_path), exist_ok=True)
                except Exception as mkd_err:
                    print(f"GIF 저장 디렉토리 생성 실패: {mkd_err}")
                    sub.close()
                    clip.close()
                    if tmp_path and os.path.exists(tmp_path):
                        os.unlink(tmp_path)
                    return ''

                print(f"GIF 저장 시도: {gif_path}", flush=True)
                write_t0 = time.time()
                sub.write_gif(gif_path, fps=10, program='imageio')
                print(f"GIF 저장 완료(moviepy): {gif_path} (size={os.path.getsize(gif_path) if os.path.exists(gif_path) else 0} bytes) in {time.time() - write_t0:.2f}s", flush=True)
                sub.close()
                clip.close()
                print(f"GIF 전체 소요시간(moviepy 경로): {time.time() - overall_t0:.2f}s", flush=True)
            except Exception as e:
                print(f"moviepy 처리 실패: {repr(e)}")
                try:
                    if tmp_path and os.path.exists(tmp_path):
                        os.unlink(tmp_path)
                except Exception:
                    pass
                return ''
            finally:
                try:
                    if tmp_path and os.path.exists(tmp_path):
                        os.unlink(tmp_path)
                except Exception:
                    pass

            return f"/static/generated_images/{filename}"
        except Exception as e:
            print(f"GIF 생성 실패: {e}")
            return ''

    def _extract_video_id(self, url: str) -> str:
        if not url:
            return ''
        # 순수 11자 ID만 들어온 경우 그대로 사용
        if re.fullmatch(r"[0-9A-Za-z_-]{11}", url):
            return url
        m = re.search(r"(?:v=|/)([0-9A-Za-z_-]{11})", url)
        return m.group(1) if m else ''

    def _parse_hhmmss_to_seconds(self, t: str):
        try:
            parts = [int(p) for p in t.strip().split(':')]
            if len(parts) == 2:
                mm, ss = parts
                return mm * 60 + ss
            if len(parts) == 3:
                hh, mm, ss = parts
                return hh * 3600 + mm * 60 + ss
            return None
        except Exception:
            return None

    def _fetch_youtube_720p_url(self, video_id: str) -> str:
        """
        RapidAPI ytstream에서 720p 영상 URL을 추출
        다양한 키 구조(adaptiveFormats, formats, streamingData)에서 720p를 탐색
        """
        rapid_key = os.environ.get('RAPIDAPI_KEY_VIDEO_DOWN', '1c78df7b15mshcc3e1c9e3cffe65p19cfa4jsn847362321ed3')
        if not rapid_key:
            print("RAPIDAPI_KEY_VIDEO_DOWN 미설정")
            return ''

        endpoint = f"https://ytstream-download-youtube-videos.p.rapidapi.com/dl"
        headers = {
            'x-rapidapi-host': 'ytstream-download-youtube-videos.p.rapidapi.com',
            'x-rapidapi-key': rapid_key,
        }
        try:
            r = requests.get(endpoint, headers=headers, params={'id': video_id}, timeout=120) #timeout 변경 금지
            if not r.ok:
                print(f"ytstream 응답 실패: {r.status_code}")
                return ''
            data = r.json()
        except Exception as e:
            print(f"ytstream 호출/파싱 실패: {e}")
            return ''

        # 후보 리스트 수집
        candidates_720 = []
        # 720p 정확 매칭
        def push_if_720(obj):
            if not isinstance(obj, dict):
                return
            q = (obj.get('qualityLabel') or obj.get('quality') or '').lower()
            h = obj.get('height')
            url = obj.get('url') or obj.get('signedUrl') or obj.get('download_url')
            if not url:
                return
            if '720p' in q or h == 720 or ('=720' in q):
                candidates_720.append(url)

        # 흔한 필드 구조 탐색
        for key in ['adaptiveFormats', 'formats', 'streamingData', 'videos', 'data', 'links']:
            val = data.get(key)
            if isinstance(val, list):
                for item in val:
                    push_if_720(item)
            elif isinstance(val, dict):
                # streamingData 안의 adaptiveFormats/formats 등
                for subkey in ['adaptiveFormats', 'formats']:
                    sub = val.get(subkey)
                    if isinstance(sub, list):
                        for item in sub:
                            push_if_720(item)

        # 최후: 전체 dict를 DFS하며 qualityLabel == 720p 탐색
        if not candidates_720:
            stack = [data]
            while stack:
                cur = stack.pop()
                if isinstance(cur, dict):
                    push_if_720(cur)
                    for v in cur.values():
                        stack.append(v)
                elif isinstance(cur, list):
                    for v in cur:
                        stack.append(v)

        if candidates_720:
            return candidates_720[0]

        # 720 불가 시 ≤720 중 최상 화질(480/360 등) 폴백
        def extract_height(obj):
            if not isinstance(obj, dict):
                return None
            h = obj.get('height')
            if isinstance(h, int):
                return h
            ql = obj.get('qualityLabel') or obj.get('quality') or ''
            m = re.search(r'(\d{3,4})p', str(ql))
            if m:
                try:
                    return int(m.group(1))
                except Exception:
                    return None
            return None

        fallback = []  # (height, url)

        def push_if_le_720(obj):
            url = None
            if isinstance(obj, dict):
                url = obj.get('url') or obj.get('signedUrl') or obj.get('download_url')
            if not url:
                return
            h = extract_height(obj)
            if h is not None and h <= 720:
                fallback.append((h, url))

        stack = [data]
        while stack:
            cur = stack.pop()
            if isinstance(cur, dict):
                push_if_le_720(cur)
                for v in cur.values():
                    stack.append(v)
            elif isinstance(cur, list):
                for v in cur:
                    stack.append(v)

        if fallback:
            # 높이 기준 내림차순으로 최상 화질 선택
            fallback.sort(key=lambda x: x[0], reverse=True)
            chosen_h, chosen_url = fallback[0]
            print(f"ytstream 720p 미탐지, {chosen_h}p로 폴백", flush=True)
            return chosen_url

        return ''

    def _fetch_youtube_fastdown_url(self, video_id: str, desired_quality: str = '135') -> str:
        """
        RapidAPI youtube-video-fast-downloader-24-7 엔드포인트로 영상 URL을 조회.
        API 응답이 "파일 준비 중"일 수 있어 404가 없어질 때까지 짧은 폴링을 수행.

        Args:
            video_id: 유튜브 영상 ID (11자)
            desired_quality: Fast downloader의 quality 파라미터 (예: '135' = mp4 480p 변형)
        Returns:
            str: 다운로드 가능한 파일 URL (실패 시 빈 문자열)
        """
        try:
            rapid_key = os.environ.get('RAPIDAPI_KEY_VIDEO_DOWN', '1c78df7b15mshcc3e1c9e3cffe65p19cfa4jsn847362321ed3')
            if not rapid_key:
                print("RAPIDAPI_KEY_VIDEO_DOWN 미설정")
                return ''

            base = 'https://youtube-video-fast-downloader-24-7.p.rapidapi.com'
            endpoint = f"{base}/download_video/{video_id}"
            headers = {
                'x-rapidapi-key': rapid_key,
                'x-rapidapi-host': 'youtube-video-fast-downloader-24-7.p.rapidapi.com',
            }

            # 1) 메타 조회 (파일 URL 받기)
            try:
                r = requests.get(endpoint, headers=headers, params={'quality': desired_quality}, timeout=120) #timeout 변경 금지
                if not r.ok:
                    print(f"fast-downloader 응답 실패: {r.status_code}")
                    return ''
                data = r.json()
            except Exception as e:
                print(f"fast-downloader 호출/파싱 실패: {e}")
                return ''

            # 응답이 배열인 경우 처리
            if isinstance(data, list) and data:
                # desired_quality에 해당하는 항목 찾기 (id 기준)
                target_item = None
                for item in data:
                    if isinstance(item, dict) and str(item.get('id', '')) == desired_quality:
                        target_item = item
                        break
                
                # 원하는 품질을 찾지 못했으면 첫 번째 항목 사용
                if not target_item and data:
                    target_item = data[0]
                    print(f"fast-downloader: desired_quality {desired_quality} 없음, 첫 번째 항목 사용: {target_item.get('quality', 'unknown')}")
                
                if target_item:
                    file_url = target_item.get('file', '')
                    print(f"fast-downloader: 선택된 품질 - id:{target_item.get('id')}, quality:{target_item.get('quality')}, file:{file_url}")
                else:
                    file_url = ''
            else:
                # 기존 방식 (단일 객체 응답)
                file_url = (data or {}).get('file') or ''
            
            if not file_url:
                print("fast-downloader: file URL 없음")
                print(f"응답 데이터: {data}")
                return ''

            # 2) 파일 준비 상태 폴링: 404가 사라질 때까지 HEAD로 확인
            max_wait_seconds = 120 #timeout 변경 금지
            start_t = time.time()
            last_status = None
            while True:
                try:
                    head_resp = requests.head(file_url, timeout=120) #timeout 변경 금지
                    last_status = head_resp.status_code
                    if head_resp.ok:
                        return file_url
                    if head_resp.status_code != 404:
                        # 404 외의 상태라면 바로 반환 시도 (일부 CDN은 HEAD 차단)
                        print(f"fast-downloader HEAD 비정상 상태: {head_resp.status_code}, URL 사용 시도")
                        return file_url
                except Exception as _:
                    # 네트워크 오류는 잠시 대기 후 재시도
                    pass

                if time.time() - start_t > max_wait_seconds:
                    print(f"fast-downloader 파일 준비 대기 타임아웃({max_wait_seconds}s), 마지막 상태={last_status}")
                    # 그래도 URL을 반환하여 ffmpeg가 직접 접근 시도하도록 함
                    return file_url

                time.sleep(2)

        except Exception as e:
            print(f"fast-downloader URL 조회 실패: {e}")
            return ''

    def _generate_image_filename(self, task_id, image_index):
        """
        이미지 파일명 생성
        Args:
            task_id: 작업 ID
            image_index: 이미지 인덱스
        Returns:
            str: 생성된 파일명
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"img_{task_id[:8]}_{timestamp}_{image_index:02d}.jpg"
        return filename
    
    def _save_image_to_file(self, image_obj, filename):
        """
        이미지를 파일로 저장
        Args:
            image_obj: Imagen 응답의 이미지 객체
            filename: 저장할 파일명
        Returns:
            str: 저장된 파일의 전체 경로 (성공시), None (실패시)
        """
        try:
            # 저장 디렉토리 생성
            save_dir = os.path.join("app", "static", "generated_images")
            if not os.path.exists(save_dir):
                os.makedirs(save_dir, exist_ok=True)
            
            file_path = os.path.join(save_dir, filename)
            
            # 이미지 저장 방식 1: image_bytes 속성 사용
            if hasattr(image_obj, 'image_bytes') and image_obj.image_bytes:
                img_data = image_obj.image_bytes
                
                # PIL로 이미지 압축 및 최적화
                try:
                    from PIL import Image
                    import io
                    
                    # 이미지 열기
                    img = Image.open(io.BytesIO(img_data))
                    
                    # RGBA를 RGB로 변환 (JPEG는 투명도 미지원)
                    if img.mode in ('RGBA', 'LA', 'P'):
                        background = Image.new('RGB', img.size, (255, 255, 255))
                        if img.mode == 'P':
                            img = img.convert('RGBA')
                        background.paste(img, mask=img.split()[-1] if img.mode == 'RGBA' else None)
                        img = background
                    
                    # JPEG로 저장 (품질 85%, 최적화)
                    img.save(file_path, 'JPEG', quality=85, optimize=True)
                    
                    print(f"이미지 저장 완료 (압축): {file_path}")
                    return file_path
                    
                except ImportError:
                    # PIL이 없는 경우 원본 그대로 저장
                    with open(file_path, 'wb') as f:
                        f.write(img_data)
                    print(f"이미지 저장 완료 (원본): {file_path}")
                    return file_path
                    
            # 이미지 저장 방식 2: save 메서드 사용
            else:
                try:
                    # PNG로 임시 저장 후 JPEG로 변환
                    temp_path = file_path.replace('.jpg', '_temp.png')
                    image_obj.save(temp_path)
                    
                    try:
                        from PIL import Image
                        
                        # PNG를 JPEG로 변환
                        img = Image.open(temp_path)
                        if img.mode in ('RGBA', 'LA', 'P'):
                            background = Image.new('RGB', img.size, (255, 255, 255))
                            if img.mode == 'P':
                                img = img.convert('RGBA')
                            background.paste(img, mask=img.split()[-1] if img.mode == 'RGBA' else None)
                            img = background
                        
                        img.save(file_path, 'JPEG', quality=85, optimize=True)
                        
                        # 임시 파일 삭제
                        if os.path.exists(temp_path):
                            os.unlink(temp_path)
                            
                        print(f"이미지 저장 완료 (변환): {file_path}")
                        return file_path
                        
                    except ImportError:
                        # PIL이 없는 경우 PNG 그대로 사용
                        final_path = file_path.replace('.jpg', '.png')
                        if os.path.exists(temp_path):
                            os.rename(temp_path, final_path)
                        print(f"이미지 저장 완료 (PNG): {final_path}")
                        return final_path
                        
                except Exception as e:
                    print(f"save 메서드 사용 실패: {e}")
                    return None
                        
        except Exception as e:
            print(f"이미지 파일 저장 실패: {e}")
            return None

    def _save_image_to_file_bytes(self, pil_image_obj, filename):
        """
        PIL 이미지 객체를 JPEG로 저장
        """
        try:
            save_dir = os.path.join("app", "static", "generated_images")
            os.makedirs(save_dir, exist_ok=True)
            file_path = os.path.join(save_dir, filename)
            pil_image_obj.save(file_path, 'JPEG', quality=85, optimize=True)
            print(f"합성 이미지 저장 완료: {file_path}")
            return file_path
        except Exception as e:
            print(f"합성 이미지 파일 저장 실패: {e}")
            return None

    def _get_medical_disclaimer(self):
        """
        의료법 가이드라인 기반 안내 문구 (2025)
        Returns:
            str: 안내 문구 HTML
        """
        return """
<div style="margin-top:40px; padding:20px; border:1px solid #ddd; border-radius:8px; background:#f9f9f9; font-size:13px; color:#666; line-height:1.8;">
<p><strong>※ 안내사항</strong></p>
<ul style="padding-left:20px;">
<li>본 콘텐츠는 건강 정보 제공을 목적으로 작성되었으며, 의학적 진단이나 치료를 대체하지 않습니다.</li>
<li>개인의 증상이나 상태에 따라 적합한 치료 방법이 다를 수 있으므로, 반드시 전문의와 상담하시기 바랍니다.</li>
<li>시술/수술 결과는 개인에 따라 차이가 있을 수 있으며, 부작용이 발생할 수 있습니다.</li>
<li>본 게시물은 「의료법」 제56조에 의거한 의료광고임을 명시합니다.</li>
</ul>
</div>
"""

# 전역 인스턴스
ai_generator = AIContentGenerator()

def set_gemini_client(client):
    """Gemini 클라이언트 설정"""
    global ai_generator
    ai_generator.gemini_client = client
    print(f"🔧 AI Generator에 Gemini 클라이언트 설정됨: {client is not None}")

def set_app_instance(app):
    """Flask 앱 인스턴스 설정"""
    global ai_generator
    ai_generator.app = app
    # Claude 클라이언트 재초기화
    ai_generator._init_claude_client()
    print(f"🔧 AI Generator에 Flask 앱 인스턴스 설정됨") 
