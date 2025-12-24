"""
결제 관련 라우트
포트원 V2를 사용한 토스페이먼츠 정기결제 구현
"""
import os
import uuid
import requests
import base64
import json
from datetime import datetime, timedelta
import math
from flask import request, jsonify, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from app.payments import payments_bp
from app import db
from app.models import BillingProfile, Subscription, User, CreditBucket, SubscriptionPlan
from app.utils.credits import add_credit_bucket
import logging

# 로깅 설정
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

# 포트원 설정
PORTONE_STORE_ID = os.environ.get('PORTONE_STORE_ID', 'store-83c00d04-681f-42f5-9407-47b352217561')
PORTONE_API_SECRET = os.environ.get('PORTONE_API_SECRET', 'HANRJfja3s99wdqfE57TZ2pPGk20GYyrVX23RPMwKNHtwdjV8w4V8qJGuK4ldraXzpw3ETZHyBXuPU6N')
# 단건 결제 채널키 (크레딧 결제)
PORTONE_CHANNEL_KEY = os.environ.get('PORTONE_CHANNEL_KEY', 'channel-key-7aca37b3-6774-47d0-b57b-9cd7940ea6de')
# 정기결제(빌링키) 채널키
PORTONE_BILLING_CHANNEL_KEY = os.environ.get('PORTONE_BILLING_CHANNEL_KEY', 'channel-key-71e6a202-3f10-4b99-a63c-b4b269cceeb8')
# 토스페이먼츠 MID (정기결제 채널)
PORTONE_TOSSPAYMENTS_MID = os.environ.get('PORTONE_TOSSPAYMENTS_MID', 'bill_im_ss69up')

# 포트원 설정 로깅
logger.info(f"포트원 설정 - Store ID: {PORTONE_STORE_ID}")
logger.info(f"포트원 설정 - API Secret: {PORTONE_API_SECRET[:10]}..." if PORTONE_API_SECRET else "포트원 설정 - API Secret: 없음")
logger.info(f"포트원 설정 - Channel Key: {PORTONE_CHANNEL_KEY}")
logger.info(f"포트원 설정 - Billing Channel Key: {PORTONE_BILLING_CHANNEL_KEY}")
logger.info(f"포트원 설정 - TossPayments MID: {PORTONE_TOSSPAYMENTS_MID}")

# 개별 크레딧 구매 단가 (원)
CREDIT_UNIT_PRICE = 2900

# 플랜 조회 헬퍼 함수
def get_plan_by_code(plan_code):
    """DB에서 플랜 코드로 플랜 조회"""
    plan = SubscriptionPlan.query.filter_by(plan_code=plan_code).first()
    if not plan:
        return None
    
    # 기존 PLANS 딕셔너리 형식과 호환되도록 변환
    return {
        'name': plan.plan_name,
        'amount': plan.amount,
        'credits': plan.credits,  # DB의 credits 필드
        'post_count': plan.credits,  # 하위 호환성을 위해 post_count도 유지
        'features': plan.features if plan.features else []
    }

def get_active_plans():
    """활성화된 플랜 목록 조회"""
    plans = SubscriptionPlan.query.filter_by(is_active=True).order_by(SubscriptionPlan.display_order).all()
    return [plan.to_dict() for plan in plans]

def get_portone_headers():
    """포트원 API 호출용 인증 헤더 생성"""
    if not PORTONE_API_SECRET:
        logger.error("PORTONE_API_SECRET이 설정되지 않았습니다.")
        raise ValueError("PORTONE_API_SECRET이 설정되지 않았습니다.")
    
    return {
        'Authorization': f'PortOne {PORTONE_API_SECRET}',
        'Content-Type': 'application/json'
    }

@payments_bp.route('/subscribe', methods=['POST'])
@login_required
def initiate_subscription():
    """정기결제 구독 시작"""
    try:
        data = request.get_json()
        logger.info(f"구독 시작 요청 데이터: {data}")
        
        plan_code = data.get('plan_code')
        logger.info(f"요청된 플랜 코드: {plan_code}")
        
        # DB에서 플랜 조회
        plan_info = get_plan_by_code(plan_code)
        if not plan_code or not plan_info:
            logger.error(f"유효하지 않은 플랜 코드: {plan_code}")
            return jsonify({
                'success': False,
                'error': '유효하지 않은 플랜입니다.'
            }), 400
        
        logger.info(f"선택된 플랜 정보: {plan_info}")
        
        # 빌링키 발급용 고유 ID 생성
        billing_key_request_id = f'billing_{current_user.id}_{uuid.uuid4().hex[:8]}'
        logger.info(f"생성된 빌링키 요청 ID: {billing_key_request_id}")
        
        response_data = {
            'success': True,
            'billing_key_request_id': billing_key_request_id,
            'plan_info': plan_info,
            'store_id': PORTONE_STORE_ID,
            'channel_key': PORTONE_BILLING_CHANNEL_KEY
        }
        
        logger.info(f"구독 시작 응답 데이터: {response_data}")
        logger.info(f"구독 시작 요청 - 사용자: {current_user.id}, 플랜: {plan_code}")
        return jsonify(response_data)
        
    except Exception as e:
        logger.error(f"구독 시작 오류: {str(e)}")
        return jsonify({
            'success': False,
            'error': '구독 시작 중 오류가 발생했습니다.'
        }), 500

