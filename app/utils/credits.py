from datetime import datetime, timedelta
from typing import Optional, Dict

from app import db
from app.models import User, CreditTransaction, CreditBucket


DEFAULT_EXPIRY_DAYS = 30


def _sync_available_credits(user: User) -> float:
    """버킷 기준 가용 크레딧을 계산하고, users.credits 값을 동기화한다.

    Returns: 가용 크레딧 수(float)
    """
    now = db.session.execute(db.text('SELECT NOW()')).scalar()
    # 만료된 버킷은 잔량 0으로 간주
    active_buckets = (
        CreditBucket.query
        .filter(
            CreditBucket.user_id == user.id,
            CreditBucket.status == 'active',
        )
        .all()
    )

    available = 0.0
    for b in active_buckets:
        if b.expires_at and b.expires_at <= now:
            # 만료 처리
            b.status = 'expired'
            continue
        rem = max(0.0, float(b.amount_total or 0.0) - float(b.amount_used or 0.0))
        available += rem

    # users.credits 동기화 (DB 필드는 Integer이므로 int로 변환)
    user.credits = int(round(available))
    db.session.flush()
    return float(user.credits)  # 반환값은 float로 유지 (소수점 크레딧 지원)


def get_available_credits(user_id: int, apply_expiry: bool = True, auto_commit: bool = False) -> float:
    """가용 크레딧 반환. 필요 시 만료 반영 및 users.credits 동기화.
    
    Args:
        user_id: 사용자 ID
        apply_expiry: True면 버킷 기준으로 계산하고 user.credits 동기화, False면 user.credits 필드 값만 반환
        auto_commit: True면 동기화 후 자동으로 commit 수행 (단독 호출 시 사용)
    
    Returns:
        가용 크레딧 수(float)
    """
    user = User.query.get(user_id)
    if not user:
        return 0.0
    if apply_expiry:
        credits = _sync_available_credits(user)
        if auto_commit:
            db.session.commit()
        return credits
    return float(user.credits or 0.0)


def add_credit_bucket(
    user_id: int,
    amount: float,
    source: str,
    reference_id: Optional[str] = None,
    days_valid: int = DEFAULT_EXPIRY_DAYS,
    transaction_reason: Optional[str] = None,
    transaction_details: Optional[Dict] = None,
) -> float:
    """크레딧 버킷을 생성하고 users.credits와 트랜잭션을 기록한다.

    Returns: 업데이트된 users.credits
    """
    if amount <= 0:
        raise ValueError('amount must be positive')

    user = User.query.get(user_id)
    if not user:
        raise ValueError('User not found')

    expires_at = db.session.execute(db.text('SELECT NOW()')).scalar() + timedelta(days=days_valid)
    bucket = CreditBucket(
        user_id=user_id,
        source=source,
        reference_id=reference_id,
        amount_total=float(amount),
        amount_used=0.0,
        expires_at=expires_at,
        status='active',
    )
    db.session.add(bucket)

    # users.credits 동기화 (버킷 추가 후)
    new_balance = _sync_available_credits(user)

    # 거래 기록
    tx = CreditTransaction(
        user_id=user_id,
        amount=float(amount),
        reason=transaction_reason or (source + '_grant'),
        details=transaction_details or {'source': source, 'reference_id': reference_id, 'expires_at': expires_at.isoformat()},
    )
    db.session.add(tx)
    db.session.flush()

    return new_balance


def deduct_credits(
    user_id: int,
    amount: float,
    reason: str = 'usage',
    details: Optional[Dict] = None,
) -> float:
    """크레딧 차감(FIFO). 사용 가능한 버킷에서 만료 임박순으로 차감.
    
    무제한 이용권이 있는 경우 GIF 생성을 제외하고는 크레딧 차감하지 않음.

    Returns: 차감 후 잔여 users.credits
    Raises: ValueError if insufficient credits
    """
    if amount <= 0:
        raise ValueError('amount must be positive')

    user = User.query.get(user_id)
    if not user:
        raise ValueError('User not found')

    # 무제한 이용권 체크 (GIF 생성은 제외)
    feature = details.get('feature') if details else None
    is_gif_generation = feature == 'gif_generation'
    
    if not is_gif_generation and user.has_unlimited_access():
        # 무제한 이용권이 있으면 크레딧 차감 없이 트랜잭션만 기록 (amount=0)
        new_balance = _sync_available_credits(user)
        tx = CreditTransaction(
            user_id=user_id,
            amount=0.0,  # 무제한 이용권으로 차감 없음
            reason=reason,
            details={**(details or {}), 'unlimited_access_applied': True},
        )
        db.session.add(tx)
        db.session.flush()
        return new_balance

    # 만료 반영 후 잔여 확인
    available = _sync_available_credits(user)
    if available + 1e-9 < amount:
        raise ValueError('INSUFFICIENT_CREDITS')

    now = datetime.utcnow()
    to_consume = float(amount)

    # 만료되지 않은 active 버킷을 만료일 오름차순으로 차감
    buckets = (
        CreditBucket.query
        .filter(
            CreditBucket.user_id == user_id,
            CreditBucket.status == 'active',
            CreditBucket.expires_at > now,
        )
        .order_by(CreditBucket.expires_at.asc(), CreditBucket.id.asc())
        .all()
    )

    for b in buckets:
        if to_consume <= 1e-9:
            break
        remaining = max(0.0, float(b.amount_total or 0.0) - float(b.amount_used or 0.0))
        if remaining <= 1e-9:
            continue
        take = min(remaining, to_consume)
        b.amount_used = float(b.amount_used or 0.0) + take
        to_consume -= take

    if to_consume > 1e-9:
        # 이론상 도달하지 않음 (available 체크를 통과했으므로)
        raise ValueError('INSUFFICIENT_CREDITS_AFTER_BUCKETS')

    # users.credits 동기화 후 거래 기록
    new_balance = _sync_available_credits(user)
    tx = CreditTransaction(
        user_id=user_id,
        amount=-float(amount),
        reason=reason,
        details=details,
    )
    db.session.add(tx)
    db.session.flush()

    return new_balance
