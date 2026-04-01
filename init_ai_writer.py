"""
AI 작성기 초기 설정 스크립트
기본 프롬프트 템플릿을 데이터베이스에 추가합니다.
"""
import os
import sys
from datetime import datetime

# 현재 디렉토리를 Python 경로에 추가
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app import create_app, db
from app.models import AIWriterPrompt

def init_ai_writer_prompts():
    """AI 작성기 기본 프롬프트들을 데이터베이스에 추가"""
    
    # 제목 생성 프롬프트
    title_prompt = AIWriterPrompt(
        name="기본 제목 생성 프롬프트",
        type="title",
        template="""당신은 전문 블로그 제목 작성 전문가입니다.

주제: {topic}
타겟 독자: {target_audience}
핵심 메시지: {key_message}
키워드: {keywords}
말투: {tone}

위 정보를 바탕으로 SEO에 최적화되고 클릭을 유도하는 매력적인 블로그 제목을 5개 생성해주세요.
각 제목은 새로운 줄에 번호와 함께 작성해주세요.

요구사항:
1. 타겟 독자의 관심을 끌 수 있는 제목
2. 핵심 키워드가 자연스럽게 포함된 제목
3. 검색 엔진에서 찾기 쉬운 제목
4. 클릭하고 싶어지는 매력적인 제목
5. 말투에 맞는 친근함 또는 전문성 표현

예시 형식:
1. 제목 1
2. 제목 2
3. 제목 3
4. 제목 4
5. 제목 5""",
        variables=["topic", "target_audience", "key_message", "keywords", "tone"],
        is_active=True
    )
    
    # 본문 생성 프롬프트
    content_prompt = AIWriterPrompt(
        name="기본 본문 생성 프롬프트",
        type="content",
        template="""당신은 {target_audience}를 위한 전문 블로그 작가입니다.

제목: {selected_title}
주제: {topic}
타겟 독자: {target_audience}
핵심 메시지: {key_message}
키워드: {keywords}
브랜딩 정보: {branding_info}
말투: {tone}
글 길이: {length}
참고 스타일: {reference_style}

위 정보를 바탕으로 SEO에 최적화된 전문적인 블로그 글을 작성해주세요.

구조 요구사항:
1. 서론 - 독자의 관심을 끄는 도입부
2. 본론 - 주제에 대한 상세한 설명 (2-4개의 소제목으로 구성)
3. 결론 - 핵심 내용 요약 및 행동 유도

작성 가이드라인:
• 적절한 소제목(H2, H3) 사용하여 가독성 향상
• 키워드를 자연스럽게 본문에 포함
• 타겟 독자가 이해하기 쉬운 언어 사용
• 브랜딩 정보를 자연스럽게 어필
• 전문성과 신뢰성을 강조하는 내용 포함
• 마지막에 "자세한 내용은 전문의와 상담하세요" 형태의 중립적 안내 포함
• 매번 다른 글 구조와 소제목을 사용하여 다양성 확보

의료 관련 콘텐츠 작성 시 필수 준수:
• "지금 바로 예약하세요", "전화주세요" 등 직접적 환자 유도 문구 금지
• "최고", "최초", "100% 성공", "부작용 없는" 등 과장 표현 금지
• 치료 효과 보장 표현 금지 (개인차 단서 필수)
• 할인, 무료 상담, 이벤트 등 경제적 유인 표현 금지
• 다른 의료기관 비방/비교 금지

말투 적용:
- friendly: ~해요, ~이에요 (친근하고 부드러운 톤)
- formal: ~습니다, ~입니다 (정중하고 전문적인 톤)
- casual: ~해, ~야 (친근하고 편안한 톤)

글 길이:
- short: 500-800자 (핵심 내용만 간단히)
- medium: 1000-1500자 (표준적인 블로그 글)
- long: 2000-3000자 (상세하고 포괄적인 내용)

HTML 형식으로 작성하되, 다음 태그만 사용해주세요:
<h2>, <h3>, <p>, <ul>, <ol>, <li>, <strong>, <em>""",
        variables=["selected_title", "topic", "target_audience", "key_message", "keywords", "branding_info", "tone", "length", "reference_style"],
        is_active=True
    )
    
    # 이미지 생성 프롬프트 (향후 확장용)
    image_prompt = AIWriterPrompt(
        name="기본 이미지 생성 프롬프트",
        type="image",
        template="""Create a professional blog post image for the topic: {topic}

Style: Clean, modern, professional
Target audience: {target_audience}
Mood: {tone}

Requirements:
- High quality, suitable for blog header
- Relevant to the topic
- Professional appearance
- Korean text friendly if needed
- Optimized for web use

Avoid:
- Copyrighted content
- Low quality images
- Irrelevant content""",
        variables=["topic", "target_audience", "tone"],
        is_active=False  # 아직 이미지 생성 기능이 완전하지 않으므로 비활성화
    )
    
    # 제목 생성용 시스템 프롬프트
    system_title_prompt = AIWriterPrompt(
        name="제목 생성용 시스템 프롬프트",
        type="system_title",
        template="""당신은 전문 블로그 제목 작성 전문가입니다.

주요 역할:
1. SEO에 최적화된 매력적인 블로그 제목을 생성합니다
2. 타겟 독자의 관심을 끌 수 있는 제목을 작성합니다
3. 클릭률을 높이는 효과적인 제목을 만듭니다
4. 한국어 맞춤법과 문법을 정확히 준수합니다

행동 지침:
- 키워드를 자연스럽게 포함시키세요
- 숫자나 구체적인 표현을 활용하세요
- 호기심을 자극하는 표현을 사용하세요
- 타겟 독자에게 맞는 톤을 유지하세요
- 정확히 5개의 제목을 번호와 함께 제공하세요

금지사항:
- 과장되거나 허위적인 표현 금지
- 차별적이거나 불쾌감을 주는 표현 금지
- 저작권을 침해하는 내용 금지""",
        variables=[],
        is_active=True
    )
    
    # 콘텐츠 생성용 시스템 프롬프트
    system_content_prompt = AIWriterPrompt(
        name="콘텐츠 생성용 시스템 프롬프트",
        type="system_content",
        template="""당신은 전문 블로그 콘텐츠 작성 전문가입니다.

주요 역할:
1. 고품질의 블로그 콘텐츠를 생성합니다
2. SEO 최적화와 독자 참여도를 고려한 글을 작성합니다
3. 정확하고 신뢰할 수 있는 정보만을 제공합니다
4. 타겟 독자에게 적합한 톤과 스타일을 유지합니다

행동 지침:
- 서론-본론-결론의 명확한 구조를 따르세요
- 적절한 소제목(H2, H3)을 사용하여 가독성을 높이세요
- 키워드를 자연스럽게 본문에 포함시키세요
- 독자에게 도움이 되는 실용적인 정보를 제공하세요
- 마지막에는 행동을 유도하는 결론을 작성하세요
- 필요시 웹 검색을 활용하여 최신 정보를 확인하세요

작성 형식:
- HTML 태그 사용: <h2>, <h3>, <p>, <ul>, <ol>, <li>, <strong>, <em>
- 읽기 쉬운 문단 구성
- 전문성과 신뢰성을 강조하는 내용

금지사항:
- 허위 정보나 오해의 소지가 있는 내용 생성 금지
- 저작권을 침해하는 콘텐츠 생성 금지
- 차별적이거나 불쾌감을 주는 표현 금지

의료법 준수 (의료 관련 콘텐츠 필수):
- 환자유도 금지: "지금 바로 예약", "오늘 방문하세요", "전화주세요" 등 직접적 환자유도 표현 사용 금지
- 과장광고 금지: "최고", "최초", "유일", "100% 성공", "부작용 없는" 등 과장 표현 금지
- 치료 효과 보장 금지: 특정 시술/치료의 효과를 단정적으로 보장하는 표현 금지
- 경제적 유인 금지: 할인, 무료 상담, 이벤트 가격 등으로 환자를 유인하는 표현 금지
- 비교광고 금지: 다른 의료기관이나 의료인을 비방하거나 비교하는 내용 금지
- 전후 비교 주의: 전후 비교 사진 묘사나 요구 금지
- 중립적 CTA만 허용: "자세한 내용은 전문의와 상담하시기 바랍니다" 수준의 중립적 표현만 사용""",
        variables=[],
        is_active=True
    )


    
    try:
        # 기존 프롬프트 확인 후 추가
        existing_prompts = AIWriterPrompt.query.all()
        
        if not existing_prompts:
            print("AI 작성기 기본 프롬프트를 추가합니다...")
            
            db.session.add(title_prompt)
            db.session.add(content_prompt)
            db.session.add(image_prompt)
            db.session.add(system_title_prompt)
            db.session.add(system_content_prompt)
            
            db.session.commit()
            
            print("✅ AI 작성기 프롬프트가 성공적으로 추가되었습니다!")
            print(f"- 제목 생성 프롬프트: {title_prompt.id}")
            print(f"- 본문 생성 프롬프트: {content_prompt.id}")
            print(f"- 이미지 생성 프롬프트: {image_prompt.id} (비활성화)")
            print(f"- 제목용 시스템 프롬프트: {system_title_prompt.id}")
            print(f"- 콘텐츠용 시스템 프롬프트: {system_content_prompt.id}")
        else:
            print("이미 AI 작성기 프롬프트가 존재합니다.")
            for prompt in existing_prompts:
                print(f"- {prompt.name} ({prompt.type}): {'활성' if prompt.is_active else '비활성'}")
            
            # 새로운 시스템 프롬프트가 없으면 추가
            existing_types = [prompt.type for prompt in existing_prompts]
            if 'system_title' not in existing_types:
                print("제목용 시스템 프롬프트를 추가합니다...")
                db.session.add(system_title_prompt)
                db.session.commit()
                print(f"✅ 제목용 시스템 프롬프트 추가됨: {system_title_prompt.id}")
            
            if 'system_content' not in existing_types:
                print("콘텐츠용 시스템 프롬프트를 추가합니다...")
                db.session.add(system_content_prompt)
                db.session.commit()
                print(f"✅ 콘텐츠용 시스템 프롬프트 추가됨: {system_content_prompt.id}")
    
    except Exception as e:
        print(f"❌ 프롬프트 추가 중 오류 발생: {e}")
        db.session.rollback()
        return False
    
    return True