@payments_bp.route('/billing-key/direct', methods=['POST'])
@login_required
def billing_key_direct():
    """실제 빌링키로 직접 빌링 프로파일 생성"""
    try:
        data = request.get_json()
        billing_key = data.get('billing_key')
        billing_key_request_id = data.get('billing_key_request_id')
        
        logger.info(f"직접 빌링키 처리 요청: {billing_key}, 요청ID: {billing_key_request_id}")
        
        if not billing_key:
            return jsonify({
                'success': False,
                'error': '빌링키가 누락되었습니다.'
            }), 400
        
        # 이미 존재하는 빌링 프로파일이 있는지 확인
        existing_profile = BillingProfile.query.filter_by(
            user_id=current_user.id,
            billing_key=billing_key
        ).first()
        
        if existing_profile:
            logger.info(f"기존 빌링 프로파일 사용: {existing_profile.id}")
            return jsonify({
                'success': True,
                'billing_profile': existing_profile.to_dict()
            })
        
        # 새로운 빌링 프로파일 생성
        billing_profile = BillingProfile(
            user_id=current_user.id,
            provider='tosspayments',
            channel_key=PORTONE_BILLING_CHANNEL_KEY,
            mid=PORTONE_TOSSPAYMENTS_MID,
            customer_id=f"user_{current_user.id}",
            billing_key=billing_key,
            status='active'
        )
        
        db.session.add(billing_profile)
        db.session.commit()
        
        logger.info(f"새 빌링 프로파일 생성 완료: {billing_profile.id}")
        
        return jsonify({
            'success': True,
            'billing_profile': billing_profile.to_dict()
        })
        
    except Exception as e:
        logger.error(f"직접 빌링키 처리 오류: {e}")
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': f'빌링키 처리 중 오류가 발생했습니다: {str(e)}'
        }), 500

