import threading
import uuid
import time
import os
import traceback
from datetime import datetime
from flask import current_app
from app import db
from app.models import AIGeneratedContent, AIWriterPrompt, User, CreditTransaction
import re
import requests

# ----------------------------
# Progress tracking (in-memory)
# ----------------------------
# task_id -> { steps: [ {key, name, status} ], updated_at }
generation_progress = {}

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
                
                # 2.5단계: 유튜브 → GIF 생성 및 본문 맨 위 삽입 (선택)
                try:
                    youtube_url_for_gif = (request_data or {}).get('youtube_url_for_gif') or ''
                    youtube_start_at = (request_data or {}).get('youtube_start_at') or ''
                    if youtube_url_for_gif and youtube_start_at:
                        _set_step(task_id, 'youtube_gif', 'running')
                        print(f"[{task_id}] 유튜브 GIF 생성 시작...")
                        gif_url = self._generate_gif_from_youtube(youtube_url_for_gif, youtube_start_at, task_id)
                        if gif_url:
                            # 본문 최상단에 GIF 이미지 삽입 (마크다운)
                            header_md = f"\n\n![video preview]({gif_url})\n\n"
                            content.content = header_md + (content.content or '')
                            db.session.commit()
                            print(f"[{task_id}] 유튜브 GIF 삽입 완료: {gif_url}")
                        _set_step(task_id, 'youtube_gif', 'done')
                    else:
                        _set_step(task_id, 'youtube_gif', 'skipped')
                except Exception as gif_err:
                    print(f"[{task_id}] 유튜브 GIF 생성 실패: {gif_err}")
                    _set_step(task_id, 'youtube_gif', 'done')

                # 3단계: 이미지 생성 (옵션)
                if request_data.get('generate_images', False):
                    _set_step(task_id, 'image_prompt', 'running')
                    _set_step(task_id, 'image_prompt', 'done')
                    _set_step(task_id, 'images', 'running')
                    print(f"[{task_id}] 이미지 생성 시작...")
                    try:
                        # 본문 내용을 이미지 생성에 전달 (task_id도 함께 전달)
                        images = self._generate_images(request_data, selected_title, content_plan=blog_content, task_id=task_id)
                        content.images = images
                        
                        # 본문에서 이미지 플레이스홀더를 실제 이미지로 치환
                        if images and len(images) > 0:
                            _set_step(task_id, 'embed_images', 'running')
                            # GIF가 상단에 이미 삽입된 최신 본문을 기준으로 치환하여 GIF가 사라지지 않도록 함
                            base_content_for_images = content.content or blog_content
                            updated_content = self._replace_image_placeholders(base_content_for_images, images)
                            content.content = updated_content
                            print(f"[{task_id}] 이미지 플레이스홀더 치환 완료")
                            _set_step(task_id, 'embed_images', 'done')
                        
                        print(f"[{task_id}] 이미지 생성 완료: {len(images) if images else 0}개")
                        _set_step(task_id, 'images', 'done')
                    except Exception as img_error:
                        print(f"[{task_id}] 이미지 생성 실패: {img_error}")
                        content.images = []
                        _set_step(task_id, 'images', 'done')
                        _set_step(task_id, 'embed_images', 'done')
                else:
                    # 이미지 단계는 건너뜀
                    _set_step(task_id, 'image_prompt', 'skipped')
                    _set_step(task_id, 'images', 'skipped')
                    _set_step(task_id, 'embed_images', 'skipped')
                
                # 완료 처리 + 크레딧 차감 (완료 시 1 크레딧 소모)
                content.status = 'completed'
                content.completed_at = datetime.utcnow()
                content.generation_time = time.time() - start_time
                
                # 사용자 크레딧 차감 트랜잭션
                user = User.query.get(content.user_id)
                if user and (user.credits or 0) >= 1:
                    user.credits = (user.credits or 0) - 1
                    tx = CreditTransaction(
                        user_id=user.id,
                        amount=-1,
                        reason='usage',
                        details={'feature': 'ai_writer_generate_or_regenerate', 'content_id': content.id}
                    )
                    db.session.add(tx)
                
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
            
            # Claude API 호출
            response = call_claude_with_retry(
                self.claude_client,
                model="claude-sonnet-4-20250514",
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
            
            # Gemini API 호출 (기존 방식)
            from google.genai import types
            
            # 제목용 시스템 프롬프트 가져오기
            system_prompt = self._get_prompt_template('system_title')
            
            model = "gemini-2.5-flash"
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
                thinking_config = types.ThinkingConfig(
                    thinking_budget=-1,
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
            
            # 응답에서 제목들 추출
            content_text = response.text if hasattr(response, 'text') else str(response)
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
            # 프롬프트 템플릿 가져오기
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
- 섹션별로 1-2개씩, 총 3-5개의 플레이스홀더를 삽입하세요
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
            
            if not self.gemini_client:
                raise Exception("Gemini API 클라이언트가 설정되지 않았습니다. API 키를 확인해주세요.")
            
            # Gemini API 호출 (새로운 방식)
            from google.genai import types
            
            # 콘텐츠용 시스템 프롬프트 가져오기
            system_prompt = self._get_prompt_template('system_content')
            
            model = "gemini-2.5-pro"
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
                thinking_config = types.ThinkingConfig(
                    thinking_budget=-1,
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
            
            # 의료법 준수 문구 추가
            if request_data.get('include_disclaimer', False):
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
                # 기본 이미지 프롬프트 생성
                img_prompt = f"""Create a professional blog header image for: {selected_title}
                
                Style: Clean, modern, professional
                Target audience: {request_data.get('target_audience', 'general audience')}
                Topic: {request_data.get('topic', '')}
                Mood: Professional and engaging
                
                Requirements:
                - High quality, suitable for blog header
                - Professional appearance
                - Web optimized
                - Korean-friendly design if needed"""
                image_prompts_list = [img_prompt]
            
            images = []
            imagen_model_name = "imagen-3.0-generate-002"  # Imagen 모델명
            
            # 이미지 프롬프트 리스트를 사용하여 이미지 생성
            max_images = min(len(image_prompts_list), 10)  # 최대 10개
            for i in range(max_images):
                try:
                    current_prompt = image_prompts_list[i] if i < len(image_prompts_list) else image_prompts_list[0]
                    print(f"이미지 {i+1}/{max_images}: Imagen API 사용")
                    # 안전한 문자열 슬라이싱
                    prompt_preview = str(current_prompt)[:100] if current_prompt else "빈 프롬프트"
                    print(f"프롬프트: {prompt_preview}...")
                    
                    # 프롬프트가 유효한 문자열인지 확인
                    if not current_prompt or not isinstance(current_prompt, str):
                        print(f"이미지 {i+1} 건너뛰기: 유효하지 않은 프롬프트")
                        continue
                    
                    # Imagen API 호출
                    image_response = call_gemini_with_retry(
                        self.gemini_client,
                        model=imagen_model_name,
                        prompt=str(current_prompt),
                        config=types.GenerateImagesConfig(
                            number_of_images=1,
                            aspect_ratio="16:9" if i % 2 == 0 else "3:4",
                            person_generation="allow_adult"
                        )
                    )
                    
                    # 이미지 응답 처리
                    if image_response.generated_images and len(image_response.generated_images) > 0:
                        generated_image = image_response.generated_images[0]
                        if hasattr(generated_image, 'image') and generated_image.image:
                            try:
                                # 저장할 파일 경로 생성
                                current_task_id = task_id or str(uuid.uuid4())
                                image_filename = self._generate_image_filename(current_task_id, i+1)
                                image_path = self._save_image_to_file(generated_image.image, image_filename)
                                
                                if image_path:
                                    # 웹에서 접근 가능한 URL 생성
                                    image_url = f"/static/generated_images/{image_filename}"
                                    images.append(image_url)
                                    print(f"이미지 {i+1} 생성 성공: {image_path}")
                                else:
                                    print(f"이미지 {i+1} 저장 실패")
                                        
                            except Exception as e:
                                print(f"이미지 {i+1} 처리 실패: {e}")
                    
                except Exception as e:
                    print(f"이미지 {i+1} 생성 실패: {e}")
                    continue
            
            # 생성된 이미지가 없으면 빈 리스트 반환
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
            prompt_for_image_generation = f"""
Based on the following image placeholders found in the blog content, generate detailed image prompts for each placeholder.

**CRITICAL REQUIREMENTS:**
- Images must NOT contain any text, letters, words, or written content whatsoever
- All image prompts must be written in English
- Focus on visual elements, objects, scenes, and compositions only
- Avoid any textual overlays, signs, banners, or readable content in the images
- If people appear in the images, they should be Korean/Asian individuals

**Image Placeholders to convert:**
{chr(10).join([f"{i+1}. {placeholder}" for i, placeholder in enumerate(placeholders)])}

**Context (Blog Topic):** {request_data.get('topic', '')}
**Target Audience:** {request_data.get('target_audience', '')}

Generate comprehensive, detailed prompts in English that describe visual scenes, product presentations, lifestyle contexts, and atmospheric elements without any textual components.

Return your response in the following JSON format:
{{
    "image_prompts": [
        "Detailed English prompt for placeholder 1",
        "Detailed English prompt for placeholder 2",
        "Detailed English prompt for placeholder 3"
    ]
}}

IMPORTANT REQUIREMENTS:
- Return ONLY valid JSON, no code blocks or markdown formatting
- Each prompt must be a complete string, not an object
- Generate exactly {len(placeholders)} image prompts matching the placeholders
- Make each prompt specific to its corresponding placeholder description
            """
            
            model = "gemini-2.5-flash"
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
                    thinking_budget=-1,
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
                        # 딕셔너리 형태인 경우 prompt 필드 추출, 문자열 리스트인 경우 그대로 사용
                        image_prompts_list = []
                        for item in raw_prompts:
                            if isinstance(item, dict) and 'prompt' in item:
                                image_prompts_list.append(item['prompt'])
                            elif isinstance(item, str):
                                image_prompts_list.append(item)
                            else:
                                image_prompts_list.append(str(item))
                        
                        print(f"✅ {len(image_prompts_list)}개의 이미지 프롬프트 생성 완료")
                        return image_prompts_list
                    else:
                        raise ValueError("올바른 JSON 형식이 아닙니다")
                else:
                    raise ValueError("JSON을 찾을 수 없습니다")
                        
            except (json.JSONDecodeError, ValueError) as e:
                print(f"JSON 파싱 실패: {e}")
                # Fallback: 플레이스홀더를 기반으로 간단한 프롬프트 생성
                fallback_prompts = []
                for placeholder in placeholders:
                    simple_prompt = f"Professional medical/healthcare image representing: {placeholder}"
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
        titles = []
        lines = response_text.strip().split('\n')
        
        for line in lines:
            line = line.strip()
            # 번호가 있는 줄에서 제목 추출
            if line and (line[0].isdigit() or line.startswith('•') or line.startswith('-')):
                # 번호와 특수문자 제거
                title = line
                for prefix in ['1.', '2.', '3.', '4.', '5.', '•', '-', '*']:
                    if title.startswith(prefix):
                        title = title[len(prefix):].strip()
                        break
                
                if title:
                    titles.append(title)
        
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
                    f"Professional medical consultation scene related to {topic}",
                    f"Modern healthcare facility interior for {topic}",
                    f"Medical equipment and tools used in {topic}"
                ]
            
            from google.genai import types
            import json
            
            # 기본 이미지 프롬프트 생성을 위한 프롬프트
            prompt_for_image_generation = f"""
Based on this blog content about "{request_data.get('topic', '')}", generate 3-5 relevant image prompts.

**CRITICAL REQUIREMENTS:**
- Images must NOT contain any text, letters, words, or written content whatsoever
- All image prompts must be written in English
- Focus on visual elements, objects, scenes, and compositions only
- Avoid any textual overlays, signs, banners, or readable content in the images
- If people appear in the images, they should be Korean/Asian individuals

**Blog Topic:** {request_data.get('topic', '')}
**Target Audience:** {request_data.get('target_audience', '')}
**Content:** {content_plan[:1000]}...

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
- Generate exactly 3-5 diverse, high-quality image prompts
- Each prompt should be specific to the blog topic and content
            """
            
            model = "gemini-2.5-flash"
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
            return [
                f"Professional medical consultation scene related to {topic}",
                f"Modern healthcare facility interior for {topic}",
                f"Medical equipment and tools used in {topic}"
            ]
            
        except Exception as e:
            print(f"기본 이미지 프롬프트 생성 실패: {e}")
            # 최종 Fallback
            topic = request_data.get('topic', 'healthcare')
            return [
                f"Professional medical consultation scene related to {topic}",
                f"Modern healthcare facility interior for {topic}",
                f"Medical equipment and tools used in {topic}"
            ]

    # -----------------------------
    # YouTube → 5s GIF 생성 유틸
    # -----------------------------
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

            # 저장 경로
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"gif_{task_id[:8]}_{timestamp}.gif"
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

    def _get_medical_disclaimer(self):
        """
        의료법 가이드라인 기반 안내 문구 (2025)
        Returns:
            str: 안내 문구 HTML
        """
        return """
<div style="background: #f3f4f6; padding: 1rem; border-radius: 8px; font-size: 0.875rem; color: #6b7280; margin-top: 2rem;">
    <strong>※ 법적 안내:</strong> 본 서비스의 AI는 2025년 의료법 가이드라인 및 공개 자료를 기반으로 학습·튜닝되어 콘텐츠를 생성합니다. 다만 법령 개정, 기관별 해석 및 심의 기준에 따라 결과물의 적합성은 달라질 수 있어 100% 적합성을 보장하지 않습니다. 의료광고 사전심의 대상인 경우 관련 절차를 준수하시고, 최종 게재 전 내부 검토 및 전문가 자문을 권장합니다. 본 글은 일반적인 정보 제공 목적이며, 개인의 상태에 따라 적용 방법이 다를 수 있습니다. 정확한 진단과 치료는 반드시 전문의와 상담하시기 바랍니다.
</div>"""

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