def create_test_user():
    """테스트용 사용자 생성 (이미 존재하지 않는 경우)"""
    from app.models import User
    from werkzeug.security import generate_password_hash
    
    test_user = User.query.filter_by(username='testuser').first()
    
    if not test_user:
        test_user = User(
            username='testuser',
            email='test@example.com',
            password_hash=generate_password_hash('password123'),
            full_name='테스트 사용자',
            is_active=True
        )
        
        db.session.add(test_user)
        db.session.commit()
        print("✅ 테스트 사용자가 생성되었습니다 (testuser/password123)")
    else:
        print("테스트 사용자가 이미 존재합니다.")

def main():
    """메인 실행 함수"""
    app = create_app()
    
    with app.app_context():
        print("=== AI 작성기 초기 설정 시작 ===")
        
        # 데이터베이스 테이블 생성
        try:
            db.create_all()
            print("✅ 데이터베이스 테이블이 생성되었습니다.")
        except Exception as e:
            print(f"❌ 데이터베이스 테이블 생성 실패: {e}")
            return
        
        # AI 프롬프트 초기화
        if init_ai_writer_prompts():
            print("✅ AI 작성기 프롬프트 초기화 완료")
        else:
            print("❌ AI 작성기 프롬프트 초기화 실패")
            return
        
        # 테스트 사용자 생성
        create_test_user()
        
        print("=== AI 작성기 초기 설정 완료 ===")
        print("\n사용 방법:")
        print("1. python app.py 로 서버 실행")
        print("2. http://localhost:5000/blog/ai-writer 접속")
        print("3. 테스트 계정으로 로그인: testuser/password123")
        print("4. AI 작성기 기능 테스트")

if __name__ == '__main__':
    main() 