@payments_bp.route('/billing-key/callback', methods=['POST'])
@login_required
def billing_key_callback():
    """빌링키 발급 완료 콜백"""
    try:
        data = request.get_json()
        logger.info(f"빌링키 콜백 요청 데이터: {data}")
        
        billing_key_request_id = data.get('billing_key_request_id')
        
        if not billing_key_request_id:
            logger.error("빌링키 요청 ID가 없습니다.")
            return jsonify({
                'success': False,
                'error': '빌링키 요청 ID가 없습니다.'
            }), 400
        
        logger.info(f"빌링키 조회 시작: {billing_key_request_id}")
        
        # 포트원 API로 빌링키 조회
        url = f'https://api.portone.io/billing-keys/{billing_key_request_id}'
        headers = get_portone_headers()
        
        logger.info(f"포트원 API 요청 URL: {url}")
        logger.info(f"포트원 API 헤더: {headers}")
        
        response = requests.get(url, headers=headers)
        
        logger.info(f"포트원 API 응답 상태: {response.status_code}")
        logger.info(f"포트원 API 응답 내용: {response.text}")
        
        if response.status_code != 200:
            logger.error(f"빌링키 조회 실패: {response.status_code}, {response.text}")
            
            # 404 오류의 경우 특별 처리 (빌링키가 아직 준비되지 않음)
            if response.status_code == 404:
                return jsonify({
                    'success': False,
                    'error': f'빌링키 조회에 실패했습니다. (상태코드: {response.status_code})',
                    'retry_possible': True,
                    'error_type': 'BILLING_KEY_NOT_FOUND'
                }), 400
            else:
                return jsonify({
                    'success': False,
                    'error': f'빌링키 조회에 실패했습니다. (상태코드: {response.status_code})',
                    'retry_possible': False
                }), 400
        
        billing_data = response.json()
        logger.info(f"빌링키 데이터: {billing_data}")
        
        if billing_data.get('status') != 'ISSUED':
            logger.error(f"빌링키 발급 미완료 상태: {billing_data.get('status')}")
            return jsonify({
                'success': False,
                'error': f'빌링키 발급이 완료되지 않았습니다. (상태: {billing_data.get("status")})'
            }), 400
        
        # 빌링 프로파일 생성
        billing_profile = BillingProfile(
            user_id=current_user.id,
            provider='tosspayments',
            channel_key=PORTONE_BILLING_CHANNEL_KEY,
            mid=(billing_data.get('merchant_id') or PORTONE_TOSSPAYMENTS_MID),
            customer_id=str(current_user.id),
            billing_key=billing_data.get('billing_key'),
            status='active'
        )
        
        db.session.add(billing_profile)
        db.session.commit()
        
        logger.info(f"빌링키 발급 완료 - 사용자: {current_user.id}, 빌링키: {billing_data.get('billing_key')}")
        
        return jsonify({
            'success': True,
            'billing_profile_id': billing_profile.id,
            'message': '결제 수단이 등록되었습니다.'
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"빌링키 콜백 오류: {str(e)}")
        return jsonify({
            'success': False,
            'error': '빌링키 처리 중 오류가 발생했습니다.'
        }), 500

@payments_bp.route('/subscription/create', methods=['POST'])
@login_required
def create_subscription():
    """구독 생성 및 첫 결제 처리"""
    try:
        data = request.get_json()
        logger.info(f"구독 생성 요청 데이터: {data}")
        
        billing_profile_id = data.get('billing_profile_id')
        plan_code = data.get('plan_code')
        
        logger.info(f"구독 생성 파라미터 - 빌링 프로파일 ID: {billing_profile_id}, 플랜: {plan_code}")
        
        if not billing_profile_id or not plan_code:
            logger.error(f"필수 정보 누락 - billing_profile_id: {billing_profile_id}, plan_code: {plan_code}")
            return jsonify({
                'success': False,
                'error': '필수 정보가 누락되었습니다.'
            }), 400
        
        # DB에서 플랜 조회
        plan_info = get_plan_by_code(plan_code)
        if not plan_info:
            logger.error(f"유효하지 않은 플랜 코드: {plan_code}")
            return jsonify({
                'success': False,
                'error': '유효하지 않은 플랜입니다.'
            }), 400
        
        # 빌링 프로파일 조회
        billing_profile = BillingProfile.query.filter_by(
            id=billing_profile_id,
            user_id=current_user.id,
            status='active'
        ).first()
        
        if not billing_profile:
            return jsonify({
                'success': False,
                'error': '유효하지 않은 결제 수단입니다.'
            }), 400
        
        payment_id = f'payment_{uuid.uuid4().hex}'
        
        # 포트원 API로 빌링키 결제 요청 (올바른 엔드포인트 사용)
        url = f'https://api.portone.io/payments/{payment_id}/billing-key'
        headers = get_portone_headers()
        
        payment_data = {
            'billingKey': billing_profile.billing_key,
            'orderName': f"{plan_info['name']} (월간 구독)",
            'amount': {
                'total': plan_info['amount']
            },
            'currency': 'KRW'
        }
        
        logger.info(f"빌링키 결제 요청 URL: {url}")
        logger.info(f"빌링키 결제 요청 데이터: {payment_data}")
        
        response = requests.post(url, json=payment_data, headers=headers)
        
        logger.info(f"빌링키 결제 응답 상태: {response.status_code}")
        logger.info(f"빌링키 결제 응답 데이터: {response.text}")
        
        if response.status_code != 200:
            logger.error(f"결제 요청 실패: {response.status_code}, {response.text}")
            
            # 응답 파싱 시도하여 상세 오류 정보 추출
            try:
                error_data = response.json()
                pg_message = error_data.get('pgMessage', '')
                pg_code = error_data.get('pgCode', '')
                error_type = error_data.get('type', '')
                
                error_msg = '결제 처리에 실패했습니다.'
                if pg_message:
                    error_msg = f"{pg_message}"
                
                logger.error(f"[결제 실패] pgCode: {pg_code}, pgMessage: {pg_message}, type: {error_type}")
                
                return jsonify({
                    'success': False,
                    'error': error_msg,
                    'pg_code': pg_code,
                    'pg_message': pg_message,
                    'error_type': error_type
                }), 400
            except:
                return jsonify({
                    'success': False,
                    'error': '결제 처리에 실패했습니다.'
                }), 400
        
        payment_result = response.json()
        logger.info(f"파싱된 결제 응답: {payment_result}")
        
        # 포트원 빌링키 결제 응답 구조 확인
        payment_info = payment_result.get('payment', {})
        if not payment_info.get('paidAt'):
            failure_info = payment_result.get('failure', {})
            reason = failure_info.get('reason', '알 수 없는 오류')
            pg_message = failure_info.get('pgMessage', '')
            pg_code = failure_info.get('pgCode', '')
            
            error_msg = f"결제가 실패했습니다: {reason}"
            if pg_message:
                error_msg = f"{pg_message}"
            
            logger.error(f"[결제 미완료] reason: {reason}, pgCode: {pg_code}, pgMessage: {pg_message}")
            
            return jsonify({
                'success': False,
                'error': error_msg,
                'pg_code': pg_code,
                'pg_message': pg_message,
                'reason': reason
            }), 400
        
        # 구독 생성
        subscription = Subscription(
            user_id=current_user.id,
            billing_profile_id=billing_profile.id,
            plan_code=plan_code,
            plan_name=plan_info['name'],
            amount=plan_info['amount'],
            currency='KRW',
            payment_id=payment_id,
            order_name=payment_data['orderName'],
            status='active',
            next_billing_at=db.session.execute(db.text('SELECT NOW()')).scalar() + timedelta(days=30)  # 30일 후 다음 결제
        )
        
        logger.info(f"구독 생성 중 - 결제 정보: pgTxId={payment_info.get('pgTxId')}, paidAt={payment_info.get('paidAt')}")
        
        db.session.add(subscription)
        db.session.commit()
        
        logger.info(f"구독 생성 완료 - 사용자: {current_user.id}, 플랜: {plan_code}, 결제ID: {payment_id}")
        
        # 구독 시작 시 월 크레딧 지급 (프로모션 배수 적용)
        try:
            from app.utils.promotions import get_credit_multiplier, get_credit_period_multiplier, mark_initial_bonus_used
            
            # 프로모션 배수 체크 (1 또는 2)
            multiplier = get_credit_multiplier(user_id=current_user.id, is_initial=True)
            period_multiplier = get_credit_period_multiplier(user_id=current_user.id, is_initial=True)
            base_credits = float(plan_info.get('credits') or 0)
            actual_amount = base_credits * multiplier
            days_valid = 30 * period_multiplier
            
            granted = add_credit_bucket(
                user_id=current_user.id,
                amount=actual_amount,
                source='subscription',
                reference_id=str(subscription.id),
                days_valid=days_valid,
                transaction_reason='subscription_grant',
                transaction_details={
                    'plan_code': plan_code,
                    'payment_id': payment_id,
                    'base_credits': base_credits,
                    'multiplier': multiplier,
                    'period_multiplier': period_multiplier
                }
            )
            
            # 프로모션 배수가 적용되었으면 마킹 (크레딧 수량 2배 또는 기간 2배 중 하나라도 적용되면)
            if multiplier == 2 or period_multiplier == 2:
                mark_initial_bonus_used(current_user.id)
                if multiplier == 2 and period_multiplier == 2:
                    logger.info(f"프로모션 첫 결제 2배 + 기간 2배 적용: user={current_user.id}, credits={actual_amount}, days={days_valid}")
                elif multiplier == 2:
                    logger.info(f"프로모션 첫 결제 2배 적용: user={current_user.id}, credits={actual_amount}")
                else:
                    logger.info(f"프로모션 첫 결제 크레딧 기간 2배 적용: user={current_user.id}, days={days_valid}")
            
            db.session.commit()
            
            message = '구독이 성공적으로 시작되었습니다!'
            if multiplier == 2 and period_multiplier == 2:
                message = '구독이 성공적으로 시작되었습니다! 프로모션 혜택으로 크레딧이 2배 지급되고 유효기간도 2배(60일)로 연장되었습니다!'
            elif multiplier == 2:
                message = '구독이 성공적으로 시작되었습니다! 프로모션 혜택으로 크레딧이 2배 지급되었습니다!'
            elif period_multiplier == 2:
                message = '구독이 성공적으로 시작되었습니다! 프로모션 혜택으로 크레딧 유효기간이 2배(60일)로 연장되었습니다!'
            
            return jsonify({
                'success': True,
                'subscription_id': subscription.id,
                'payment_id': payment_id,
                'message': message,
                'granted_credits': actual_amount,
                'base_credits': base_credits,
                'multiplier': multiplier,
                'period_multiplier': period_multiplier,
                'days_valid': days_valid
            })
            
        except Exception as grant_err:
            logger.error(f"구독 크레딧 지급 실패: {grant_err}")
            db.session.rollback()
            return jsonify({
                'success': False,
                'error': '크레딧 지급 중 오류가 발생했습니다.'
            }), 500
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"구독 생성 오류: {str(e)}")
        return jsonify({
            'success': False,
            'error': '구독 생성 중 오류가 발생했습니다.'
        }), 500

