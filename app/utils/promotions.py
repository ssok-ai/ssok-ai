"""
프로모션 관련 유틸리티 함수
"""
from datetime import datetime, timedelta
from typing import Optional, Tuple, Dict
import logging
from sqlalchemy import func

from app import db
from app.models import Promotion, UserPromotion, User
from app.utils.credits import add_credit_bucket

logger = logging.getLogger(__name__)


def get_active_promotion(code: str) -> Optional[Promotion]:
    """
    코드로 유효한 프로모션 조회
    
    Args:
        code: 프로모션 코드
        
    Returns:
        유효한 Promotion 객체 또는 None
    """
    promo = Promotion.query.filter_by(code=code).first()
    if not promo:
        return None
    
    if not promo.is_valid():
        return None
    
    return promo


def apply_promotion_to_user(user_id: int, promotion_id: int, code: str) -> Tuple[bool, str, Dict]:
    """
    사용자에게 프로모션 할당 및 즉시 혜택 지급
    
    Args:
        user_id: 사용자 ID
        promotion_id: 프로모션 ID
        code: 프로모션 코드
        
    Returns:
        (성공 여부, 메시지, 혜택 상세)
    """
    try:
        # 이미 프로모션이 적용되어 있는지 확인
        existing = UserPromotion.query.filter_by(user_id=user_id, status='active').first()
        if existing:
            return False, '이미 다른 프로모션이 적용되어 있습니다.', {}
        
        # 프로모션 조회
        promo = Promotion.query.get(promotion_id)
        if not promo or not promo.is_valid():
            return False, '유효하지 않은 프로모션입니다.', {}
        
        # 사용자 조회
        user = User.query.get(user_id)
        if not user:
            return False, '사용자를 찾을 수 없습니다.', {}
        
        # UserPromotion 레코드 생성
        # assigned_at은 MySQL 서버 시간 사용
        user_promo = UserPromotion(
            user_id=user_id,
            promotion_id=promotion_id,
            code=code,
            status='active',
            assigned_at=db.session.execute(db.text('SELECT NOW()')).scalar()
        )
        db.session.add(user_promo)
        db.session.flush()
        
        benefits = {}
        
        # 즉시 혜택 1: 크레딧 지급
        if promo.immediate_credits > 0:
            new_balance = add_credit_bucket(
                user_id=user_id,
                amount=float(promo.immediate_credits),
                source='promotion_immediate',
                reference_id=str(user_promo.id),
                days_valid=30,
                transaction_reason='promotion_immediate_grant',
                transaction_details={
                    'promotion_id': promotion_id,
                    'promotion_code': code,
                    'promotion_name': promo.name,
                    'credits': promo.immediate_credits
                }
            )
            benefits['immediate_credits'] = promo.immediate_credits
            logger.info(f"프로모션 즉시 크레딧 지급: user={user_id}, credits={promo.immediate_credits}")
        
        # 즉시 혜택 2: 무제한 이용권 부여
        if promo.immediate_unlimited_days > 0:
            # DB 서버 현재 시간 조회
            current_time = db.session.execute(db.text('SELECT NOW()')).scalar()
            unlimited_until = current_time + timedelta(days=promo.immediate_unlimited_days)
            user.unlimited_until = unlimited_until
            benefits['unlimited_days'] = promo.immediate_unlimited_days
            benefits['unlimited_until'] = unlimited_until.isoformat()
            logger.info(f"프로모션 무제한 이용권 지급: user={user_id}, days={promo.immediate_unlimited_days}")
        
        # 배수 정책 정보 추가
        if promo.double_initial_credits:
            benefits['double_initial_credits'] = True
        if promo.double_initial_period:
            benefits['double_initial_period'] = True
        if promo.double_monthly_credits:
            benefits['double_monthly_credits'] = True
            benefits['double_months'] = promo.double_months
        
        db.session.commit()
        
        message = f'프로모션 "{promo.name}"이 적용되었습니다!'
        return True, message, benefits
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"프로모션 적용 실패: user={user_id}, promo={promotion_id}, error={e}")
        return False, f'프로모션 적용 중 오류가 발생했습니다: {str(e)}', {}


