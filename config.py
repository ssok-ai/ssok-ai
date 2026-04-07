import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    """기본 설정 클래스"""
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # 데이터베이스 설정
    DB_HOST = os.environ.get('DB_HOST', 'alzalai.ct8eam2egaqr.ap-northeast-2.rds.amazonaws.com')
    DB_PORT = os.environ.get('DB_PORT', '3306')
    DB_NAME = os.environ.get('DB_NAME', 'alzal_blog')
    DB_USER = os.environ.get('DB_USER', 'alzalai')
    DB_PASSWORD = os.environ.get('DB_PASSWORD', 'Dkfwkf12!')
    
    # MySQL 연결 옵션 (AWS RDS 최적화)
    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
        f"?charset=utf8mb4&use_unicode=1"
    )
    
    # SQLAlchemy 엔진 옵션 (AWS RDS 최적화)
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_size': 10,
        'pool_recycle': 120,
        'pool_pre_ping': True,
        'pool_timeout': 20,
        'max_overflow': 30,
        'connect_args': {
            'charset': 'utf8mb4',
            'use_unicode': True,
            'connect_timeout': 60,
            'read_timeout': 30,
            'write_timeout': 30
        }
    }
    
    # AI API 설정
    ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY')
    OPENROUTER_API_KEY = os.environ.get('OPENROUTER_API_KEY')
    GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')  # Veo 비디오 생성에만 사용
    
    # 도메인/리다이렉트 설정
    # 예: BASE_DOMAIN=ssokai.kr, FORCE_WWW_REDIRECT=true
    BASE_DOMAIN = os.environ.get('BASE_DOMAIN')
    FORCE_WWW_REDIRECT = str(os.environ.get('FORCE_WWW_REDIRECT', 'false')).lower() in ('1', 'true', 'yes')
    
    # 세션/리멤버 쿠키 도메인 설정 (www/비www 모두에서 동작)
    if BASE_DOMAIN:
        SESSION_COOKIE_DOMAIN = f".{BASE_DOMAIN}"
        REMEMBER_COOKIE_DOMAIN = f".{BASE_DOMAIN}"
    else:
        SESSION_COOKIE_DOMAIN = None
        REMEMBER_COOKIE_DOMAIN = None
    
    # 포트원 결제 설정
    PORTONE_STORE_ID = os.environ.get('PORTONE_STORE_ID', 'store-83c00d04-681f-42f5-9407-47b352217561')
    PORTONE_API_SECRET = os.environ.get('PORTONE_API_SECRET', 'HANRJfja3s99wdqfE57TZ2pPGk20GYyrVX23RPMwKNHtwdjV8w4V8qJGuK4ldraXzpw3ETZHyBXuPU6N')
    # 단건 결제 채널 키 (크레딧 구매)
    PORTONE_CHANNEL_KEY = os.environ.get('PORTONE_CHANNEL_KEY', 'channel-key-7aca37b3-6774-47d0-b57b-9cd7940ea6de')
    # 정기결제(빌링키) 채널 키
    PORTONE_BILLING_CHANNEL_KEY = os.environ.get('PORTONE_BILLING_CHANNEL_KEY', 'channel-key-71e6a202-3f10-4b99-a63c-b4b269cceeb8')
    # 토스페이먼츠 MID (정기결제 채널)
    PORTONE_TOSSPAYMENTS_MID = os.environ.get('PORTONE_TOSSPAYMENTS_MID', 'bill_im_ss69up')

class DevelopmentConfig(Config):
    """개발 환경 설정"""
    DEBUG = False
    SQLALCHEMY_ECHO = False
    # 템플릿 자동 리로드 방지
    TEMPLATES_AUTO_RELOAD = False

class ProductionConfig(Config):
    """운영 환경 설정"""
    DEBUG = False
    SQLALCHEMY_ECHO = False
    # 템플릿 자동 리로드 방지
    TEMPLATES_AUTO_RELOAD = False
    # 보안 쿠키 설정 (HTTPS 환경 권장)
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True

class TestingConfig(Config):
    """테스트 환경 설정"""
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
} 