@payments_bp.route('/subscription/cancel/<int:subscription_id>', methods=['POST'])
@login_required
def cancel_subscription(subscription_id):
    """구독 취소"""
    try:
        subscription = Subscription.query.filter_by(
            id=subscription_id,
            user_id=current_user.id
        ).first()
        
        if not subscription:
            return jsonify({
                'success': False,
                'error': '구독을 찾을 수 없습니다.'
            }), 404
        
        if subscription.status != 'active':
            return jsonify({
                'success': False,
                'error': '이미 취소된 구독입니다.'
            }), 400
        
        # 구독 상태 변경
        subscription.status = 'cancelled'
        subscription.updated_at = db.session.execute(db.text('SELECT NOW()')).scalar()
        
        db.session.commit()
        
        logger.info(f"구독 취소 완료 - 사용자: {current_user.id}, 구독ID: {subscription_id}")
        
        return jsonify({
            'success': True,
            'message': '구독이 취소되었습니다.'
        })
    except Exception as e:
        db.session.rollback()
        logger.error(f"구독 취소 오류: {str(e)}")
        return jsonify({
            'success': False,
            'error': '구독 취소 중 오류가 발생했습니다.'
        }), 500
@payments_bp.route('/subscription/reactivate/<int:subscription_id>', methods=['POST'])
@login_required
def reactivate_subscription(subscription_id):
    """만료일 전(= next_billing_at >= now)에는 재구독(재활성화) 가능"""
    try:
        subscription = Subscription.query.filter_by(
            id=subscription_id,
            user_id=current_user.id
        ).first()

        if not subscription:
            return jsonify({'success': False, 'error': '구독을 찾을 수 없습니다.'}), 404

        # 만료일 확인: 만료 전이면 재활성화 허용
        now = db.session.execute(db.text('SELECT NOW()')).scalar()
        if not subscription.next_billing_at or subscription.next_billing_at < now:
            return jsonify({'success': False, 'error': '이미 만료된 구독입니다. 새로 구독을 시작해 주세요.'}), 400

        # 상태만 active로 복구
        if subscription.status != 'active':
            subscription.status = 'active'
            subscription.updated_at = db.session.execute(db.text('SELECT NOW()')).scalar()
            db.session.commit()

        return jsonify({'success': True, 'message': '구독이 재활성화되었습니다.'})
    except Exception as e:
        db.session.rollback()
        logger.error(f"구독 재활성화 오류: {e}")
        return jsonify({'success': False, 'error': '구독 재활성화 중 오류가 발생했습니다.'}), 500

