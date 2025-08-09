#!/usr/bin/env python3
"""
AWS RDS 환경에서 Flask 애플리케이션 실행 스크립트
"""

import os
from dotenv import load_dotenv

# 환경변수 로드를 맨 먼저 수행
load_dotenv()

from app import create_app
from app.utils.ai_generator import set_gemini_client, set_app_instance

def main():
    """AWS RDS 환경에서 애플리케이션 실행"""
    
    # AWS RDS 환경변수 설정
    os.environ.update({
        'FLASK_APP': 'app.py',
        'FLASK_ENV': 'production',
        'FLASK_DEBUG': 'False',
        'DB_HOST': 'alzalai.ct8eam2egaqr.ap-northeast-2.rds.amazonaws.com',
        'DB_PORT': '3306',
        'DB_NAME': 'alzal_blog',
        'DB_USER': 'alzalai',
        'DB_PASSWORD': 'Dkfwkf12!',
        'SECRET_KEY': 'aws-rds-alzal-blog-secret-key-2024'
    })
    
    print("🚀 AWS RDS 환경에서 Alzal Blog 시작 중...")
    print(f"📍 데이터베이스: {os.environ['DB_HOST']}")
    print(f"📊 데이터베이스명: {os.environ['DB_NAME']}")
    print("=" * 50)
    
    # Gemini API 설정
    try:
        from google import genai  # 새로운 Gemini 라이브러리
        from google.genai import types
        
        # Gemini API 키 설정
        gemini_api_key = os.environ.get("GEMINI_API_KEY")
        print(f"🔍 환경변수 확인 - GEMINI_API_KEY: {'설정됨' if gemini_api_key else '없음'}")
        
        if gemini_api_key:
            # API 키 마스킹하여 로그에 출력 (보안상 앞 4자리만)
            masked_key = gemini_api_key[:4] + "*" * (len(gemini_api_key) - 8) + gemini_api_key[-4:] if len(gemini_api_key) > 8 else "****"
            print(f"🔑 API 키 (마스킹): {masked_key}")
            
            gemini_client = genai.Client(api_key=gemini_api_key)
            set_gemini_client(gemini_client)
            print("✅ Gemini API 클라이언트가 설정되었습니다.")
        else:
            print("⚠️ GEMINI_API_KEY 환경변수가 설정되지 않았습니다.")
            
    except ImportError:
        print("⚠️ google-genai 패키지가 설치되지 않았습니다.")
    except Exception as e:
        print(f"⚠️ Gemini API 설정 실패: {e}")

    # Flask 애플리케이션 생성 및 실행 (리로더 비활성화를 위해 운영설정 사용)
    app = create_app('production')

    # 템플릿 자동 리로드 비활성화
    try:
        app.config['TEMPLATES_AUTO_RELOAD'] = False
        app.jinja_env.auto_reload = False
    except Exception:
        pass
    
    # AI 생성기에 앱 인스턴스 설정
    set_app_instance(app)
    
    try:
        app.run(
            host='0.0.0.0',
            port=5000,
            debug=False,
            use_reloader=False,
            threaded=True
        )
    except KeyboardInterrupt:
        print("\n👋 애플리케이션이 종료되었습니다.")
    except Exception as e:
        print(f"❌ 애플리케이션 실행 오류: {str(e)}")
        print("\n💡 문제 해결:")
        print("1. python aws_rds_setup.py 실행하여 연결 확인")
        print("2. 데이터베이스 초기화: python init_db.py")
        print("3. 의존성 설치: pip install -r requirements.txt")

if __name__ == '__main__':
    main() 