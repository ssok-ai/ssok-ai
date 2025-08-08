import threading
import uuid
import time
import os
import traceback
from datetime import datetime
from flask import current_app
from app import db
from app.models import AIGeneratedContent, AIWriterPrompt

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
                print(f"[{task_id}] 제목 생성 시작...")
                titles = self._generate_titles(request_data)
                content.titles = titles
                db.session.commit()
                print(f"[{task_id}] 제목 생성 완료: {len(titles)}개")
                
                # 2단계: 본문 생성 (첫 번째 제목 사용)
                print(f"[{task_id}] 본문 생성 시작...")
                selected_title = titles[0] if titles else request_data.get('topic', '제목 없음')
                content.selected_title = selected_title
                
                blog_content = self._generate_blog_content(request_data, selected_title)
                content.content = blog_content
                db.session.commit()
                print(f"[{task_id}] 본문 생성 완료")
                
                # 3단계: 이미지 생성 (옵션)
                if request_data.get('generate_images', False):
                    print(f"[{task_id}] 이미지 생성 시작...")
                    try:
                        # 본문 내용을 이미지 생성에 전달 (task_id도 함께 전달)
                        images = self._generate_images(request_data, selected_title, content_plan=blog_content, task_id=task_id)
                        content.images = images
                        
                        # 본문에서 이미지 플레이스홀더를 실제 이미지로 치환
                        if images and len(images) > 0:
                            updated_content = self._replace_image_placeholders(blog_content, images)
                            content.content = updated_content
                            print(f"[{task_id}] 이미지 플레이스홀더 치환 완료")
                        
                        print(f"[{task_id}] 이미지 생성 완료: {len(images) if images else 0}개")
                    except Exception as img_error:
                        print(f"[{task_id}] 이미지 생성 실패: {img_error}")
                        content.images = []
                
                # 완료 처리
                content.status = 'completed'
                content.completed_at = datetime.utcnow()
                content.generation_time = time.time() - start_time
                db.session.commit()
                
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
        의료법 준수 문구
        Returns:
            str: 의료법 준수 문구 HTML
        """
        return """
<div style="background: #f3f4f6; padding: 1rem; border-radius: 8px; font-size: 0.875rem; color: #6b7280; margin-top: 2rem;">
    <strong>※ 의료법 준수 안내:</strong> 본 글은 일반적인 정보 제공 목적으로 작성되었으며, 개인의 상태에 따라 적용 방법이 다를 수 있습니다. 정확한 진단과 치료를 위해서는 반드시 전문의와 상담하시기 바랍니다.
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