@payments_bp.route('/subscriptions')
@login_required
def my_subscriptions():
    """내 구독 목록 조회"""
    try:
        subscriptions = Subscription.query.filter_by(
            user_id=current_user.id
        ).order_by(Subscription.created_at.desc()).all()
        
        subscription_list = []
        for sub in subscriptions:
            sub_data = sub.to_dict()
            # DB에서 플랜 정보 조회
            plan_info = get_plan_by_code(sub.plan_code)
            sub_data['plan_info'] = plan_info if plan_info else {}
            subscription_list.append(sub_data)
        
        return jsonify({
            'success': True,
            'subscriptions': subscription_list
        })
        
    except Exception as e:
        logger.error(f"구독 목록 조회 오류: {str(e)}")
        return jsonify({
            'success': False,
            'error': '구독 목록 조회 중 오류가 발생했습니다.'
        }), 500

@payments_bp.route('/webhook', methods=['POST'])
def webhook():
    """포트원 웹훅 처리"""
    try:
        data = request.get_json()
        
        # 웹훅 시그니처 검증 (실제 운영환경에서는 필수)
        # webhook_signature = request.headers.get('portone-signature')
        
        event_type = data.get('type')
        payment_data = data.get('data', {})
        
        logger.info(f"웹훅 수신: {event_type}, 결제ID: {payment_data.get('paymentId')}")
        
        if event_type == 'Transaction.Paid':
            # 결제 완료 처리
            payment_id = payment_data.get('paymentId')
            
            # 구독 정보 업데이트
            subscription = Subscription.query.filter_by(payment_id=payment_id).first()
            if subscription:
                subscription.status = 'active'
                subscription.updated_at = db.session.execute(db.text('SELECT NOW()')).scalar()
                db.session.commit()
                try:
                    # 갱신 결제(renew_ 접두사)에서만 월 크레딧 지급 (초기 결제는 create_subscription에서 처리)
                    # 웹훅은 백업 역할: subscription_scheduler.py가 놓친 경우만 처리
                    if payment_id and str(payment_id).startswith('renew_'):
                        # 중복 지급 방지: 이미 크레딧이 지급되었는지 체크
                        existing_bucket = CreditBucket.query.filter_by(
                            user_id=subscription.user_id,
                            reference_id=payment_id
                        ).first()
                        
                        if existing_bucket:
                            logger.info(f"[webhook] 크레딧 이미 지급됨 (스케줄러 처리): payment_id={payment_id}")
                        else:
                            plan_code = subscription.plan_code
                            # DB에서 플랜 정보 조회
                            plan_info = get_plan_by_code(plan_code)
                            
                            if plan_info:
                                from app.utils.promotions import get_credit_multiplier, increment_monthly_bonus_count
                                
                                # 프로모션 배수 체크 (1 또는 2)
                                multiplier = get_credit_multiplier(user_id=subscription.user_id, is_initial=False)
                                base_credits = float(plan_info.get('credits') or 0)
                                actual_amount = base_credits * multiplier
                                
                                add_credit_bucket(
                                    user_id=subscription.user_id,
                                    amount=actual_amount,
                                    source='subscription_renewal',
                                    reference_id=payment_id,
                                    days_valid=30,
                                    transaction_reason='subscription_renewal_grant',
                                    transaction_details={
                                        'plan_code': plan_code,
                                        'base_credits': base_credits,
                                        'multiplier': multiplier
                                    }
                                )
                                
                                # 프로모션 배수가 적용되었으면 카운트 증가
                                if multiplier == 2:
                                    increment_monthly_bonus_count(subscription.user_id)
                                    logger.info(f"[webhook] 프로모션 월간 2배 적용: user={subscription.user_id}, credits={actual_amount}")
                                
                                db.session.commit()
                                logger.info(f"[webhook] 크레딧 지급 완료: user={subscription.user_id}, amount={actual_amount}")
                            else:
                                logger.warning(f"[webhook] 플랜 정보 없음: plan_code={plan_code}")
                except Exception as _e:
                    logger.error(f"웹훅 크레딧 지급 실패(무시): {_e}")
                    db.session.rollback()
                
        elif event_type == 'Transaction.Failed':
            # 결제 실패 처리
            payment_id = payment_data.get('paymentId')
            
            subscription = Subscription.query.filter_by(payment_id=payment_id).first()
            if subscription:
                subscription.status = 'payment_failed'
                subscription.updated_at = db.session.execute(db.text('SELECT NOW()')).scalar()
                db.session.commit()
        
        return jsonify({'success': True}), 200
        
    except Exception as e:
        logger.error(f"웹훅 처리 오류: {str(e)}")
        return jsonify({'success': False}), 500

