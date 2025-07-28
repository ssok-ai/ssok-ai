from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from config import config

# Flask 확장 인스턴스 생성
db = SQLAlchemy()
migrate = Migrate()

def create_app(config_name='default'):
    """Flask 애플리케이션 팩토리 함수"""
    app = Flask(__name__)
    
    # 설정 로드
    app.config.from_object(config[config_name])
    
    # 확장 초기화 (AWS RDS 최적화된 설정 적용)
    db.init_app(app)
    migrate.init_app(app, db)
    
    # 블루프린트 등록
    from app.main import bp as main_bp
    app.register_blueprint(main_bp)
    
    from app.auth import bp as auth_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')
    
    from app.blog import bp as blog_bp
    app.register_blueprint(blog_bp, url_prefix='/blog')
    
    return app

# 모델 임포트 (순환 임포트 방지를 위해 팩토리 함수 밖에서)
from app import models 