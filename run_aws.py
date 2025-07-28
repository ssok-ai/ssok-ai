#!/usr/bin/env python3
"""
AWS RDS 환경에서 Flask 애플리케이션 실행 스크립트
"""

import os
from app import create_app

def main():
    """AWS RDS 환경에서 애플리케이션 실행"""
    
    # AWS RDS 환경변수 설정
    os.environ.update({
        'FLASK_APP': 'app.py',
        'FLASK_ENV': 'development',
        'FLASK_DEBUG': 'True',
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
    
    # Flask 애플리케이션 생성 및 실행
    app = create_app('development')
    
    try:
        app.run(
            host='0.0.0.0',
            port=5000,
            debug=True,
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