@payments_bp.route('/plans')
def get_plans():
    """플랜 정보 조회 API"""
    plans = get_active_plans()
    return jsonify({
        'success': True,
        'plans': plans
    })


@payments_bp.route('/credits/purchase/prepare', methods=['POST'])
@login_required
def prepare_credit_purchase():
    """크레딧 구매 준비 - 결제 ID 생성"""
    try:
        data = request.get_json() or {}
        quantity = int(data.get('quantity') or 0)
        if quantity <= 0:
            return jsonify({'success': False, 'error': '구매 수량은 1 이상이어야 합니다.'}), 400

        # 결제 ID 생성
        total_amount = int(quantity * CREDIT_UNIT_PRICE)
        payment_id = f'credit_{uuid.uuid4().hex}'
        
        return jsonify({
            'success': True,
            'payment_id': payment_id,
            'quantity': quantity,
            'unit_price': CREDIT_UNIT_PRICE,
            'total_amount': total_amount,
            'order_name': f'크레딧 {quantity}개 구매'
        })

    except Exception as e:
        logger.error(f"크레딧 구매 준비 오류: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@payments_bp.route('/credits/purchase/confirm', methods=['POST'])
@login_required
def confirm_credit_purchase():
    """크레딧 구매 확정 - 포트원 결제 검증 후 크레딧 지급"""
    try:
        data = request.get_json() or {}
        payment_id = data.get('payment_id')
        quantity = int(data.get('quantity') or 0)
        
        if not payment_id or quantity <= 0:
            return jsonify({'success': False, 'error': '잘못된 요청입니다.'}), 400

        # 포트원 결제 상태 확인
        headers = get_portone_headers()
        verify_url = f'https://api.portone.io/payments/{payment_id}'
        
        logger.info(f"크레딧 구매 검증 요청: {payment_id}")
        response = requests.get(verify_url, headers=headers)
        logger.info(f"크레딧 구매 검증 응답: {response.status_code} {response.text}")

        if response.status_code != 200:
            return jsonify({'success': False, 'error': '결제 검증에 실패했습니다.'}), 400

        result = response.json()
        payment_status = result.get('status')
        paid_amount = result.get('amount', {}).get('paid', 0)
        
        expected_amount = quantity * CREDIT_UNIT_PRICE
        
        if payment_status != 'PAID' or paid_amount != expected_amount:
            logger.error(f"결제 상태 불일치: status={payment_status}, paid={paid_amount}, expected={expected_amount}")
            return jsonify({'success': False, 'error': '결제가 완료되지 않았습니다.'}), 400

        # 결제 성공 → 크레딧 버킷 지급 (만료 30일)
        new_balance = add_credit_bucket(
            user_id=current_user.id,
            amount=float(quantity),
            source='purchase',
            reference_id=payment_id,
            days_valid=30,
            transaction_reason='purchase_grant',
            transaction_details={'unit_price': CREDIT_UNIT_PRICE, 'quantity': quantity}
        )

        db.session.commit()

        return jsonify({
            'success': True,
            'message': f'크레딧 {quantity}개가 지급되었습니다. (만료 30일)',
            'payment_id': payment_id,
            'quantity': quantity,
            'unit_price': CREDIT_UNIT_PRICE,
            'total_amount': expected_amount,
            'balance': new_balance,
        })

    except Exception as e:
        db.session.rollback()
        logger.error(f"크레딧 구매 확정 오류: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@payments_bp.route('/credits/purchase/success')
@login_required
def credit_purchase_success():
    """크레딧 구매 성공 페이지 (포트원 리디렉션)"""
    payment_id = request.args.get('payment_id')
    quantity = int(request.args.get('quantity', 0))
    
    if not payment_id or quantity <= 0:
        flash('잘못된 접근입니다.', 'error')
        return redirect(url_for('main.pricing'))
    
    # 자동으로 결제 확정 처리
    try:
        # 포트원 결제 상태 확인
        headers = get_portone_headers()
        verify_url = f'https://api.portone.io/payments/{payment_id}'
        
        logger.info(f"크레딧 구매 성공 페이지 - 결제 검증: {payment_id}")
        response = requests.get(verify_url, headers=headers)
        logger.info(f"크레딧 구매 성공 페이지 - 검증 응답: {response.status_code}")

        if response.status_code == 200:
            result = response.json()
            payment_status = result.get('status')
            paid_amount = result.get('amount', {}).get('paid', 0)
            expected_amount = quantity * CREDIT_UNIT_PRICE
            
            if payment_status == 'PAID' and paid_amount == expected_amount:
                # 결제 성공 → 크레딧 지급
                new_balance = add_credit_bucket(
                    user_id=current_user.id,
                    amount=float(quantity),
                    source='purchase',
                    reference_id=payment_id,
                    days_valid=30,
                    transaction_reason='purchase_grant',
                    transaction_details={'unit_price': CREDIT_UNIT_PRICE, 'quantity': quantity}
                )
                db.session.commit()
                
                return render_template('payments/credit_purchase_success.html',
                                     payment_id=payment_id,
                                     quantity=quantity,
                                     total_amount=expected_amount,
                                     balance=new_balance)
            else:
                logger.error(f"크레딧 구매 - 결제 상태 불일치: status={payment_status}, paid={paid_amount}")
                flash('결제 처리 중 오류가 발생했습니다.', 'error')
        else:
            logger.error(f"크레딧 구매 - 결제 검증 실패: {response.status_code}")
            flash('결제 검증에 실패했습니다.', 'error')
            
    except Exception as e:
        logger.error(f"크레딧 구매 성공 페이지 오류: {e}")
        flash('결제 처리 중 오류가 발생했습니다.', 'error')
        db.session.rollback()
    
    return redirect(url_for('main.pricing'))

@payments_bp.route('/upgrade', methods=['POST'])
@login_required
def upgrade_subscription():
    """구독 플랜 업그레이드"""
    try:
        data = request.get_json()
        logger.info(f"플랜 업그레이드 요청 데이터: {data}")
        
        new_plan_code = data.get('plan_code')
        
        # DB에서 플랜 조회
        new_plan_info = get_plan_by_code(new_plan_code)
        if not new_plan_code or not new_plan_info:
            logger.error(f"유효하지 않은 플랜 코드: {new_plan_code}")
            return jsonify({
                'success': False,
                'error': '유효하지 않은 플랜입니다.'
            }), 400
        
        # 현재 활성 구독 확인
        current_subscription = Subscription.query.filter_by(
            user_id=current_user.id, 
            status='active'
        ).first()
        
        if not current_subscription:
            logger.error(f"활성 구독이 없습니다 - 사용자: {current_user.id}")
            return jsonify({
                'success': False,
                'error': '현재 활성 구독이 없습니다.'
            }), 400
        
        # 플랜 레벨 확인 (DB 기반 동적 계산)
        # 규칙: 프리미엄 플랜이 원고만 플랜보다 무조건 상위
        # 같은 타입 내에서는 크레딧 수가 많을수록 상위
        def get_plan_level(plan_code):
            """플랜 코드로부터 레벨 계산"""
            plan = SubscriptionPlan.query.filter_by(plan_code=plan_code).first()
            if not plan:
                return 0
            
            # 타입별 기본 레벨: text_only=0, premium=1000
            type_base = 1000 if plan.plan_type == 'premium' else 0
            # 크레딧 수를 레벨에 추가
            return type_base + plan.credits
        
        current_level = get_plan_level(current_subscription.plan_code)
        new_level = get_plan_level(new_plan_code)
        
        if new_level <= current_level:
            logger.error(f"다운그레이드는 지원하지 않습니다 - 현재: {current_subscription.plan_code}, 요청: {new_plan_code}")
            return jsonify({
                'success': False,
                'error': '더 낮은 플랜으로는 변경할 수 없습니다. 업그레이드만 가능합니다.'
            }), 400
        
        # 현재 구독의 빌링 프로파일 사용
        billing_profile = current_subscription.billing_profile
        if not billing_profile or billing_profile.status != 'active':
            logger.error(f"유효하지 않은 빌링 프로파일 - 구독: {current_subscription.id}")
            return jsonify({
                'success': False,
                'error': '결제 수단을 확인할 수 없습니다.'
            }), 400
        
        # 즉시 차액 결제 처리
        price_difference = new_plan_info['amount'] - current_subscription.amount
        payment_id = f'upgrade_{uuid.uuid4().hex}'
        
        if price_difference > 0:
            # 차액이 있는 경우 즉시 결제
            url = f'https://api.portone.io/payments/{payment_id}/billing-key'
            headers = get_portone_headers()
            
            payment_data = {
                'billingKey': billing_profile.billing_key,
                'orderName': f"{new_plan_info['name']} 업그레이드 차액",
                'amount': {
                    'total': price_difference
                },
                'currency': 'KRW'
            }
            
            logger.info(f"업그레이드 차액 결제 요청 - 금액: {price_difference}원")
            logger.info(f"차액 결제 요청 데이터: {payment_data}")
            
            response = requests.post(url, json=payment_data, headers=headers)
            
            logger.info(f"차액 결제 응답 상태: {response.status_code}")
            logger.info(f"차액 결제 응답 데이터: {response.text}")
            
            if response.status_code != 200:
                logger.error(f"차액 결제 요청 실패: {response.status_code}, {response.text}")
                return jsonify({
                    'success': False,
                    'error': '업그레이드 결제 처리에 실패했습니다.'
                }), 400
            
            payment_result = response.json()
            logger.info(f"파싱된 차액 결제 응답: {payment_result}")
            
            payment_info = payment_result.get('payment', {})
            if not payment_info.get('paidAt'):
                return jsonify({
                    'success': False,
                    'error': f"업그레이드 결제가 실패했습니다: {payment_result.get('failure', {}).get('reason', '알 수 없는 오류')}"
                }), 400
            else:
                # 결제 성공 시: 크레딧 차액 지급 (새 플랜 크레딧 - 기존 플랜 크레딧) + 프로모션 배수 적용
                try:
                    from app.utils.promotions import get_credit_multiplier, increment_monthly_bonus_count
                    
                    # DB에서 기존 플랜 정보 조회
                    old_plan_info = get_plan_by_code(current_subscription.plan_code)
                    if not old_plan_info:
                        old_plan_info = {'credits': 0}
                    
                    # 크레딧 차액 계산 (DB의 credits 필드 사용)
                    extra_credits = int(new_plan_info.get('credits', 0)) - int(old_plan_info.get('credits', 0))
                    
                    if extra_credits > 0:
                        # 프로모션 배수 체크 (업그레이드는 월간 배수로 간주)
                        multiplier = get_credit_multiplier(user_id=current_user.id, is_initial=False)
                        actual_extra = float(extra_credits) * multiplier
                        
                        # 남은 기간만큼만 유효하도록 만료일을 next_billing_at 기준으로 계산
                        days_valid = 30
                        try:
                            if current_subscription.next_billing_at:
                                remaining_seconds = (current_subscription.next_billing_at - db.session.execute(db.text('SELECT NOW()')).scalar()).total_seconds()
                                days_valid = max(1, int(math.ceil(remaining_seconds / 86400.0)))
                        except Exception:
                            days_valid = 30
                        
                        add_credit_bucket(
                            user_id=current_user.id,
                            amount=actual_extra,
                            source='subscription_upgrade',
                            reference_id=str(current_subscription.id),
                            days_valid=days_valid,
                            transaction_reason='subscription_upgrade_grant',
                            transaction_details={
                                'from_plan': current_subscription.plan_code,
                                'to_plan': new_plan_code,
                                'price_difference': price_difference,
                                'payment_id': payment_id,
                                'days_valid': days_valid,
                                'base_credits': extra_credits,
                                'multiplier': multiplier
                            }
                        )
                        
                        # 프로모션 배수가 적용되었으면 카운트 증가
                        if multiplier == 2:
                            increment_monthly_bonus_count(current_user.id)
                            logger.info(f"업그레이드 프로모션 2배 적용: user={current_user.id}, credits={actual_extra}")
                        
                        logger.info(f"업그레이드 차액 크레딧 지급: +{actual_extra} (유효 {days_valid}일)")
                except Exception as grant_err:
                    logger.error(f"업그레이드 크레딧 차액 지급 실패(무시): {grant_err}")
        
        # 기존 구독 업데이트
        current_subscription.plan_code = new_plan_code
        current_subscription.plan_name = new_plan_info['name']
        current_subscription.amount = new_plan_info['amount']
        current_subscription.order_name = f"{new_plan_info['name']} (월간 구독)"
        current_subscription.updated_at = db.session.execute(db.text('SELECT NOW()')).scalar()
        
        db.session.commit()
        
        logger.info(f"플랜 업그레이드 완료 - 사용자: {current_user.id}, 새 플랜: {new_plan_code}")
        
        return jsonify({
            'success': True,
            'message': '플랜이 성공적으로 업그레이드되었습니다.',
            'new_plan': {
                'code': new_plan_code,
                'name': new_plan_info['name'],
                'amount': new_plan_info['amount']
            },
            'price_difference': price_difference if price_difference > 0 else 0
        })
        
    except Exception as e:
        logger.error(f"플랜 업그레이드 오류: {str(e)}")
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': '플랜 업그레이드 중 오류가 발생했습니다.'
        }), 500

@payments_bp.route('/billing-key/success')
def billing_key_success():
    """빌링키 발급 성공 페이지"""
    return render_template('payments/billing_key_success.html')

@payments_bp.route('/billing-key/fail')
def billing_key_fail():
    """빌링키 발급 실패 페이지"""
    error_msg = request.args.get('message', '빌링키 발급에 실패했습니다.')
    return render_template('payments/billing_key_fail.html', error_message=error_msg)

@payments_bp.route('/subscription/success')
def subscription_success():
    """구독 성공 페이지"""
    return render_template('payments/subscription_success.html')

@payments_bp.route('/subscription/fail')
def subscription_fail():
    """구독 실패 페이지"""
    error_msg = request.args.get('message', '구독 처리에 실패했습니다.')
    return render_template('payments/subscription_fail.html', error_message=error_msg)