def get_user_promotion(user_id: int) -> Optional[UserPromotion]:
    """
    사용자의 활성 프로모션 조회
    
    Args:
        user_id: 사용자 ID
        
    Returns:
        UserPromotion 객체 또는 None
    """
    return UserPromotion.query.filter_by(user_id=user_id, status='active').first()


def get_credit_multiplier(user_id: int, is_initial: bool = False) -> int:
    """
    크레딧 배수 계산 (1 또는 2 반환)
    
    Args:
        user_id: 사용자 ID
        is_initial: True=첫 결제, False=월간 갱신
        
    Returns:
        배수 (1 또는 2)
    """
    try:
        user_promo = get_user_promotion(user_id)
        if not user_promo or not user_promo.promotion:
            return 1
        
        promo = user_promo.promotion
        
        if is_initial:
            # 첫 결제 배수 체크
            if promo.double_initial_credits and not user_promo.initial_bonus_applied:
                logger.info(f"첫 결제 2배 적용: user={user_id}")
                return 2
        else:
            # 월간 갱신 배수 체크
            if promo.double_monthly_credits:
                if user_promo.can_apply_monthly_bonus():
                    logger.info(f"월간 2배 적용: user={user_id}, count={user_promo.monthly_bonus_applied_count}")
                    return 2
        
        return 1
        
    except Exception as e:
        logger.error(f"배수 계산 실패: user={user_id}, is_initial={is_initial}, error={e}")
        # 에러 시 항상 1 반환 (결제 흐름 방해 방지)
        return 1


def mark_initial_bonus_used(user_id: int) -> bool:
    """
    첫 결제 배수 사용 완료 마킹
    
    Args:
        user_id: 사용자 ID
        
    Returns:
        성공 여부
    """
    try:
        user_promo = get_user_promotion(user_id)
        if not user_promo:
            return False
        
        user_promo.initial_bonus_applied = True
        db.session.commit()
        logger.info(f"첫 결제 보너스 사용 마킹: user={user_id}")
        return True
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"첫 결제 보너스 마킹 실패: user={user_id}, error={e}")
        return False


def increment_monthly_bonus_count(user_id: int) -> bool:
    """
    월간 배수 사용 횟수 증가
    
    Args:
        user_id: 사용자 ID
        
    Returns:
        성공 여부
    """
    try:
        user_promo = get_user_promotion(user_id)
        if not user_promo:
            return False
        
        user_promo.monthly_bonus_applied_count += 1
        # DB 서버 현재 시간 조회
        current_time = db.session.execute(db.text('SELECT NOW()')).scalar()
        user_promo.last_billing_bonus_at = current_time
        db.session.commit()
        logger.info(f"월간 보너스 카운트 증가: user={user_id}, count={user_promo.monthly_bonus_applied_count}")
        return True
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"월간 보너스 카운트 증가 실패: user={user_id}, error={e}")
        return False


def get_credit_period_multiplier(user_id: int, is_initial: bool = False) -> int:
    """
    크레딧 기간 배수 계산 (1 또는 2 반환)
    
    Args:
        user_id: 사용자 ID
        is_initial: True=첫 결제, False=월간 갱신
        
    Returns:
        기간 배수 (1 또는 2)
    """
    try:
        user_promo = get_user_promotion(user_id)
        if not user_promo or not user_promo.promotion:
            return 1
        
        promo = user_promo.promotion
        
        if is_initial:
            # 첫 결제 크레딧 기간 배수 체크
            if promo.double_initial_period and not user_promo.initial_bonus_applied:
                logger.info(f"첫 결제 크레딧 기간 2배 적용: user={user_id}")
                return 2
        
        return 1
        
    except Exception as e:
        logger.error(f"크레딧 기간 배수 계산 실패: user={user_id}, is_initial={is_initial}, error={e}")
        # 에러 시 항상 1 반환 (결제 흐름 방해 방지)
        return 1


def has_unlimited_access(user_id: int) -> bool:
    """
    사용자가 무제한 이용권을 보유하고 있는지 확인
    
    Args:
        user_id: 사용자 ID
        
    Returns:
        무제한 이용권 유효 여부
    """
    try:
        user = User.query.get(user_id)
        if not user:
            return False
        
        return user.has_unlimited_access()
        
    except Exception as e:
        logger.error(f"무제한 이용권 확인 실패: user={user_id}, error={e}")
        return False

