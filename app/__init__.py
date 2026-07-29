from flask import Flask, request, redirect
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager
from config import config
from sqlalchemy import event, text
import json
import os

# Flask 확장 인스턴스 생성
db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()

def create_app(config_name='default'):
    """Flask 애플리케이션 팩토리 함수"""
    app = Flask(__name__)
    
    # 설정 로드
    app.config.from_object(config[config_name])
    # 템플릿 자동 리로드 전역 비활성화
    app.config['TEMPLATES_AUTO_RELOAD'] = False
    try:
        app.jinja_env.auto_reload = False
    except Exception:
        pass
    
    # JSON 한글 처리 설정
    app.config['JSON_AS_ASCII'] = False
    app.config['JSONIFY_PRETTYPRINT_REGULAR'] = True
    
    # Flask의 기본 JSON 인코더 설정 (한글 깨짐 방지)
    app.json.ensure_ascii = False
    
    # 확장 초기화 (AWS RDS 최적화된 설정 적용)
    db.init_app(app)
    migrate.init_app(app, db)
    
    # Flask-Login 초기화
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = '이 페이지에 접근하려면 로그인이 필요합니다.'
    login_manager.login_message_category = 'info'
    
    # 블루프린트 등록
    from app.main import bp as main_bp
    app.register_blueprint(main_bp)
    
    from app.auth import bp as auth_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')
    
    from app.blog import bp as blog_bp
    app.register_blueprint(blog_bp, url_prefix='/blog')
    
    from app.blog.ai_writer import bp as ai_writer_bp
    app.register_blueprint(ai_writer_bp)
    
    from app.admin import bp as admin_bp
    app.register_blueprint(admin_bp, url_prefix='/admin')
    
    from app.payments import payments_bp
    app.register_blueprint(payments_bp, url_prefix='/payments')
    
    # Support (Help Center / Contact)
    try:
        from app.support import bp as support_bp
        app.register_blueprint(support_bp, url_prefix='/support')
    except Exception as _support_err:
        print(f"⚠️ support 블루프린트 등록 실패(무시됨): {_support_err}")
    
    # Flask-Login 사용자 로더
    @login_manager.user_loader
    def load_user(user_id):
        from app.models import User
        return User.query.get(int(user_id))
    
    # AI 생성기에 앱 인스턴스 설정
    from app.utils.ai_generator import set_app_instance
    set_app_instance(app)

    # AI 콘텐츠 정리 스케줄러 시작 (30일 만료, 1시간 간격)
    try:
        from app.utils.content_cleanup import start_ai_content_cleanup_scheduler
        start_ai_content_cleanup_scheduler(app, interval_seconds=3600, days=30)
    except Exception as _cleanup_err:
        # 스케줄러 오류는 기동을 막지 않음
        print(f"⚠️ 콘텐츠 정리 스케줄러 시작 실패(무시됨): {_cleanup_err}")
    
    # 구독 자동 갱신 스케줄러 시작 (5분 간격)
    # DISABLE_SUBSCRIPTION_RENEWAL=true 시 미기동 — 이관 검증 등 이중 청구 방지용
    if str(os.environ.get('DISABLE_SUBSCRIPTION_RENEWAL', 'false')).lower() in ('1', 'true', 'yes'):
        print("Subscription renewal scheduler disabled by DISABLE_SUBSCRIPTION_RENEWAL")
    else:
        try:
            from app.utils.subscription_scheduler import start_subscription_renewal_scheduler
            start_subscription_renewal_scheduler(app, interval_seconds=300)
        except Exception as _sub_sched_err:
            print(f"⚠️ 구독 갱신 스케줄러 시작 실패(무시됨): {_sub_sched_err}")
    
    # 마크다운 필터 등록
    from app.utils.markdown_helper import render_markdown, safe_markdown
    app.jinja_env.filters['markdown'] = safe_markdown
    app.jinja_env.filters['render_markdown'] = render_markdown
    
    # www 강제 리다이렉트 (301) - 운영 환경에서 사용
    try:
        base_domain = app.config.get('BASE_DOMAIN')
        force_www = bool(app.config.get('FORCE_WWW_REDIRECT'))

        if force_www and base_domain:
            @app.before_request
            def _force_www_redirect():
                # 로컬/테스트 환경은 제외
                host_only = request.host.split(':')[0].lower()
                if host_only in ('localhost', '127.0.0.1', '0.0.0.0') or app.testing:
                    return None

                # 이미 www 이거나 다른 서브도메인은 건드리지 않음
                if host_only == f"www.{base_domain}".lower() or host_only.endswith(f".{base_domain}".lower()):
                    return None

                # 베이스 도메인으로 접근 시 www로 301 이동
                if host_only == base_domain.lower():
                    scheme = request.headers.get('X-Forwarded-Proto', request.scheme)
                    new_host = f"www.{base_domain}"
                    path = request.path
                    qs = ('?' + request.query_string.decode('utf-8')) if request.query_string else ''
                    new_url = f"{scheme}://{new_host}{path}{qs}"
                    return redirect(new_url, code=301)

                return None
    except Exception as _redir_err:
        # 리다이렉트 로직 문제는 앱 기동을 막지 않음
        print(f"⚠️ www 리다이렉트 설정 무시됨: {_redir_err}")

    # 데이터베이스 연결 시 문자셋 설정을 위한 지연 초기화
    def init_charset_settings():
        """앱 컨텍스트 내에서 문자셋 설정"""
        try:
            with app.app_context():
                # 간단한 쿼리로 연결 테스트 및 문자셋 확인
                with db.engine.connect() as connection:
                    connection.execute(db.text("SET NAMES utf8mb4"))
                    connection.execute(db.text("SET CHARACTER SET utf8mb4"))
                    print("✅ 데이터베이스 문자셋 설정 완료")
        except Exception as e:
            print(f"⚠️ 문자셋 설정 실패 (무시됨): {e}")
    
    # CLI 명령어로 문자셋 초기화 등록
    @app.cli.command()
    def init_charset():
        """데이터베이스 문자셋 초기화"""
        init_charset_settings()
    
    # 앱 시작 시 문자셋 설정 시도
    try:
        init_charset_settings()
    except:
        pass  # 초기화 시에는 실패해도 무시
    
    return app

# 모델 임포트 (순환 임포트 방지를 위해 팩토리 함수 밖에서)
from app import models 


