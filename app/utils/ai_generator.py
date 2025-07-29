import threading
import uuid
import time
import os
import traceback
from datetime import datetime
from flask import current_app
from app import db
from app.models import AIGeneratedContent, AIWriterPrompt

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
        self.gemini_model_name = "gemini-2.5-flash"
        self.app = app
        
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
                        images = self._generate_images(request_data, selected_title)
                        content.images = images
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
            
            print(f"🔍 제목 생성 - Gemini 클라이언트 상태: {self.gemini_client is not None}")
            if not self.gemini_client:
                raise Exception("Gemini API 클라이언트가 설정되지 않았습니다. API 키를 확인해주세요.")
            
            # Gemini API 호출 (새로운 방식)
            from google.genai import types
            
            response = call_gemini_with_retry(
                self.gemini_client,
                model=self.gemini_model_name,
                contents=[prompt],
                config=types.GenerateContentConfig(
                    response_mime_type="text/plain"
                )
            )
            
            # 응답에서 제목들 추출
            content_text = response.text if hasattr(response, 'text') else str(response)
            titles = self._parse_titles_from_response(content_text)
            
            return titles
            
        except Exception as e:
            print(f"제목 생성 실패: {e}")
            traceback.print_exc()
            raise Exception(f"제목 생성에 실패했습니다: {str(e)}")
    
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
            
            # 강점들을 문자열로 변환
            strengths_text = '\n'.join([f"• {strength}" for strength in request_data.get('strengths', [])])
            
            # 프롬프트 생성
            prompt = prompt_template.format(
                selected_title=selected_title,
                topic=request_data.get('topic', ''),
                target_audience=request_data.get('target_audience', ''),
                key_message=request_data.get('key_message', ''),
                keywords=request_data.get('keywords', ''),
                strengths=strengths_text,
                tone=request_data.get('tone', 'friendly'),
                length=request_data.get('length', 'medium'),
                reference_style=request_data.get('reference_style', '')
            )
            
            if not self.gemini_client:
                raise Exception("Gemini API 클라이언트가 설정되지 않았습니다. API 키를 확인해주세요.")
            
            # Gemini API 호출 (새로운 방식)
            from google.genai import types
            
            response = call_gemini_with_retry(
                self.gemini_client,
                model=self.gemini_model_name,
                contents=[prompt],
                config=types.GenerateContentConfig(
                    response_mime_type="text/plain"
                )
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
    
    def _generate_images(self, request_data, selected_title):
        """
        이미지 생성 (Imagen 모델 사용)
        Args:
            request_data: 사용자 입력 데이터
            selected_title: 선택된 제목
        Returns:
            list: 생성된 이미지 URL 리스트 (Base64 데이터 URI)
        """
        try:
            if not self.gemini_client:
                raise Exception("Gemini API 클라이언트가 설정되지 않았습니다. API 키를 확인해주세요.")
            
            from google.genai import types
            import base64
            import tempfile
            import os
            import uuid
            
            # 이미지 프롬프트 생성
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
            
            images = []
            imagen_model_name = "imagen-3.0-generate-002"  # Imagen 모델명
            
            # 2개의 이미지 생성
            for i in range(2):
                try:
                    print(f"이미지 {i+1}: Imagen API 사용")
                    
                    # Imagen API 호출
                    image_response = call_gemini_with_retry(
                        self.gemini_client,
                        model=imagen_model_name,
                        prompt=img_prompt,
                        config=types.GenerateImagesConfig(
                            number_of_images=1,
                            aspect_ratio="16:9" if i == 0 else "3:4",
                            person_generation="allow_adult"
                        )
                    )
                    
                    # 이미지 응답 처리
                    if image_response.generated_images and len(image_response.generated_images) > 0:
                        generated_image = image_response.generated_images[0]
                        if hasattr(generated_image, 'image') and generated_image.image:
                            try:
                                # image_bytes 속성 사용
                                if hasattr(generated_image.image, 'image_bytes') and generated_image.image.image_bytes:
                                    img_data = generated_image.image.image_bytes
                                    # Base64로 인코딩하여 데이터 URI 생성
                                    img_base64 = base64.b64encode(img_data).decode('utf-8')
                                    data_uri = f"data:image/png;base64,{img_base64}"
                                    images.append(data_uri)
                                    print(f"이미지 {i+1} 생성 성공: {len(img_data)} bytes")
                                else:
                                    # 임시 파일 방법
                                    temp_filename = f"temp_img_{uuid.uuid4().hex[:8]}.png"
                                    temp_filepath = os.path.join(tempfile.gettempdir(), temp_filename)
                                    
                                    try:
                                        generated_image.image.save(temp_filepath)
                                        
                                        with open(temp_filepath, 'rb') as f:
                                            img_data = f.read()
                                        
                                        # Base64로 인코딩
                                        img_base64 = base64.b64encode(img_data).decode('utf-8')
                                        data_uri = f"data:image/png;base64,{img_base64}"
                                        images.append(data_uri)
                                        
                                        # 임시 파일 삭제
                                        try:
                                            os.unlink(temp_filepath)
                                        except:
                                            pass
                                        
                                        print(f"이미지 {i+1} 생성 성공 (임시파일): {len(img_data)} bytes")
                                    except Exception as e_temp:
                                        print(f"임시파일 방법 실패: {e_temp}")
                                        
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
    
    def _get_prompt_template(self, prompt_type):
        """
        프롬프트 템플릿 가져오기
        Args:
            prompt_type: 프롬프트 타입 (title, content, image)
        Returns:
            str: 프롬프트 템플릿
        """
        try:
            prompt = AIWriterPrompt.query.filter_by(type=prompt_type, is_active=True).first()
            if prompt:
                return prompt.template
        except Exception as e:
            print(f"프롬프트 템플릿 조회 실패: {e}")
        
        # 기본 템플릿 반환
        return self._get_default_prompt_template(prompt_type)
    
    def _get_default_prompt_template(self, prompt_type):
        """
        기본 프롬프트 템플릿
        Args:
            prompt_type: 프롬프트 타입
        Returns:
            str: 기본 프롬프트 템플릿
        """
        if prompt_type == 'title':
            return """당신은 전문 블로그 제목 작성 전문가입니다.

주제: {topic}
타겟 독자: {target_audience}
핵심 메시지: {key_message}
키워드: {keywords}
말투: {tone}

위 정보를 바탕으로 SEO에 최적화되고 클릭을 유도하는 매력적인 블로그 제목을 5개 생성해주세요.
각 제목은 새로운 줄에 번호와 함께 작성해주세요.

예시:
1. 제목 1
2. 제목 2
3. 제목 3
4. 제목 4
5. 제목 5"""
            
        elif prompt_type == 'content':
            return """당신은 {target_audience}를 위한 전문 블로그 작가입니다.

제목: {selected_title}
주제: {topic}
타겟 독자: {target_audience}
핵심 메시지: {key_message}
키워드: {keywords}
우리의 강점:
{strengths}
말투: {tone}
글 길이: {length}
참고 스타일: {reference_style}

위 정보를 바탕으로 SEO에 최적화된 전문적인 블로그 글을 작성해주세요.

요구사항:
1. 서론-본론-결론 구조로 작성
2. 적절한 소제목(H2, H3) 사용
3. 읽기 쉬운 문단 구성
4. 키워드 자연스럽게 포함
5. 전문성과 신뢰성을 강조
6. CTA(Call to Action) 포함

말투에 따른 문체:
- friendly: ~해요, ~이에요 (친근하고 부드러운 톤)
- formal: ~습니다, ~입니다 (정중하고 전문적인 톤)
- casual: ~해, ~야 (친근하고 편안한 톤)"""
        
        return "기본 프롬프트 템플릿이 없습니다."
    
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