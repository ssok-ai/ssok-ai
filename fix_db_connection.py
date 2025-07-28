#!/usr/bin/env python3
"""
데이터베이스 연결 문제 해결 및 테스트 스크립트
"""

import os
import sys
import pymysql
from sqlalchemy import create_engine, text

def test_pymysql_direct():
    """PyMySQL 직접 연결 테스트"""
    print("🔍 PyMySQL 직접 연결 테스트...")
    
    try:
        connection = pymysql.connect(
            host='alzalai.ct8eam2egaqr.ap-northeast-2.rds.amazonaws.com',
            user='alzalai',
            password='Dkfwkf12!',
            database='alzal_blog',
            port=3306,
            charset='utf8mb4',
            connect_timeout=60
        )
        
        with connection.cursor() as cursor:
            cursor.execute("SELECT VERSION()")
            version = cursor.fetchone()
            print(f"✅ MySQL 버전: {version[0]}")
            
            cursor.execute("SELECT DATABASE()")
            db_name = cursor.fetchone()
            print(f"✅ 현재 데이터베이스: {db_name[0]}")
        
        connection.close()
        print("✅ PyMySQL 직접 연결 성공!")
        return True
        
    except Exception as e:
        print(f"❌ PyMySQL 연결 실패: {str(e)}")
        return False

def test_sqlalchemy_engine():
    """SQLAlchemy 엔진 연결 테스트"""
    print("\n🔍 SQLAlchemy 엔진 연결 테스트...")
    
    try:
        # 간단한 URI로 테스트
        database_uri = "mysql+pymysql://alzalai:Dkfwkf12!@alzalai.ct8eam2egaqr.ap-northeast-2.rds.amazonaws.com:3306/alzal_blog?charset=utf8mb4"
        
        engine = create_engine(
            database_uri,
            pool_size=5,
            pool_recycle=120,
            pool_pre_ping=True,
            connect_args={
                'charset': 'utf8mb4',
                'connect_timeout': 60
            }
        )
        
        with engine.connect() as connection:
            result = connection.execute(text("SELECT VERSION()"))
            version = result.fetchone()[0]
            print(f"✅ MySQL 버전: {version}")
            
            result = connection.execute(text("SELECT DATABASE()"))
            db_name = result.fetchone()[0]
            print(f"✅ 현재 데이터베이스: {db_name}")
            
            # 테이블 목록 확인
            result = connection.execute(text("SHOW TABLES"))
            tables = result.fetchall()
            print(f"📋 기존 테이블 수: {len(tables)}")
        
        print("✅ SQLAlchemy 엔진 연결 성공!")
        return True
        
    except Exception as e:
        print(f"❌ SQLAlchemy 연결 실패: {str(e)}")
        return False

def test_flask_app():
    """Flask 애플리케이션 연결 테스트"""
    print("\n🔍 Flask 애플리케이션 연결 테스트...")
    
    try:
        # 환경변수 설정
        os.environ.update({
            'DB_HOST': 'alzalai.ct8eam2egaqr.ap-northeast-2.rds.amazonaws.com',
            'DB_USER': 'alzalai',
            'DB_PASSWORD': 'Dkfwkf12!',
            'DB_NAME': 'alzal_blog',
            'DB_PORT': '3306',
            'SECRET_KEY': 'test-secret-key'
        })
        
        from app import create_app, db
        app = create_app('development')
        
        with app.app_context():
            # 연결 테스트
            with db.engine.connect() as connection:
                result = connection.execute(text("SELECT 1"))
                result.fetchone()
            
            print("✅ Flask-SQLAlchemy 연결 성공!")
            
            # 데이터베이스 정보 확인
            with db.engine.connect() as connection:
                result = connection.execute(text("SELECT VERSION()"))
                version = result.fetchone()[0]
                print(f"📊 MySQL 버전: {version}")
                
                result = connection.execute(text("SHOW TABLES"))
                tables = result.fetchall()
                print(f"📋 테이블 수: {len(tables)}")
            
        return True
        
    except Exception as e:
        print(f"❌ Flask 애플리케이션 연결 실패: {str(e)}")
        return False

def create_tables():
    """테이블 생성"""
    print("\n🔧 데이터베이스 테이블 생성 중...")
    
    try:
        # 환경변수 설정
        os.environ.update({
            'DB_HOST': 'alzalai.ct8eam2egaqr.ap-northeast-2.rds.amazonaws.com',
            'DB_USER': 'alzalai',
            'DB_PASSWORD': 'Dkfwkf12!',
            'DB_NAME': 'alzal_blog',
            'DB_PORT': '3306',
            'SECRET_KEY': 'test-secret-key'
        })
        
        from app import create_app, db
        app = create_app('development')
        
        with app.app_context():
            # 모든 테이블 생성
            db.create_all()
            print("✅ 테이블 생성 완료!")
            
            # 생성된 테이블 확인
            with db.engine.connect() as connection:
                result = connection.execute(text("SHOW TABLES"))
                tables = result.fetchall()
                print(f"📋 생성된 테이블 수: {len(tables)}")
                
                if tables:
                    print("📋 테이블 목록:")
                    for table in tables:
                        print(f"   - {table[0]}")
            
        return True
        
    except Exception as e:
        print(f"❌ 테이블 생성 실패: {str(e)}")
        return False

def main():
    """메인 실행 함수"""
    print("🚀 데이터베이스 연결 문제 해결 및 테스트")
    print("=" * 50)
    
    # 1. PyMySQL 직접 연결 테스트
    if not test_pymysql_direct():
        print("❌ 기본 연결에 문제가 있습니다. 네트워크 및 인증 정보를 확인하세요.")
        sys.exit(1)
    
    # 2. SQLAlchemy 엔진 테스트
    if not test_sqlalchemy_engine():
        print("❌ SQLAlchemy 엔진 연결에 문제가 있습니다.")
        sys.exit(1)
    
    # 3. Flask 애플리케이션 테스트
    if not test_flask_app():
        print("❌ Flask 애플리케이션 연결에 문제가 있습니다.")
        sys.exit(1)
    
    # 4. 테이블 생성
    if create_tables():
        print("\n🎉 데이터베이스 연결 및 테이블 생성 완료!")
        print("\n📋 다음 단계:")
        print("1. python init_db.py (샘플 데이터 생성)")
        print("2. python run_aws.py (애플리케이션 실행)")
    else:
        print("❌ 테이블 생성에 실패했습니다.")

if __name__ == '__main__':
    main() 