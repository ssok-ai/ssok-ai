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
from flask_migrate import upgrade

# OpenRouter API 설정 확인
openrouter_api_key = os.environ.get("OPENROUTER_API_KEY")
if openrouter_api_key:
    masked_key = openrouter_api_key[:8] + "*" * (len(openrouter_api_key) - 12) + openrouter_api_key[-4:] if len(openrouter_api_key) > 12 else "****"
    print(f"✅ OpenRouter API 키 설정됨: {masked_key}")
else:
    print("⚠️ OPENROUTER_API_KEY 환경변수가 설정되지 않았습니다.")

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