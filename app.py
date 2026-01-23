import os
import logging
from dotenv import load_dotenv

# 환경변수 로드를 맨 먼저 수행
load_dotenv()

# 로깅 설정
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s: %(message)s'
)

from app import create_app, db
from app.models import User, Post, Category, Tag, Comment, AIWriterPrompt, AIWriterSession, AIGeneratedContent
from app.utils.ai_generator import set_gemini_client
from flask_migrate import upgrade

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
    print("⚠️ google-genai 패키지가 설치되지 않았습니다. 더미 데이터로 작동합니다.")
except Exception as e:
    print(f"⚠️ Gemini API 설정 실패: {e}. 더미 데이터로 작동합니다.")

# Flask 애플리케이션 생성
app = create_app(os.getenv('FLASK_CONFIG') or 'default')

@app.shell_context_processor
def make_shell_context():
    """Flask Shell에서 사용할 컨텍스트 정의"""
    return {
        'db': db,
        'User': User,
        'Post': Post,
        'Category': Category,
        'Tag': Tag,
        'Comment': Comment,
        'AIWriterPrompt': AIWriterPrompt,
        'AIWriterSession': AIWriterSession,
        'AIGeneratedContent': AIGeneratedContent
    }

@app.cli.command()
def deploy():
    """배포를 위한 명령어"""
    # 데이터베이스 마이그레이션
    upgrade()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=False, use_reloader=False, host='0.0.0.0', port=port)