#!/usr/bin/env python3
"""
AWS RDS MySQL 연결 테스트 및 설정 스크립트
"""

import os
import sys
import pymysql
from datetime import datetime

# AWS RDS 데이터베이스 설정
AWS_RDS_CONFIG = {
    'host': 'alzalai.ct8eam2egaqr.ap-northeast-2.rds.amazonaws.com',
    'user': 'alzalai',
    'password': 'Dkfwkf12!',
    'database': 'alzal_blog',
    'port': 3306,
    'charset': 'utf8mb4',
    'autocommit': True,
    'connect_timeout': 60
}

def test_rds_connection():
    """AWS RDS 연결 테스트"""
    print("🔍 AWS RDS MySQL 연결 테스트 중...")
    
    try:
        # PyMySQL을 사용한 연결 테스트
        connection = pymysql.connect(**AWS_RDS_CONFIG)
        
        with connection.cursor() as cursor:
            # 기본 정보 확인
            cursor.execute("SELECT VERSION()")
            version = cursor.fetchone()
            print(f"✅ MySQL 버전: {version[0]}")
            
            cursor.execute("SELECT DATABASE()")
            current_db = cursor.fetchone()
            print(f"✅ 현재 데이터베이스: {current_db[0]}")
            
            cursor.execute("SHOW CHARSET LIKE 'utf8mb4'")
            charset_info = cursor.fetchone()
            if charset_info:
                print(f"✅ UTF8MB4 문자셋 지원: {charset_info[0]}")
            
            # 테이블 존재 확인
            cursor.execute("SHOW TABLES")
            tables = cursor.fetchall()
            print(f"📋 기존 테이블 수: {len(tables)}")
            
            if tables:
                print("📋 기존 테이블 목록:")
                for table in tables:
                    print(f"   - {table[0]}")
        
        connection.close()
        print("✅ AWS RDS 연결 테스트 성공!")
        return True
        
    except Exception as e:
        print(f"❌ AWS RDS 연결 실패: {str(e)}")
        print("\n🔧 해결 방법:")
        print("1. VPC 보안 그룹에서 포트 3306이 열려있는지 확인")
        print("2. RDS 인스턴스가 퍼블릭 액세스 가능한지 확인")
        print("3. 데이터베이스 사용자 권한 확인")
        print("4. 네트워크 연결 상태 확인")
        return False

def setup_database():
    """데이터베이스 초기 설정"""
    print("\n🔧 데이터베이스 초기 설정 중...")
    
    try:
        connection = pymysql.connect(**AWS_RDS_CONFIG)
        
        with connection.cursor() as cursor:
            # UTF8MB4 문자셋으로 데이터베이스 설정 확인
            cursor.execute(f"""
                ALTER DATABASE {AWS_RDS_CONFIG['database']} 
                CHARACTER SET utf8mb4 
                COLLATE utf8mb4_general_ci
            """)
            print("✅ 데이터베이스 문자셋 설정 완료")
            
            # 타임존 설정 확인
            cursor.execute("SELECT @@time_zone")
            timezone = cursor.fetchone()
            print(f"🕐 데이터베이스 타임존: {timezone[0]}")
            
        connection.close()
        print("✅ 데이터베이스 초기 설정 완료!")
        return True
        
    except Exception as e:
        print(f"❌ 데이터베이스 설정 실패: {str(e)}")
        return False

def create_env_file():
    """AWS RDS 설정이 포함된 .env 파일 생성"""
    env_content = f"""# Flask 애플리케이션 설정
FLASK_APP=app.py
FLASK_ENV=development
FLASK_DEBUG=True
SECRET_KEY=your-aws-secret-key-change-this

# AWS RDS MySQL 데이터베이스 설정
DB_HOST={AWS_RDS_CONFIG['host']}
DB_PORT={AWS_RDS_CONFIG['port']}
DB_NAME={AWS_RDS_CONFIG['database']}
DB_USER={AWS_RDS_CONFIG['user']}
DB_PASSWORD={AWS_RDS_CONFIG['password']}

# Flask-SQLAlchemy 설정
SQLALCHEMY_TRACK_MODIFICATIONS=False
SQLALCHEMY_ECHO=True

# 로컬 테스트용 (필요시 주석 해제)
# DB_HOST=localhost
# DB_USER=root
# DB_PASSWORD=local_password
"""
    
    try:
        with open('.env', 'w', encoding='utf-8') as f:
            f.write(env_content)
        print("✅ .env 파일이 생성되었습니다!")
        return True
    except Exception as e:
        print(f"❌ .env 파일 생성 실패: {str(e)}")
        return False

def check_flask_app():
    """Flask 애플리케이션 설정 확인"""
    print("\n🔍 Flask 애플리케이션 설정 확인 중...")
    
    try:
        # 환경변수 설정
        os.environ['DB_HOST'] = AWS_RDS_CONFIG['host']
        os.environ['DB_USER'] = AWS_RDS_CONFIG['user']
        os.environ['DB_PASSWORD'] = AWS_RDS_CONFIG['password']
        os.environ['DB_NAME'] = AWS_RDS_CONFIG['database']
        os.environ['DB_PORT'] = str(AWS_RDS_CONFIG['port'])
        
        # Flask 애플리케이션 임포트 테스트
        from app import create_app, db
        
        app = create_app('development')
        
        with app.app_context():
            # 데이터베이스 연결 테스트 (SQLAlchemy 2.0 호환)
            with db.engine.connect() as connection:
                result = connection.execute(db.text("SELECT 1"))
                result.fetchone()
            print("✅ Flask-SQLAlchemy 연결 성공!")
            
            # 테이블 존재 확인
            from sqlalchemy import inspect
            inspector = inspect(db.engine)
            tables = inspector.get_table_names()
            print(f"📋 SQLAlchemy 감지 테이블 수: {len(tables)}")
            
        return True
        
    except Exception as e:
        print(f"❌ Flask 애플리케이션 설정 오류: {str(e)}")
        print("\n💡 해결 방법:")
        print("1. pip install -r requirements.txt 실행")
        print("2. 환경변수 설정 확인")
        print("3. 데이터베이스 마이그레이션 실행: flask db upgrade")
        return False

def main():
    """메인 실행 함수"""
    print("🚀 AWS RDS MySQL 설정 및 연결 테스트")
    print("=" * 50)
    
    # 1. RDS 연결 테스트
    if not test_rds_connection():
        sys.exit(1)
    
    # 2. 데이터베이스 설정
    if not setup_database():
        print("⚠️  데이터베이스 설정은 건너뜁니다.")
    
    # 3. .env 파일 생성
    if not os.path.exists('.env'):
        create_env_file()
    else:
        print("⚠️  .env 파일이 이미 존재합니다.")
    
    # 4. Flask 애플리케이션 확인
    if check_flask_app():
        print("\n🎉 AWS RDS 설정이 완료되었습니다!")
        print("\n📋 다음 단계:")
        print("1. python init_db.py (데이터베이스 초기화)")
        print("2. python app.py (애플리케이션 실행)")
    else:
        print("\n❌ Flask 애플리케이션 설정에 문제가 있습니다.")
        print("위의 해결 방법을 참고하여 문제를 해결해주세요.")

if __name__ == '__main__':
    main() 