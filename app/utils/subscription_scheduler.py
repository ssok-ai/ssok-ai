import os
import threading
import time
from datetime import datetime, timedelta
from typing import Set, Tuple, Dict, Any

import requests
import logging

from app import db
from app.models import Subscription, BillingProfile


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

PORTONE_API_SECRET = os.environ.get('PORTONE_API_SECRET', '')


def _get_portone_headers() -> Dict[str, str]:
    if not PORTONE_API_SECRET:
        raise RuntimeError("PORTONE_API_SECRET이 설정되지 않았습니다.")
    return {
        'Authorization': f'PortOne {PORTONE_API_SECRET}',
        'Content-Type': 'application/json',
    }


def _charge_billing_key(billing_key: str, amount: int, order_name: str, payment_id: str) -> Tuple[int, Dict[str, Any]]:
    url = f'https://api.portone.io/payments/{payment_id}/billing-key'
    payload = {
        'billingKey': billing_key,
        'orderName': order_name,
        'amount': {'total': int(amount)},
        'currency': 'KRW',
    }
    resp = requests.post(url, json=payload, headers=_get_portone_headers(), timeout=20)
    try:
        data = resp.json() if resp.content else {}
    except Exception:
        data = {}
    return resp.status_code, data


_scheduler_started = False
_in_progress_ids: Set[int] = set()


def start_subscription_renewal_scheduler(app, interval_seconds: int = 300, batch_size: int = 20) -> None:
    global _scheduler_started
    if _scheduler_started:
        return

    def _process_one(sub: Subscription) -> None:
        bp: BillingProfile = BillingProfile.query.get(sub.billing_profile_id)
        if not bp or bp.status != 'active' or not bp.billing_key:
            logger.warning(f"[renew] skip sub={sub.id} invalid billing profile")
            return

        now = datetime.utcnow()
        payment_id = f"renew_{sub.id}_{now.strftime('%Y%m%d%H%M%S')}"
        try:
            sub.payment_id = payment_id
            sub.updated_at = now
            db.session.commit()
        except Exception:
            db.session.rollback()
            logger.exception(f"[renew] payment_id set failed sub={sub.id}")
            return

        status_code, result = _charge_billing_key(
            billing_key=bp.billing_key,
            amount=int(sub.amount or 0),
            order_name=f"{sub.plan_name} (월간 구독)",
            payment_id=payment_id,
        )

        try:
            ok = bool(status_code == 200 and (result.get('payment') or {}).get('paidAt'))
            if ok:
                sub.status = 'active'
                sub.next_billing_at = now + timedelta(days=30)
                sub.updated_at = datetime.utcnow()
                db.session.commit()
                logger.info(f"[renew] success sub={sub.id} next={sub.next_billing_at}")
            else:
                sub.status = 'payment_failed'
                sub.updated_at = datetime.utcnow()
                db.session.commit()
                reason = (result.get('failure') or {}).get('reason') if isinstance(result, dict) else str(result)
                logger.warning(f"[renew] failed sub={sub.id} code={status_code} reason={reason}")
        except Exception:
            db.session.rollback()
            logger.exception(f"[renew] db update failed sub={sub.id}")

    def _worker():
        time.sleep(5)
        while True:
            try:
                with app.app_context():
                    now = datetime.utcnow()
                    due_list = (
                        Subscription.query.join(BillingProfile, Subscription.billing_profile_id == BillingProfile.id)
                        .filter(Subscription.status == 'active')
                        .filter(BillingProfile.status == 'active')
                        .filter(Subscription.next_billing_at.isnot(None))
                        .filter(Subscription.next_billing_at <= now)
                        .order_by(Subscription.next_billing_at.asc())
                        .limit(batch_size)
                        .all()
                    )
                    for sub in due_list:
                        if sub.id in _in_progress_ids:
                            continue
                        _in_progress_ids.add(sub.id)
                        try:
                            _process_one(sub)
                        finally:
                            _in_progress_ids.discard(sub.id)
            except Exception:
                logger.exception("[renew] scheduler loop error")
            time.sleep(max(60, int(interval_seconds)))

    t = threading.Thread(target=_worker, name='subscription-renewal', daemon=True)
    t.start()
    _scheduler_started = True


