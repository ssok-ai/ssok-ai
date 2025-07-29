#!/usr/bin/env python3
"""
데이터베이스 문자셋을 utf8mb4로 변경하는 스크립트
한글 저장 문제 해결을 위함
"""

import pymysql
import os
from dotenv import load_dotenv

load_dotenv()

# 데이터베이스 연결 정보
DB_CONFIG = {
    'host': os.environ.get('DB_HOST', 'alzalai.ct8eam2egaqr.ap-northeast-2.rds.amazonaws.com'),
    'port': int(os.environ.get('DB_PORT', '3306')),
    'user': os.environ.get('DB_USER', 'alzalai'),
    'password': os.environ.get('DB_PASSWORD', 'Dkfwkf12!'),
    'database': os.environ.get('DB_NAME', 'alzal_blog'),
    'charset': 'utf8mb4'
}

def fix_database_charset():
    """데이터베이스와 테이블의 문자셋을 utf8mb4로 변경"""
    
    try:
        # 데이터베이스 연결
        connection = pymysql.connect(**DB_CONFIG)
        cursor = connection.cursor()
        
        print("🔧 데이터베이스 문자셋 수정 시작...")
        
        # 1. 데이터베이스 문자셋 변경
        print("📋 데이터베이스 문자셋 변경...")
        cursor.execute(f"ALTER DATABASE {DB_CONFIG['database']} CHARACTER SET = utf8mb4 COLLATE = utf8mb4_unicode_ci;")
        
        # 2. 모든 테이블 조회
        cursor.execute("SHOW TABLES;")
        tables = cursor.fetchall()
        
        for (table_name,) in tables:
            print(f"🔄 테이블 '{table_name}' 문자셋 변경 중...")
            
            # 테이블 문자셋 변경
            cursor.execute(f"ALTER TABLE {table_name} CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
            
            # JSON 컬럼들 확인 및 수정
            cursor.execute(f"""
                SELECT COLUMN_NAME, DATA_TYPE 
                FROM INFORMATION_SCHEMA.COLUMNS 
                WHERE TABLE_SCHEMA = '{DB_CONFIG['database']}' 
                AND TABLE_NAME = '{table_name}'
                AND DATA_TYPE = 'json';
            """)
            
            json_columns = cursor.fetchall()
            for (column_name, data_type) in json_columns:
                print(f"  📝 JSON 컬럼 '{column_name}' 확인됨")
        
        # 3. 변경사항 커밋
        connection.commit()
        print("✅ 데이터베이스 문자셋 수정 완료!")
        
        # 4. 결과 확인
        print("\n📊 현재 데이터베이스 상태:")
        cursor.execute(f"""
            SELECT DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME 
            FROM INFORMATION_SCHEMA.SCHEMATA 
            WHERE SCHEMA_NAME = '{DB_CONFIG['database']}';
        """)
        result = cursor.fetchone()
        print(f"데이터베이스 문자셋: {result[0]}, 콜레이션: {result[1]}")
        
    except Exception as e:
        print(f"❌ 오류 발생: {e}")
        connection.rollback()
        
    finally:
        if 'connection' in locals():
            connection.close()

if __name__ == "__main__":
    fix_database_charset() 