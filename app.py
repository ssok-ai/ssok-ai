import os
from app import create_app, db
from app.models import User, Post, Category, Tag, Comment
from flask_migrate import upgrade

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
        'Comment': Comment
    }

@app.cli.command()
def deploy():
    """배포를 위한 명령어"""
    # 데이터베이스 마이그레이션
    upgrade()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000) 