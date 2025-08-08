#!/usr/bin/env python3
"""
결제 시스템 데이터베이스 초기화 스크립트
BillingProfile, Subscription 테이블을 생성합니다.
"""

import sys
import os
from flask import Flask
from app import create_app, db
from app.models import BillingProfile, Subscription

def init_payment_tables():
    """결제 관련 테이블 초기화"""
    print("🔧 결제 시스템 데이터베이스 초기화를 시작합니다...")
    
    try:
        # Flask 앱 생성 및 컨텍스트 설정
        app = create_app()
        
        with app.app_context():
            # 테이블 생성
            print("📊 결제 관련 테이블을 생성하는 중...")
            db.create_all()
            
            print("✅ 다음 테이블이 성공적으로 생성되었습니다:")
            print("   - billing_profiles (빌링 프로파일)")
            print("   - subscriptions (구독 정보)")
            
            # 데이터베이스 연결 테스트
            print("\n🔍 데이터베이스 연결을 테스트하는 중...")
            
            # 테이블 존재 확인
            inspector = db.inspect(db.engine)
            existing_tables = inspector.get_table_names()
            
            required_tables = ['billing_profiles', 'subscriptions']
            missing_tables = [table for table in required_tables if table not in existing_tables]
            
            if missing_tables:
                print(f"⚠️ 다음 테이블이 누락되었습니다: {missing_tables}")
                return False
            
            print("✅ 모든 결제 관련 테이블이 정상적으로 생성되었습니다!")
            
            print("\n💳 포트원 V2 + 토스페이먼츠 정기결제 시스템이 준비되었습니다!")
            print("📍 요금제 페이지: http://localhost:5000/pricing")
            print("📍 구독 관리 API: http://localhost:5000/payments/subscriptions")
            
            return True
            
    except Exception as e:
        print(f"❌ 데이터베이스 초기화 중 오류가 발생했습니다: {str(e)}")
        return False

def main():
    """메인 함수"""
    print("=" * 60)
    print("🚀 ALZAL BLOG - 결제 시스템 초기화")
    print("=" * 60)
    
    success = init_payment_tables()
    
    if success:
        print("\n🎉 결제 시스템 초기화가 완료되었습니다!")
        print("\n다음 단계:")
        print("1. .env 파일에 포트원 API 정보를 설정하세요:")
        print("   - PORTONE_STORE_ID")
        print("   - PORTONE_API_SECRET") 
        print("   - PORTONE_CHANNEL_KEY")
        print("\n2. Flask 앱을 실행하세요:")
        print("   python app.py")
        print("\n3. /pricing 페이지에서 정기결제를 테스트해보세요!")
        
        sys.exit(0)
    else:
        print("\n❌ 초기화에 실패했습니다.")
        sys.exit(1)

if __name__ == '__main__':
    main()
