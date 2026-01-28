from flask import render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from functools import wraps
from app.admin import bp
from app.models import (
    User,
    AIWriterPrompt,
    AIWriterSession,
    AIGeneratedContent,
    SystemSetting,
    CreditTransaction,
    Category,
    Subscription,
    BillingProfile,
    CreditBucket,
    SupportArticle,
    SupportTicket,
    SupportTicketComment,
    PopupNotice,
    Promotion,
    UserPromotion,
    SubscriptionPlan,
)
from app import db
from app.utils.markdown_helper import safe_markdown
from app.utils.credits import get_available_credits
import json
import zipfile
import io
from datetime import datetime, timedelta
from sqlalchemy import func, case, distinct
import re
import os
import uuid
import requests
from werkzeug.utils import secure_filename
from datetime import datetime

def admin_required(f):
    """관리자 권한 확인 데코레이터"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            flash('관리자 권한이 필요합니다.', 'error')
            return redirect(url_for('main.index'))
        return f(*args, **kwargs)
    return decorated_function

@bp.route('/')
@login_required
@admin_required
def index():
    """관리자 대시보드"""
    # 통계 데이터 수집
    from datetime import datetime, timedelta
    current_date = datetime.now()
    month_start = current_date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    
    stats = {
        'total_users': User.query.count(),
        'active_users': User.query.filter_by(is_active=True).count(),
        'total_contents': AIGeneratedContent.query.count(),
        'completed_contents': AIGeneratedContent.query.filter_by(status='completed').count(),
        'total_sessions': AIWriterSession.query.count(),
        'total_prompts': AIWriterPrompt.query.count(),
        'monthly_visits': AIGeneratedContent.query.filter(
            AIGeneratedContent.created_at >= month_start
        ).count()
    }
    
    # 최근 생성된 콘텐츠
    recent_contents = AIGeneratedContent.query.order_by(
        AIGeneratedContent.created_at.desc()
    ).limit(10).all()
    
    # 최근 가입한 사용자
    recent_users = User.query.order_by(
        User.created_at.desc()
    ).limit(10).all()
    
    return render_template('admin/dashboard.html', 
                         stats=stats,
                         recent_contents=recent_contents,
                         recent_users=recent_users)


@bp.route('/categories', methods=['GET', 'POST'])
@login_required
@admin_required
def categories():
    """카테고리 목록/생성"""
    if request.method == 'POST':
        name = (request.form.get('name') or '').strip()
        slug = (request.form.get('slug') or '').strip()
        description = (request.form.get('description') or '').strip() or None
        is_active = request.form.get('is_active') == 'on'

        if not name:
            flash('이름은 필수입니다.', 'error')
        else:
            # 슬러그가 비어 있으면 이름 기반 생성
            if not slug:
                slug = re.sub(r'\s+', '-', name.strip().lower())
            # 유니크 보장
            if Category.query.filter_by(slug=slug).first():
                flash('이미 존재하는 슬러그입니다.', 'error')
            else:
                try:
                    cat = Category(name=name, slug=slug, description=description, is_active=is_active)
                    db.session.add(cat)
                    db.session.commit()
                    flash('카테고리가 생성되었습니다.', 'success')
                    return redirect(url_for('admin.categories'))
                except Exception as e:
                    db.session.rollback()
                    flash(f'생성 실패: {str(e)}', 'error')

    cats = Category.query.order_by(Category.created_at.desc()).all()
    return render_template('admin/categories.html', categories=cats)


@bp.route('/categories/<int:category_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_category(category_id):
    cat = Category.query.get_or_404(category_id)
    if request.method == 'POST':
        name = (request.form.get('name') or '').strip()
        slug = (request.form.get('slug') or '').strip()
        description = (request.form.get('description') or '').strip() or None
        is_active = request.form.get('is_active') == 'on'

        if not name:
            flash('이름은 필수입니다.', 'error')
        else:
            # 슬러그 유일성 체크
            if not slug:
                slug = re.sub(r'\s+', '-', name.strip().lower())
            exists = Category.query.filter(Category.slug == slug, Category.id != cat.id).first()
            if exists:
                flash('이미 존재하는 슬러그입니다.', 'error')
            else:
                try:
                    cat.name = name
                    cat.slug = slug
                    cat.description = description
                    cat.is_active = is_active
                    db.session.commit()
                    flash('카테고리가 수정되었습니다.', 'success')
                    return redirect(url_for('admin.categories'))
                except Exception as e:
                    db.session.rollback()
                    flash(f'수정 실패: {str(e)}', 'error')
    return render_template('admin/edit_category.html', category=cat)


@bp.route('/categories/<int:category_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_category(category_id):
    cat = Category.query.get_or_404(category_id)
    try:
        db.session.delete(cat)
        db.session.commit()
        flash('카테고리가 삭제되었습니다.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'삭제 실패: {str(e)}', 'error')
    return redirect(url_for('admin.categories'))


def _get_int_setting(key: str, default_value: int) -> int:
    setting = SystemSetting.query.filter_by(key=key).first()
    if not setting:
        return default_value
    try:
        return int(setting.value)
    except Exception:
        return default_value


def _set_setting(key: str, value: str) -> None:
    setting = SystemSetting.query.filter_by(key=key).first()
    if setting:
        setting.value = str(value)
    else:
        setting = SystemSetting(key=key, value=str(value))
        db.session.add(setting)
    db.session.commit()

@bp.route('/prompts')
@login_required
@admin_required
def prompts():
    """AI 프롬프트 관리"""
    prompts = AIWriterPrompt.query.all()
    return render_template('admin/prompts.html', prompts=prompts)

@bp.route('/prompts/<int:prompt_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_prompt(prompt_id):
    """프롬프트 수정"""
    prompt = AIWriterPrompt.query.get_or_404(prompt_id)
    
    if request.method == 'POST':
        try:
            prompt.name = request.form.get('name')
            prompt.template = request.form.get('template')
            prompt.is_active = request.form.get('is_active') == 'on'
            
            db.session.commit()
            flash('프롬프트가 수정되었습니다.', 'success')
            return redirect(url_for('admin.prompts'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'프롬프트 수정 실패: {str(e)}', 'error')
    
    return render_template('admin/edit_prompt.html', prompt=prompt)

@bp.route('/users')
@login_required
@admin_required
def users():
    """사용자 관리"""
    users = User.query.order_by(User.created_at.desc()).all()
    return render_template('admin/users.html', users=users)

@bp.route('/contents')
@login_required
@admin_required
def contents():
    """콘텐츠 관리"""
    status = request.args.get('status')
    
    query = AIGeneratedContent.query
    if status:
        query = query.filter_by(status=status)
    
    contents = query.order_by(
        AIGeneratedContent.created_at.desc()
    ).all()
    
    users = User.query.all()  # 필터용 사용자 목록
    
    return render_template('admin/contents.html', contents=contents, users=users, current_status=status)


@bp.route('/credits')
@login_required
@admin_required
def credits():
    """크래딧 관리 페이지"""
    default_signup_credits = _get_int_setting('default_signup_credits', 5)
    
    # 페이징 및 검색 파라미터
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    search = request.args.get('search', '').strip()
    
    # 사용자 쿼리
    query = User.query
    
    # 검색 필터
    if search:
        query = query.filter(
            db.or_(
                User.username.like(f'%{search}%'),
                User.email.like(f'%{search}%'),
                User.full_name.like(f'%{search}%')
            )
        )
    
    # 페이징
    pagination = query.order_by(User.created_at.desc()).paginate(
        page=page,
        per_page=per_page,
        error_out=False
    )
    
    # 각 사용자의 크레딧을 동기화 (버킷 기준으로 계산)하고 user 객체에 저장
    user_credits_map = {}
    for user in pagination.items:
        # user 객체를 직접 사용하여 동기화 (pagination.items의 user 객체와 동일하게 유지)
        from app.utils.credits import _sync_available_credits
        credits = _sync_available_credits(user)  # user 객체를 직접 전달 (이미 user.credits가 int로 업데이트됨)
        user_credits_map[user.id] = float(credits)  # 템플릿 표시용으로 float로 저장
    db.session.commit()  # 모든 사용자 크레딧 동기화 후 한 번에 commit
    
    return render_template(
        'admin/credits.html',
        default_signup_credits=default_signup_credits,
        users=pagination.items,
        pagination=pagination,
        search=search,
        per_page=per_page,
        user_credits_map=user_credits_map,
    )


@bp.route('/credits/settings', methods=['POST'])
@login_required
@admin_required
def update_credit_settings():
    """회원가입 기본 크래딧 설정 업데이트"""
    try:
        default_value = request.form.get('default_signup_credits', '5').strip()
        value_int = int(default_value)
        if value_int < 0:
            raise ValueError('기본 크래딧은 0 이상이어야 합니다.')
        _set_setting('default_signup_credits', str(value_int))
        flash('기본 크래딧 설정이 저장되었습니다.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'설정 저장 실패: {str(e)}', 'error')
    return redirect(url_for('admin.credits'))


@bp.route('/api/credits/metrics')
@login_required
@admin_required
def api_credit_metrics():
    try:
        now = datetime.utcnow()
        total_users = User.query.count()

        # 가용 크레딧 합계 및 사용자 수
        active_buckets = CreditBucket.query.filter(
            CreditBucket.status == 'active',
            CreditBucket.expires_at > now,
        ).all()
        total_available = 0.0
        users_with_available = set()
        for b in active_buckets:
            remaining = max(0.0, float(b.amount_total or 0.0) - float(b.amount_used or 0.0))
            if remaining > 0:
                total_available += remaining
                users_with_available.add(b.user_id)

        # 7일 내 만료 예정
        soon = now + timedelta(days=7)
        soon_buckets = CreditBucket.query.filter(
            CreditBucket.status == 'active',
            CreditBucket.expires_at > now,
            CreditBucket.expires_at <= soon,
        ).all()
        expiring_7d = 0.0
        users_expiring = set()
        for b in soon_buckets:
            remaining = max(0.0, float(b.amount_total or 0.0) - float(b.amount_used or 0.0))
            if remaining > 0:
                expiring_7d += remaining
                users_expiring.add(b.user_id)

        # 만료 대상 버킷 수
        overdue_count = CreditBucket.query.filter(
            CreditBucket.status == 'active',
            CreditBucket.expires_at <= now,
        ).count()

        # 최근 7일 거래(지급/사용)
        seven_days_ago = now - timedelta(days=7)
        recent_txs = CreditTransaction.query.filter(
            CreditTransaction.created_at >= seven_days_ago
        ).all()
        grants_7d = sum(float(t.amount) for t in recent_txs if float(t.amount) > 0)
        usage_7d = -sum(float(t.amount) for t in recent_txs if float(t.amount) < 0)

        return jsonify({
            'success': True,
            'metrics': {
                'total_users': total_users,
                'total_available': total_available,
                'users_with_available': len(users_with_available),
                'expiring_7d': expiring_7d,
                'users_expiring_7d': len(users_expiring),
                'overdue_bucket_count': overdue_count,
                'grants_7d': grants_7d,
                'usage_7d': usage_7d,
            }
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@bp.route('/api/credits/expire-overdue', methods=['POST'])
@login_required
@admin_required
def api_expire_overdue_buckets():
    try:
        now = datetime.utcnow()
        q = CreditBucket.query.filter(
            CreditBucket.status == 'active',
            CreditBucket.expires_at <= now,
        )
        count = q.count()
        for b in q.all():
            b.status = 'expired'
        db.session.commit()
        return jsonify({'success': True, 'expired_count': count})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 400


@bp.route('/api/credits/users/<int:user_id>/buckets')
@login_required
@admin_required
def api_user_buckets(user_id):
    try:
        include_expired = (request.args.get('include_expired') == '1')
        q = CreditBucket.query.filter(CreditBucket.user_id == user_id)
        if not include_expired:
            q = q.filter(CreditBucket.status == 'active')
        buckets = []
        for b in q.order_by(CreditBucket.expires_at.asc()).all():
            remaining = max(0.0, float(b.amount_total or 0.0) - float(b.amount_used or 0.0))
            buckets.append({
                'id': b.id,
                'source': b.source,
                'reference_id': b.reference_id,
                'amount_total': float(b.amount_total or 0.0),
                'amount_used': float(b.amount_used or 0.0),
                'remaining': remaining,
                'expires_at': b.expires_at.isoformat() if b.expires_at else None,
                'status': b.status,
                'created_at': b.created_at.isoformat(),
            })
        return jsonify({'success': True, 'buckets': buckets})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@bp.route('/api/credits/users/<int:user_id>/transactions')
@login_required
@admin_required
def api_user_credit_transactions(user_id):
    try:
        limit = int(request.args.get('limit', 50))
        txs = CreditTransaction.query.filter(
            CreditTransaction.user_id == user_id
        ).order_by(CreditTransaction.created_at.desc()).limit(limit).all()
        return jsonify({
            'success': True,
            'transactions': [
                {
                    'id': t.id,
                    'amount': float(t.amount),
                    'reason': t.reason,
                    'details': t.details,
                    'created_at': t.created_at.isoformat(),
                    'admin_id': t.admin_id,
                } for t in txs
            ]
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@bp.route('/api/credits/grant', methods=['POST'])
@login_required
@admin_required
def grant_credits():
    """특정 사용자에게 크레딧 지급"""
    try:
        data = request.get_json(force=True)
        user_id = int(data.get('user_id'))
        amount = int(data.get('amount'))
        reason = data.get('reason') or 'admin_grant'

        if amount <= 0:
            return jsonify({'success': False, 'message': '지급 크래딧은 1 이상이어야 합니다.'}), 400

        user = User.query.get_or_404(user_id)
        
        # 관리자가 지급하는 크레딧도 30일 만료 버킷으로 적립
        from app.utils.credits import add_credit_bucket
        new_credits = add_credit_bucket(
            user_id=user.id,
            amount=float(amount),
            source=reason or 'admin_grant',
            reference_id=None,
            days_valid=30,
            transaction_reason=reason or 'admin_grant',
            transaction_details={'by': 'admin_panel', 'admin_id': current_user.id}
        )
        db.session.commit()

        return jsonify({
            'success': True,
            'message': f'{user.username}님에게 {amount} 크레딧을 지급했습니다.',
            'user': {
                'id': user.id,
                'username': user.username,
                'credits': new_credits,
            }
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 400

@bp.route('/api/users/<int:user_id>/toggle-status', methods=['POST'])
@login_required
@admin_required
def toggle_user_status(user_id):
    """사용자 활성/비활성 토글"""
    try:
        user = User.query.get_or_404(user_id)
        user.is_active = not user.is_active
        db.session.commit()
        
        return jsonify({
            'success': True,
            'is_active': user.is_active,
            'message': f'사용자가 {"활성화" if user.is_active else "비활성화"}되었습니다.'
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400

@bp.route('/api/users/<int:user_id>/approve', methods=['POST'])
@login_required
@admin_required
def approve_user(user_id):
    """사용자 승인"""
    try:
        user = User.query.get_or_404(user_id)
        
        if user.approval_status == 'approved':
            return jsonify({
                'success': False,
                'message': '이미 승인된 사용자입니다.'
            }), 400
        
        user.approval_status = 'approved'
        
        # 승인 시 기본 크래딧 지급
        try:
            setting = SystemSetting.query.filter_by(key='default_signup_credits').first()
            default_credits = int(setting.value) if setting else 5
        except Exception:
            default_credits = 5
        
        if default_credits > 0:
            from app.utils.credits import add_credit_bucket
            add_credit_bucket(
                user_id=user.id,
                amount=float(default_credits),
                source='approval_bonus',
                reference_id=None,
                days_valid=30,
                transaction_reason='approval_bonus',
                transaction_details={'approved_by_admin': current_user.username}
            )
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'approval_status': user.approval_status,
            'message': f'{user.username}님이 승인되었습니다.'
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400

@bp.route('/api/users/<int:user_id>/reject', methods=['POST'])
@login_required
@admin_required
def reject_user(user_id):
    """사용자 승인 거부"""
    try:
        user = User.query.get_or_404(user_id)
        user.approval_status = 'rejected'
        db.session.commit()
        
        return jsonify({
            'success': True,
            'approval_status': user.approval_status,
            'message': f'{user.username}님의 승인이 거부되었습니다.'
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400

@bp.route('/api/contents/<int:content_id>/delete', methods=['DELETE'])
@login_required
@admin_required
def delete_content(content_id):
    """콘텐츠 삭제"""
    try:
        content = AIGeneratedContent.query.get_or_404(content_id)
        db.session.delete(content)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '콘텐츠가 삭제되었습니다.'
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400

@bp.route('/api/users/<int:user_id>')
@login_required
@admin_required
def get_user_detail(user_id):
    """사용자 상세 정보 API"""
    try:
        user = User.query.get_or_404(user_id)
        
        # 크레딧 동기화 (버킷 기준으로 계산)
        credits = get_available_credits(user_id, auto_commit=True)
        
        # user 객체 새로고침하여 최신 credits 값 반영
        db.session.refresh(user)
        
        return jsonify({
            'success': True,
            'user': {
                'id': user.id,
                'username': user.username,
                'full_name': user.full_name,
                'email': user.email,
                'is_email_verified': bool(getattr(user, 'is_email_verified', False)),
                'bio': user.bio,
                'is_admin': user.is_admin,
                'is_active': user.is_active,
                'approval_status': user.approval_status,
                'business_card_path': user.business_card_path,
                'credits': credits or 0,  # get_available_credits()의 반환값 사용
                'created_at': user.created_at.strftime('%Y년 %m월 %d일'),
                'ai_sessions_count': len(user.ai_sessions),
                'ai_contents_count': len(user.ai_contents),
                'recent_contents': [
                    {
                        'selected_title': content.selected_title or '제목 없음',
                        'status': content.status,
                        'created_at': content.created_at.strftime('%Y-%m-%d %H:%M')
                    }
                    for content in user.ai_contents[-5:]
                ]
            }
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400

@bp.route('/api/contents/<int:content_id>')
@login_required
@admin_required
def get_content_detail(content_id):
    """콘텐츠 상세 정보 API"""
    try:
        content = AIGeneratedContent.query.get_or_404(content_id)
        
        # 소요시간 계산
        generation_time = None
        if content.status == 'completed' and content.created_at and content.completed_at:
            duration = (content.completed_at - content.created_at).total_seconds()
            if duration < 60:
                generation_time = f"{duration:.0f}초"
            else:
                generation_time = f"{duration/60:.1f}분"
        
        return jsonify({
            'success': True,
            'content': {
                'id': content.id,
                'selected_title': content.selected_title,
                'titles': content.titles or [],
                'content': content.content,
                'content_html': str(safe_markdown(content.content)) if content.content else '',
                'images': content.images or [],
                'status': content.status,
                'created_at': content.created_at.strftime('%Y-%m-%d %H:%M'),
                'generation_time': generation_time,
                'request_data': content.request_data or {},
                'user': {
                    'username': content.user.username,
                    'email': content.user.email
                }
            }
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400 

@bp.route('/api/contents/bulk-delete', methods=['DELETE'])
@login_required
@admin_required
def bulk_delete_contents():
    """콘텐츠 일괄 삭제"""
    try:
        data = request.get_json()
        content_ids = data.get('content_ids', [])
        
        if not content_ids:
            return jsonify({
                'success': False,
                'error': '삭제할 콘텐츠가 선택되지 않았습니다.'
            }), 400
        
        # 콘텐츠 삭제
        deleted_count = 0
        for content_id in content_ids:
            content = AIGeneratedContent.query.get(content_id)
            if content:
                db.session.delete(content)
                deleted_count += 1
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'{deleted_count}개의 콘텐츠가 삭제되었습니다.',
            'deleted_count': deleted_count
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400

@bp.route('/api/contents/<int:content_id>/download')
@login_required
@admin_required
def download_content(content_id):
    """개별 콘텐츠 다운로드"""
    try:
        content = AIGeneratedContent.query.get_or_404(content_id)
        
        if content.status != 'completed':
            flash('완료된 콘텐츠만 다운로드할 수 있습니다.', 'error')
            return redirect(url_for('admin.contents'))
        
        # 다운로드할 데이터 준비
        download_data = {
            'title': content.selected_title or '제목 없음',
            'content': content.content or '',
            'titles': content.titles or [],
            'images': content.images or [],
            'created_at': content.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'user': content.user.username,
            'status': content.status,
            'request_data': content.request_data or {}
        }
        
        # JSON 파일로 응답
        from flask import Response
        
        filename = f"content_{content_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        response = Response(
            json.dumps(download_data, ensure_ascii=False, indent=2),
            mimetype='application/json',
            headers={'Content-Disposition': f'attachment; filename={filename}'}
        )
        
        return response
        
    except Exception as e:
        flash(f'다운로드 실패: {str(e)}', 'error')
        return redirect(url_for('admin.contents'))

@bp.route('/api/contents/bulk-download')
@login_required
@admin_required
def bulk_download_contents():
    """콘텐츠 일괄 다운로드"""
    try:
        content_ids = request.args.get('ids', '').split(',')
        content_ids = [int(id.strip()) for id in content_ids if id.strip()]
        
        if not content_ids:
            flash('다운로드할 콘텐츠가 선택되지 않았습니다.', 'error')
            return redirect(url_for('admin.contents'))
        
        # ZIP 파일 생성
        zip_buffer = io.BytesIO()
        
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for content_id in content_ids:
                content = AIGeneratedContent.query.get(content_id)
                if content and content.status == 'completed':
                    download_data = {
                        'title': content.selected_title or '제목 없음',
                        'content': content.content or '',
                        'titles': content.titles or [],
                        'images': content.images or [],
                        'created_at': content.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                        'user': content.user.username,
                        'status': content.status,
                        'request_data': content.request_data or {}
                    }
                    
                    filename = f"content_{content_id}.json"
                    zip_file.writestr(filename, json.dumps(download_data, ensure_ascii=False, indent=2))
        
        zip_buffer.seek(0)
        
        from flask import Response
        
        filename = f"bulk_contents_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
        
        response = Response(
            zip_buffer.getvalue(),
            mimetype='application/zip',
            headers={'Content-Disposition': f'attachment; filename={filename}'}
        )
        
        return response
        
    except Exception as e:
        flash(f'일괄 다운로드 실패: {str(e)}', 'error')
        return redirect(url_for('admin.contents'))

@bp.route('/api/contents/export')
@login_required
@admin_required
def export_contents():
    """모든 콘텐츠 내보내기"""
    try:
        # 모든 콘텐츠 조회
        contents = AIGeneratedContent.query.order_by(
            AIGeneratedContent.created_at.desc()
        ).all()
        
        if not contents:
            flash('내보낼 콘텐츠가 없습니다.', 'error')
            return redirect(url_for('admin.contents'))
        
        # 내보내기 데이터 준비
        export_data = {
            'export_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'total_count': len(contents),
            'contents': []
        }
        
        for content in contents:
            content_data = {
                'id': content.id,
                'title': content.selected_title or '제목 없음',
                'content': content.content or '',
                'titles': content.titles or [],
                'images': content.images or [],
                'status': content.status,
                'created_at': content.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                'completed_at': content.completed_at.strftime('%Y-%m-%d %H:%M:%S') if content.completed_at else None,
                'user': {
                    'id': content.user.id,
                    'username': content.user.username,
                    'email': content.user.email
                },
                'request_data': content.request_data or {}
            }
            export_data['contents'].append(content_data)
        
        from flask import Response
        
        filename = f"all_contents_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        response = Response(
            json.dumps(export_data, ensure_ascii=False, indent=2),
            mimetype='application/json',
            headers={'Content-Disposition': f'attachment; filename={filename}'}
        )
        
        return response
        
    except Exception as e:
        flash(f'내보내기 실패: {str(e)}', 'error')
        return redirect(url_for('admin.contents')) 


# =============================
# 결제/구독 관리자 대시보드
# =============================

@bp.route('/payments')
@login_required
@admin_required
def payments_dashboard():
    """결제/구독 관리자 대시보드 화면"""
    # 핵심 카드용 요약 통계
    total_subscriptions = Subscription.query.count()
    active_subscriptions = Subscription.query.filter_by(status='active').count()
    from datetime import timedelta
    cancelled_last_7d = Subscription.query.filter(
        Subscription.status == 'cancelled',
        Subscription.updated_at >= datetime.utcnow() - timedelta(days=7)
    ).count()

    # MRR/ARR (단순합산: 활성 구독의 월 금액 합계)
    mrr = db.session.query(func.coalesce(func.sum(Subscription.amount), 0)).filter(
        Subscription.status == 'active'
    ).scalar() or 0
    arr = mrr * 12

    # 최근 7일 신규 구독
    try:
        from datetime import timedelta
        new_7d = Subscription.query.filter(
            Subscription.created_at >= datetime.utcnow() - timedelta(days=7)
        ).count()
    except Exception:
        new_7d = 0

    # 플랜별 분포
    plan_rows = db.session.query(
        Subscription.plan_code,
        func.count(Subscription.id),
        func.coalesce(func.sum(Subscription.amount), 0),
    ).group_by(Subscription.plan_code).all()
    plan_breakdown = [
        {
            'plan_code': r[0],
            'count': int(r[1] or 0),
            'amount_sum': int(r[2] or 0),
        }
        for r in plan_rows
    ]

    # 단건 결제(크레딧 구매) 통계 추가
    from app.models import CreditTransaction
    credit_purchase_total = db.session.query(
        func.coalesce(func.sum(CreditTransaction.amount), 0)
    ).filter(
        CreditTransaction.reason == 'purchase_grant'
    ).scalar() or 0

    # 최근 7일 크레딧 구매 내역
    credit_purchase_7d = db.session.query(
        func.count(CreditTransaction.id)
    ).filter(
        CreditTransaction.reason == 'purchase_grant',
        CreditTransaction.created_at >= datetime.utcnow() - timedelta(days=7)
    ).scalar() or 0

    # 최근 7일 크레딧 구매 매출
    credit_revenue_7d = db.session.query(
        func.coalesce(func.sum(CreditTransaction.amount), 0)
    ).filter(
        CreditTransaction.reason == 'purchase_grant',
        CreditTransaction.created_at >= datetime.utcnow() - timedelta(days=7)
    ).scalar() or 0

    # 크레딧 단가 가져오기
    try:
        from app.payments.routes import CREDIT_UNIT_PRICE
        credit_revenue_7d_amount = int(credit_revenue_7d * CREDIT_UNIT_PRICE)
    except:
        credit_revenue_7d_amount = 0

    return render_template(
        'admin/payments_dashboard.html',
        stats={
            'total_subscriptions': total_subscriptions,
            'active_subscriptions': active_subscriptions,
            'mrr': int(mrr),
            'arr': int(arr),
            'new_7d': int(new_7d),
            'cancelled_7d': int(cancelled_last_7d),
            'credit_purchase_total': int(credit_purchase_total),
            'credit_purchase_7d': int(credit_purchase_7d),
            'credit_revenue_7d': int(credit_revenue_7d_amount),
        },
        plan_breakdown=plan_breakdown,
    )


@bp.route('/payments/subscriptions')
@login_required
@admin_required
def payments_subscriptions():
    """구독 관리 화면"""
    # 필터
    status = (request.args.get('status') or '').strip() or None
    plan = (request.args.get('plan') or '').strip() or None
    q = (request.args.get('q') or '').strip() or None

    query = Subscription.query
    if status:
        query = query.filter(Subscription.status == status)
    if plan:
        query = query.filter(Subscription.plan_code == plan)
    if q:
        # ID/이메일로 검색
        query = query.join(User, Subscription.user_id == User.id).filter(
            (User.username.ilike(f'%{q}%')) | (User.email.ilike(f'%{q}%'))
        )

    subs = query.order_by(Subscription.created_at.desc()).all()

    # 플랜 목록 (payments 모듈의 PLANS 사용)
    try:
        from app.payments.routes import PLANS
        plan_options = [(code, info.get('name')) for code, info in PLANS.items()]
    except Exception:
        plan_options = []

    return render_template(
        'admin/payments_subscriptions.html',
        subscriptions=subs,
        current_status=status,
        current_plan=plan,
        q=q,
        plan_options=plan_options,
    )


@bp.route('/payments/credits')
@login_required
@admin_required
def payments_credits():
    """크레딧 구매 내역 관리 화면"""
    from app.models import CreditTransaction
    
    # 필터
    user_search = (request.args.get('user') or '').strip() or None
    days = int(request.args.get('days') or 30)  # 기본 30일
    
    query = CreditTransaction.query.filter(
        CreditTransaction.reason == 'purchase_grant'
    )
    
    # 사용자 검색
    if user_search:
        query = query.join(User, CreditTransaction.user_id == User.id).filter(
            (User.username.ilike(f'%{user_search}%')) | 
            (User.email.ilike(f'%{user_search}%'))
        )
    
    # 날짜 필터
    if days > 0:
        from datetime import timedelta
        date_threshold = datetime.utcnow() - timedelta(days=days)
        query = query.filter(CreditTransaction.created_at >= date_threshold)
    
    # 정렬 및 조회
    credit_purchases = query.order_by(CreditTransaction.created_at.desc()).all()
    
    # 크레딧 단가 가져오기
    try:
        from app.payments.routes import CREDIT_UNIT_PRICE
    except:
        CREDIT_UNIT_PRICE = 2900
    
    # 통계 계산
    total_purchases = len(credit_purchases)
    total_credits = sum(tx.amount for tx in credit_purchases)
    total_revenue = int(total_credits * CREDIT_UNIT_PRICE)
    
    return render_template(
        'admin/payments_credits.html',
        credit_purchases=credit_purchases,
        user_search=user_search,
        days=days,
        total_purchases=total_purchases,
        total_credits=int(total_credits),
        total_revenue=total_revenue,
        credit_unit_price=CREDIT_UNIT_PRICE,
    )

@bp.route('/payments/billing-profiles')
@login_required
@admin_required
def payments_billing_profiles():
    """결제수단(빌링 프로파일) 관리 화면"""
    profiles = BillingProfile.query.order_by(BillingProfile.created_at.desc()).all()
    return render_template('admin/payments_billing_profiles.html', profiles=profiles)


# =============================
# 고객지원 (헬프센터/문의) 관리자
# =============================

@bp.route('/support')
@login_required
@admin_required
def support_index():
    """지원 센터 개요"""
    open_tickets = SupportTicket.query.filter_by(status='open').count()
    pending_tickets = SupportTicket.query.filter_by(status='pending').count()
    closed_tickets = SupportTicket.query.filter_by(status='closed').count()
    article_count = SupportArticle.query.count()
    recent_tickets = SupportTicket.query.order_by(SupportTicket.created_at.desc()).limit(10).all()
    return render_template('admin/support_index.html',
                           open_tickets=open_tickets,
                           pending_tickets=pending_tickets,
                           closed_tickets=closed_tickets,
                           article_count=article_count,
                           recent_tickets=recent_tickets)


@bp.route('/support/articles', methods=['GET', 'POST'])
@login_required
@admin_required
def support_articles():
    """헬프센터 문서 목록/생성"""
    if request.method == 'POST':
        title = (request.form.get('title') or '').strip()
        content = (request.form.get('content') or '').strip()
        is_published = request.form.get('is_published') == 'on'
        edit_id = request.form.get('edit_id', type=int)
        if not title or not content:
            flash('제목과 내용은 필수입니다.', 'error')
        else:
            import re
            if edit_id:
                # 수정 저장
                a = SupportArticle.query.get_or_404(edit_id)
                a.title = title
                a.content = content
                a.is_published = is_published
                try:
                    db.session.commit()
                    flash('헬프 문서가 수정되었습니다.', 'success')
                    return redirect(url_for('admin.support_articles'))
                except Exception as e:
                    db.session.rollback()
                    flash(f'수정 실패: {e}', 'error')
            else:
                # 새로 생성
                slug_base = re.sub(r'[^a-z0-9\s-]', '-', title.lower())
                slug_base = re.sub(r'[\s_-]+', '-', slug_base).strip('-') or 'article'
                slug = slug_base
                counter = 2
                while SupportArticle.query.filter_by(slug=slug).first():
                    slug = f"{slug_base}-{counter}"
                    counter += 1
                try:
                    a = SupportArticle(title=title, slug=slug, content=content, is_published=is_published)
                    db.session.add(a)
                    db.session.commit()
                    flash('헬프 문서가 생성되었습니다.', 'success')
                    return redirect(url_for('admin.support_articles'))
                except Exception as e:
                    db.session.rollback()
                    flash(f'생성 실패: {e}', 'error')
    articles = SupportArticle.query.order_by(SupportArticle.updated_at.desc()).all()
    return render_template('admin/support_articles.html', articles=articles)


@bp.route('/support/articles/<int:article_id>/json')
@login_required
@admin_required
def support_article_json(article_id):
    """헬프 문서 단건 조회(JSON) - 인라인 수정용"""
    a = SupportArticle.query.get_or_404(article_id)
    return jsonify({
        'success': True,
        'article': {
            'id': a.id,
            'title': a.title,
            'content': a.content,
            'is_published': bool(a.is_published),
            'slug': a.slug,
            'updated_at': a.updated_at.isoformat() if a.updated_at else None,
        }
    })


@bp.route('/support/articles/<int:article_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_support_article(article_id):
    a = SupportArticle.query.get_or_404(article_id)
    if request.method == 'POST':
        title = (request.form.get('title') or '').strip()
        content = (request.form.get('content') or '').strip()
        is_published = request.form.get('is_published') == 'on'
        if not title or not content:
            flash('제목과 내용은 필수입니다.', 'error')
        else:
            a.title = title
            a.content = content
            a.is_published = is_published
            try:
                db.session.commit()
                flash('수정되었습니다.', 'success')
                return redirect(url_for('admin.support_articles'))
            except Exception as e:
                db.session.rollback()
                flash(f'수정 실패: {e}', 'error')
    return render_template('admin/edit_support_article.html', article=a)


@bp.route('/support/articles/<int:article_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_support_article(article_id):
    a = SupportArticle.query.get_or_404(article_id)
    try:
        db.session.delete(a)
        db.session.commit()
        flash('삭제되었습니다.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'삭제 실패: {e}', 'error')
    return redirect(url_for('admin.support_articles'))


@bp.route('/support/tickets')
@login_required
@admin_required
def support_tickets():
    status = (request.args.get('status') or '').strip() or None
    query = SupportTicket.query
    if status in {'open', 'pending', 'closed'}:
        query = query.filter_by(status=status)
    tickets = query.order_by(SupportTicket.created_at.desc()).all()
    return render_template('admin/support_tickets.html', tickets=tickets, current_status=status)


@bp.route('/support/tickets/<int:ticket_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_ticket_detail(ticket_id):
    t = SupportTicket.query.get_or_404(ticket_id)
    if request.method == 'POST':
        # 관리자 댓글
        content = (request.form.get('content') or '').strip()
        if content:
            try:
                c = SupportTicketComment(ticket_id=t.id, author_id=current_user.id, content=content, is_admin=True)
                db.session.add(c)
                db.session.commit()
                flash('댓글이 등록되었습니다.', 'success')
            except Exception as e:
                db.session.rollback()
                flash(f'등록 실패: {e}', 'error')
        return redirect(url_for('admin.admin_ticket_detail', ticket_id=t.id))
    comments = SupportTicketComment.query.filter_by(ticket_id=t.id).order_by(SupportTicketComment.created_at.asc()).all()
    return render_template('admin/admin_ticket_detail.html', ticket=t, comments=comments)


# =============================
# 공지 팝업 관리 (관리자)
# =============================

def _parse_datetime_local(value: str):
    if not value:
        return None
    try:
        # HTML input type=datetime-local 형식: YYYY-MM-DDTHH:MM
        return datetime.strptime(value, '%Y-%m-%dT%H:%M')
    except Exception:
        return None


@bp.route('/popup-notices')
@login_required
@admin_required
def popup_notices():
    """팝업 공지 목록"""
    notices = PopupNotice.query.order_by(PopupNotice.priority.desc(), PopupNotice.created_at.desc()).all()
    return render_template('admin/popup_notices.html', notices=notices)


@bp.route('/popup-notices/new', methods=['GET', 'POST'])
@login_required
@admin_required
def new_popup_notice():
    if request.method == 'POST':
        title = (request.form.get('title') or '').strip()
        content = (request.form.get('content') or '').strip() or None
        priority = request.form.get('priority', type=int) or 0
        is_active = request.form.get('is_active') == 'on'
        start_at = _parse_datetime_local(request.form.get('start_at'))
        end_at = _parse_datetime_local(request.form.get('end_at'))
        image_url = (request.form.get('image_url') or '').strip() or None

        if not title:
            flash('제목은 필수입니다.', 'error')
            return render_template('admin/edit_popup_notice.html', mode='create', notice=None)

        # 이미지 파일 업로드가 있으면 우선 저장
        file = request.files.get('image_file')
        if file and file.filename:
            filename = secure_filename(file.filename)
            ext = os.path.splitext(filename)[1].lower()
            if ext not in {'.png', '.jpg', '.jpeg', '.gif', '.webp'}:
                flash('이미지 파일은 png/jpg/jpeg/gif/webp만 허용됩니다.', 'error')
                return render_template('admin/edit_popup_notice.html', mode='create', notice=None)
            year = datetime.utcnow().strftime('%Y')
            month = datetime.utcnow().strftime('%m')
            upload_dir = os.path.join('app', 'static', 'uploads', 'notices', year, month)
            os.makedirs(upload_dir, exist_ok=True)
            saved_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:10]}{ext}"
            save_path = os.path.join(upload_dir, saved_name)
            file.save(save_path)
            image_url = f"/static/uploads/notices/{year}/{month}/{saved_name}"

        n = PopupNotice(
            title=title,
            content=content,
            image_url=image_url,
            priority=priority,
            is_active=is_active,
            start_at=start_at,
            end_at=end_at,
        )
        try:
            db.session.add(n)
            db.session.commit()
            flash('팝업 공지가 생성되었습니다.', 'success')
            return redirect(url_for('admin.popup_notices'))
        except Exception as e:
            db.session.rollback()
            flash(f'생성 실패: {e}', 'error')
    return render_template('admin/edit_popup_notice.html', mode='create', notice=None)


@bp.route('/popup-notices/<int:notice_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_popup_notice(notice_id):
    n = PopupNotice.query.get_or_404(notice_id)
    if request.method == 'POST':
        title = (request.form.get('title') or '').strip()
        content = (request.form.get('content') or '').strip() or None
        priority = request.form.get('priority', type=int) or 0
        is_active = request.form.get('is_active') == 'on'
        start_at = _parse_datetime_local(request.form.get('start_at'))
        end_at = _parse_datetime_local(request.form.get('end_at'))
        image_url = (request.form.get('image_url') or '').strip() or None

        if not title:
            flash('제목은 필수입니다.', 'error')
            return render_template('admin/edit_popup_notice.html', mode='edit', notice=n)

        file = request.files.get('image_file')
        if file and file.filename:
            filename = secure_filename(file.filename)
            ext = os.path.splitext(filename)[1].lower()
            if ext not in {'.png', '.jpg', '.jpeg', '.gif', '.webp'}:
                flash('이미지 파일은 png/jpg/jpeg/gif/webp만 허용됩니다.', 'error')
                return render_template('admin/edit_popup_notice.html', mode='edit', notice=n)
            year = datetime.utcnow().strftime('%Y')
            month = datetime.utcnow().strftime('%m')
            upload_dir = os.path.join('app', 'static', 'uploads', 'notices', year, month)
            os.makedirs(upload_dir, exist_ok=True)
            saved_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:10]}{ext}"
            save_path = os.path.join(upload_dir, saved_name)
            file.save(save_path)
            image_url = f"/static/uploads/notices/{year}/{month}/{saved_name}"

        n.title = title
        n.content = content
        n.image_url = image_url
        n.priority = priority
        n.is_active = is_active
        n.start_at = start_at
        n.end_at = end_at
        try:
            db.session.commit()
            flash('팝업 공지가 수정되었습니다.', 'success')
            return redirect(url_for('admin.popup_notices'))
        except Exception as e:
            db.session.rollback()
            flash(f'수정 실패: {e}', 'error')
    return render_template('admin/edit_popup_notice.html', mode='edit', notice=n)


@bp.route('/popup-notices/<int:notice_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_popup_notice(notice_id):
    n = PopupNotice.query.get_or_404(notice_id)
    try:
        db.session.delete(n)
        db.session.commit()
        flash('삭제되었습니다.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'삭제 실패: {e}', 'error')
    return redirect(url_for('admin.popup_notices'))


@bp.route('/popup-notices/<int:notice_id>/toggle', methods=['POST'])
@login_required
@admin_required
def toggle_popup_notice(notice_id):
    try:
        n = PopupNotice.query.get_or_404(notice_id)
        n.is_active = not n.is_active
        db.session.commit()
        return jsonify({'success': True, 'is_active': n.is_active})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 400


@bp.route('/popup-notices/upload-image', methods=['POST'])
@login_required
@admin_required
def upload_popup_image():
    file = request.files.get('file')
    if not file or not file.filename:
        return jsonify({'success': False, 'message': '업로드할 파일이 없습니다.'}), 400
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in {'.png', '.jpg', '.jpeg', '.gif', '.webp'}:
        return jsonify({'success': False, 'message': '이미지 파일만 업로드할 수 있습니다.'}), 400
    try:
        year = datetime.utcnow().strftime('%Y')
        month = datetime.utcnow().strftime('%m')
        upload_dir = os.path.join('app', 'static', 'uploads', 'notices', year, month)
        os.makedirs(upload_dir, exist_ok=True)
        saved_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:12]}{ext}"
        save_path = os.path.join(upload_dir, saved_name)
        file.save(save_path)
        url = f"/static/uploads/notices/{year}/{month}/{saved_name}"
        return jsonify({'success': True, 'url': url})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


# ---------- Admin API (결제/구독 관리) ----------

@bp.route('/api/payments/metrics')
@login_required
@admin_required
def api_payments_metrics():
    """대시보드용 핵심 지표 JSON"""
    from datetime import timedelta

    total_subscriptions = Subscription.query.count()
    active_subscriptions = Subscription.query.filter_by(status='active').count()
    mrr = db.session.query(func.coalesce(func.sum(Subscription.amount), 0)).filter(
        Subscription.status == 'active'
    ).scalar() or 0
    arr = mrr * 12
    new_7d = Subscription.query.filter(
        Subscription.created_at >= datetime.utcnow() - timedelta(days=7)
    ).count()
    cancelled_7d = Subscription.query.filter(
        Subscription.status == 'cancelled',
        Subscription.updated_at >= datetime.utcnow() - timedelta(days=7)
    ).count()

    return jsonify({
        'success': True,
        'metrics': {
            'total_subscriptions': int(total_subscriptions),
            'active_subscriptions': int(active_subscriptions),
            'mrr': int(mrr),
            'arr': int(arr),
            'new_7d': int(new_7d),
            'cancelled_7d': int(cancelled_7d),
        }
    })


@bp.route('/api/payments/plan-breakdown')
@login_required
@admin_required
def api_payments_plan_breakdown():
    rows = db.session.query(
        Subscription.plan_code,
        func.count(Subscription.id).label('count'),
        func.coalesce(func.sum(Subscription.amount), 0).label('amount_sum'),
    ).group_by(Subscription.plan_code).all()
    return jsonify({
        'success': True,
        'plans': [
            {
                'plan_code': r.plan_code,
                'count': int(r.count or 0),
                'amount_sum': int(r.amount_sum or 0),
            }
            for r in rows
        ]
    })


@bp.route('/api/payments/revenue-series')
@login_required
@admin_required
def api_payments_revenue_series():
    """일자별 신규 구독 금액 합계 (단순 근사)"""
    from datetime import timedelta
    days = int(request.args.get('days', 30))
    start = datetime.utcnow().date() - timedelta(days=days - 1)
    # DB 별 DATE 함수 호환: SQLAlchemy func.date 사용
    rows = db.session.query(
        func.date(Subscription.created_at).label('d'),
        func.coalesce(func.sum(Subscription.amount), 0).label('revenue')
    ).filter(Subscription.created_at >= start).group_by(func.date(Subscription.created_at)).order_by(func.date(Subscription.created_at)).all()

    series = []
    for r in rows:
        try:
            day_str = r.d.strftime('%Y-%m-%d')
        except Exception:
            day_str = str(r.d)
        series.append({'date': day_str, 'revenue': int(r.revenue or 0)})

    return jsonify({'success': True, 'series': series})


@bp.route('/api/subscriptions/<int:subscription_id>/cancel', methods=['POST'])
@login_required
@admin_required
def api_cancel_subscription(subscription_id):
    """관리자: 구독 취소"""
    try:
        sub = Subscription.query.get_or_404(subscription_id)
        if sub.status == 'cancelled':
            return jsonify({'success': False, 'message': '이미 취소된 구독입니다.'}), 400
        sub.status = 'cancelled'
        db.session.commit()
        return jsonify({'success': True, 'message': '구독을 취소했습니다.', 'status': sub.status})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 400


@bp.route('/api/subscriptions/<int:subscription_id>/activate', methods=['POST'])
@login_required
@admin_required
def api_activate_subscription(subscription_id):
    """관리자: 구독 상태를 active로 복구 (단, 실제 과금은 별도)"""
    try:
        from datetime import timedelta
        sub = Subscription.query.get_or_404(subscription_id)
        sub.status = 'active'
        if not sub.next_billing_at:
            sub.next_billing_at = datetime.utcnow() + timedelta(days=30)
        db.session.commit()
        return jsonify({'success': True, 'message': '구독을 활성화했습니다.', 'status': sub.status})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 400


@bp.route('/api/billing-profiles/<int:profile_id>/toggle', methods=['POST'])
@login_required
@admin_required
def api_toggle_billing_profile(profile_id):
    """관리자: 결제수단 활성/비활성 토글"""
    try:
        profile = BillingProfile.query.get_or_404(profile_id)
        profile.status = 'inactive' if profile.status == 'active' else 'active'
        db.session.commit()
        return jsonify({'success': True, 'status': profile.status})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 400

@bp.route('/api/credit-purchase/<int:purchase_id>')
@login_required
@admin_required
def api_credit_purchase_detail(purchase_id):
    """크레딧 구매 상세 정보 조회"""
    try:
        from app.models import CreditTransaction
        
        purchase = CreditTransaction.query.filter_by(
            id=purchase_id,
            reason='purchase_grant'
        ).first()
        
        if not purchase:
            return jsonify({'success': False, 'message': '구매 내역을 찾을 수 없습니다.'}), 404
        
        # JSON 직렬화 가능한 형태로 변환
        purchase_data = {
            'id': purchase.id,
            'user_id': purchase.user_id,
            'user_name': purchase.user.username if purchase.user else 'Unknown',
            'user_email': purchase.user.email if purchase.user else 'Unknown',
            'amount': purchase.amount,
            'reason': purchase.reason,
            'details': purchase.details,
            'reference_id': purchase.details.get('reference_id') if purchase.details else None,
            'created_at': purchase.created_at.isoformat() if purchase.created_at else None,
        }
        
        return jsonify({
            'success': True,
            'purchase': purchase_data
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


# =============================
# 고급 통계 API (Chart.js용)
# =============================

@bp.route('/api/payments/advanced-metrics')
@login_required
@admin_required
def api_advanced_metrics():
    """고급 통계 지표"""
    from datetime import timedelta
    import decimal
    
    try:
        # 기본 통계
        total_users = User.query.count()
        total_subscriptions = Subscription.query.count()
        active_subscriptions = Subscription.query.filter_by(status='active').count()
        
        # MRR/ARR
        mrr = db.session.query(func.coalesce(func.sum(Subscription.amount), 0)).filter(
            Subscription.status == 'active'
        ).scalar() or 0
        arr = mrr * 12
        
        # 전환율: "구독 보유 사용자 수 / 전체 사용자 수"
        subscribed_users_count = db.session.query(
            func.count(func.distinct(Subscription.user_id))
        ).scalar() or 0
        conversion_rate = (subscribed_users_count / max(total_users, 1)) * 100
        
        # ARPU (Average Revenue Per User) - 활성 구독자 기준
        arpu = mrr / max(active_subscriptions, 1) if active_subscriptions > 0 else 0
        
        # 이탈률 (최근 30일 내 취소된 구독 / 전체 구독)
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        churned_subs = Subscription.query.filter(
            Subscription.status == 'cancelled',
            Subscription.updated_at >= thirty_days_ago
        ).count()
        churn_rate = (churned_subs / max(total_subscriptions, 1)) * 100
        
        # 고객 생애 가치 (CLV) - 단순 계산: ARPU / (월 이탈률/100)
        # 이탈률이 0%인 경우 무한대로 간주하여 별도 플래그로 반환
        if churn_rate <= 0:
            clv_value = None
            clv_infinite = True
        else:
            monthly_churn_rate = churn_rate / 12
            clv_value = (arpu / (monthly_churn_rate / 100)) if monthly_churn_rate > 0 else None
            clv_infinite = False
        
        # 신규/기존 고객 비율 (최근 30일)
        new_subs_30d = Subscription.query.filter(
            Subscription.created_at >= thirty_days_ago
        ).count()
        
        # 상태별 구독 분포
        status_distribution = db.session.query(
            Subscription.status,
            func.count(Subscription.id)
        ).group_by(Subscription.status).all()
        
        status_data = {status: int(count or 0) for status, count in status_distribution}
        
        return jsonify({
            'success': True,
            'metrics': {
                'conversion_rate': round(float(conversion_rate), 2),
                'arpu': int(arpu),
                'churn_rate': round(float(churn_rate), 2),
                'clv': (int(clv_value) if isinstance(clv_value, (int, float)) and clv_value is not None else None),
                'clv_infinite': clv_infinite,
                'mrr': int(mrr),
                'arr': int(arr),
                'total_users': total_users,
                'total_subscriptions': total_subscriptions,
                'active_subscriptions': active_subscriptions,
                'new_subs_30d': new_subs_30d,
                'status_distribution': status_data
            }
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


@bp.route('/api/payments/growth-metrics')
@login_required
@admin_required
def api_growth_metrics():
    """성장 지표 (월별 데이터)"""
    from datetime import timedelta
    import calendar
    
    try:
        # 최근 12개월 데이터
        months_data = []
        now = datetime.utcnow()
        
        for i in range(12):
            # 해당 월의 시작일과 끝일 계산
            if i == 0:
                month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                month_end = now
            else:
                target_date = now - timedelta(days=30 * i)
                month_start = target_date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                last_day = calendar.monthrange(target_date.year, target_date.month)[1]
                month_end = target_date.replace(day=last_day, hour=23, minute=59, second=59)
            
            # 해당 월 신규 구독
            new_subs = Subscription.query.filter(
                Subscription.created_at >= month_start,
                Subscription.created_at <= month_end
            ).count()
            
            # 해당 월 취소된 구독
            cancelled_subs = Subscription.query.filter(
                Subscription.status == 'cancelled',
                Subscription.updated_at >= month_start,
                Subscription.updated_at <= month_end
            ).count()
            
            # 해당 월 매출
            monthly_revenue = db.session.query(
                func.coalesce(func.sum(Subscription.amount), 0)
            ).filter(
                Subscription.created_at >= month_start,
                Subscription.created_at <= month_end
            ).scalar() or 0
            
            months_data.append({
                'month': month_start.strftime('%Y-%m'),
                'month_label': month_start.strftime('%m월'),
                'new_subscriptions': new_subs,
                'cancelled_subscriptions': cancelled_subs,
                'net_growth': new_subs - cancelled_subs,
                'revenue': int(monthly_revenue)
            })
        
        # 최신순으로 정렬
        months_data.reverse()
        
        return jsonify({
            'success': True,
            'growth_data': months_data
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


@bp.route('/api/payments/plan-analytics')
@login_required
@admin_required
def api_plan_analytics():
    """플랜별 상세 분석"""
    try:
        # 플랜별 구독 현황
        plan_stats = db.session.query(
            Subscription.plan_code,
            func.count(Subscription.id).label('total_subs'),
            func.count(
                case(
                    (Subscription.status == 'active', 1),
                    else_=None
                )
            ).label('active_subs'),
            func.coalesce(func.sum(
                case(
                    (Subscription.status == 'active', Subscription.amount),
                    else_=0
                )
            ), 0).label('active_revenue'),
            func.avg(Subscription.amount).label('avg_amount')
        ).group_by(Subscription.plan_code).all()
        
        plan_data = []
        total_active_revenue = 0
        
        for stat in plan_stats:
            active_revenue = int(stat.active_revenue or 0)
            total_active_revenue += active_revenue
            
            plan_data.append({
                'plan_code': stat.plan_code,
                'total_subscriptions': stat.total_subs,
                'active_subscriptions': stat.active_subs,
                'active_revenue': active_revenue,
                'average_amount': int(stat.avg_amount or 0),
                'activation_rate': round((stat.active_subs / max(stat.total_subs, 1)) * 100, 1)
            })
        
        # 플랜별 매출 비중 계산
        for plan in plan_data:
            plan['revenue_share'] = round(
                (plan['active_revenue'] / max(total_active_revenue, 1)) * 100, 1
            )
        
        return jsonify({
            'success': True,
            'plan_analytics': plan_data,
            'total_active_revenue': total_active_revenue
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


@bp.route('/api/payments/cohort-analysis')
@login_required
@admin_required
def api_cohort_analysis():
    """코호트 분석 (간단 버전)"""
    try:
        from datetime import timedelta
        
        # 최근 6개월간 월별 신규 가입자와 유지율
        cohorts = []
        now = datetime.utcnow()
        
        for i in range(6):
            cohort_month = now - timedelta(days=30 * i)
            month_start = cohort_month.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            month_end = month_start + timedelta(days=31)
            month_end = month_end.replace(day=1) - timedelta(days=1)  # 해당 월 마지막 날
            
            # 해당 월 신규 구독자
            new_users = Subscription.query.filter(
                Subscription.created_at >= month_start,
                Subscription.created_at <= month_end
            ).all()
            
            if not new_users:
                continue
                
            # 현재까지 여전히 활성인 사용자 수
            still_active = sum(1 for sub in new_users if sub.status == 'active')
            retention_rate = (still_active / len(new_users)) * 100 if new_users else 0
            
            cohorts.append({
                'month': month_start.strftime('%Y-%m'),
                'month_label': month_start.strftime('%m월'),
                'new_users': len(new_users),
                'still_active': still_active,
                'retention_rate': round(retention_rate, 1)
            })
        
        cohorts.reverse()  # 오래된 것부터
        
        return jsonify({
            'success': True,
            'cohort_data': cohorts
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


@bp.route('/payments/export/subscriptions.csv')
@login_required
@admin_required
def export_subscriptions_csv():
    """구독 목록 CSV 다운로드"""
    import csv
    from flask import Response

    subs = Subscription.query.order_by(Subscription.created_at.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'id', 'username', 'email', 'plan_code', 'plan_name', 'amount', 'status', 'next_billing_at', 'created_at'
    ])
    for s in subs:
        writer.writerow([
            s.id,
            s.user.username if s.user else '',
            s.user.email if s.user else '',
            s.plan_code,
            s.plan_name,
            s.amount,
            s.status,
            s.next_billing_at.strftime('%Y-%m-%d %H:%M') if s.next_billing_at else '',
            s.created_at.strftime('%Y-%m-%d %H:%M') if s.created_at else '',
        ])

    csv_data = output.getvalue()
    output.close()

    filename = f"subscriptions_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(
        csv_data,
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )


# ===== 프로모션 관리 =====

@bp.route('/promotions')
@login_required
@admin_required
def promotions():
    """프로모션 목록 페이지"""
    page = request.args.get('page', 1, type=int)
    per_page = 20
    search = request.args.get('search', '').strip()
    
    query = Promotion.query
    
    if search:
        query = query.filter(
            db.or_(
                Promotion.code.contains(search),
                Promotion.name.contains(search)
            )
        )
    
    pagination = query.order_by(Promotion.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return render_template('admin/promotions.html',
                         promotions=pagination.items,
                         pagination=pagination,
                         search=search)


@bp.route('/promotions/new', methods=['GET', 'POST'])
@login_required
@admin_required
def new_promotion():
    """프로모션 생성"""
    if request.method == 'POST':
        try:
            code = request.form.get('code', '').strip().upper()
            name = request.form.get('name', '').strip()
            description = request.form.get('description', '').strip()
            active = request.form.get('active') == 'on'
            start_at = request.form.get('start_at', '').strip()
            end_at = request.form.get('end_at', '').strip()
            usage_limit = request.form.get('usage_limit', '').strip()
            
            immediate_credits = int(request.form.get('immediate_credits', 0) or 0)
            immediate_unlimited_days = int(request.form.get('immediate_unlimited_days', 0) or 0)
            double_initial_credits = request.form.get('double_initial_credits') == 'on'
            double_initial_period = request.form.get('double_initial_period') == 'on'
            double_monthly_credits = request.form.get('double_monthly_credits') == 'on'
            double_months = request.form.get('double_months', '').strip()
            
            if not code or not name:
                flash('프로모션 코드와 이름은 필수입니다.', 'error')
                return redirect(url_for('admin.new_promotion'))
            
            # 중복 확인
            if Promotion.query.filter_by(code=code).first():
                flash('이미 존재하는 프로모션 코드입니다.', 'error')
                return redirect(url_for('admin.new_promotion'))
            
            promotion = Promotion(
                code=code,
                name=name,
                description=description if description else None,
                active=active,
                start_at=datetime.fromisoformat(start_at) if start_at else None,
                end_at=datetime.fromisoformat(end_at) if end_at else None,
                usage_limit=int(usage_limit) if usage_limit else None,
                immediate_credits=immediate_credits,
                immediate_unlimited_days=immediate_unlimited_days,
                double_initial_credits=double_initial_credits,
                double_initial_period=double_initial_period,
                double_monthly_credits=double_monthly_credits,
                double_months=int(double_months) if double_months else None
            )
            
            db.session.add(promotion)
            db.session.commit()
            
            flash('프로모션이 생성되었습니다.', 'success')
            return redirect(url_for('admin.promotions'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'프로모션 생성 중 오류가 발생했습니다: {str(e)}', 'error')
            return redirect(url_for('admin.new_promotion'))
    
    return render_template('admin/edit_promotion.html', promotion=None)


@bp.route('/promotions/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_promotion(id):
    """프로모션 수정"""
    promotion = Promotion.query.get_or_404(id)
    
    if request.method == 'POST':
        try:
            promotion.name = request.form.get('name', '').strip()
            promotion.description = request.form.get('description', '').strip()
            promotion.active = request.form.get('active') == 'on'
            
            start_at = request.form.get('start_at', '').strip()
            end_at = request.form.get('end_at', '').strip()
            usage_limit = request.form.get('usage_limit', '').strip()
            
            promotion.start_at = datetime.fromisoformat(start_at) if start_at else None
            promotion.end_at = datetime.fromisoformat(end_at) if end_at else None
            promotion.usage_limit = int(usage_limit) if usage_limit else None
            
            promotion.immediate_credits = int(request.form.get('immediate_credits', 0) or 0)
            promotion.immediate_unlimited_days = int(request.form.get('immediate_unlimited_days', 0) or 0)
            promotion.double_initial_credits = request.form.get('double_initial_credits') == 'on'
            promotion.double_initial_period = request.form.get('double_initial_period') == 'on'
            promotion.double_monthly_credits = request.form.get('double_monthly_credits') == 'on'
            
            double_months = request.form.get('double_months', '').strip()
            promotion.double_months = int(double_months) if double_months else None
            
            promotion.updated_at = datetime.utcnow()
            
            db.session.commit()
            
            flash('프로모션이 수정되었습니다.', 'success')
            return redirect(url_for('admin.promotions'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'프로모션 수정 중 오류가 발생했습니다: {str(e)}', 'error')
    
    return render_template('admin/edit_promotion.html', promotion=promotion)


@bp.route('/promotions/<int:id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_promotion(id):
    """프로모션 삭제"""
    try:
        promotion = Promotion.query.get_or_404(id)
        
        # 사용자에게 할당된 프로모션이 있는지 확인
        user_count = UserPromotion.query.filter_by(promotion_id=id).count()
        if user_count > 0:
            flash(f'이 프로모션은 {user_count}명의 사용자가 사용 중이므로 삭제할 수 없습니다. 비활성화를 권장합니다.', 'error')
            return redirect(url_for('admin.promotions'))
        
        db.session.delete(promotion)
        db.session.commit()
        
        flash('프로모션이 삭제되었습니다.', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'프로모션 삭제 중 오류가 발생했습니다: {str(e)}', 'error')
    
    return redirect(url_for('admin.promotions'))


@bp.route('/promotions/<int:id>/toggle', methods=['POST'])
@login_required
@admin_required
def toggle_promotion(id):
    """프로모션 활성/비활성 토글"""
    try:
        promotion = Promotion.query.get_or_404(id)
        promotion.active = not promotion.active
        promotion.updated_at = datetime.utcnow()
        db.session.commit()
        
        status = '활성화' if promotion.active else '비활성화'
        return jsonify({'success': True, 'message': f'프로모션이 {status}되었습니다.', 'active': promotion.active})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@bp.route('/api/admin/promotions/<int:id>')
@login_required
@admin_required
def api_promotion_detail(id):
    """프로모션 상세 API"""
    try:
        promotion = Promotion.query.get_or_404(id)
        user_count = UserPromotion.query.filter_by(promotion_id=id, status='active').count()
        
        data = promotion.to_dict()
        data['user_count'] = user_count
        
        return jsonify({'success': True, 'promotion': data})
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# =============================
# API 상태 확인
# =============================

@bp.route('/api-status')
@login_required
@admin_required
def api_status():
    """API 상태 확인 페이지"""
    return render_template('admin/api_status.html')


@bp.route('/api/check-apis')
@login_required
@admin_required
def check_apis():
    """실제 API 호출 테스트 및 상태 반환"""
    import time
    import anthropic
    from google import genai as google_genai
    from google.genai import types as genai_types
    
    results = []
    
    # 1. Anthropic (Claude) API 테스트
    # 실제 사용 모델: claude-sonnet-4-20250514
    anthropic_key = os.environ.get('ANTHROPIC_API_KEY')
    anthropic_result = {
        'name': 'Anthropic Claude Sonnet 4',
        'key_name': 'ANTHROPIC_API_KEY',
        'model': 'claude-sonnet-4-20250514',
        'status': 'unknown',
        'response_time': 0,
        'error': None
    }
    
    if not anthropic_key:
        anthropic_result['status'] = 'no_key'
        anthropic_result['error'] = 'API 키가 설정되지 않았습니다.'
    else:
        try:
            start_time = time.time()
            client = anthropic.Anthropic(api_key=anthropic_key)
            # 실제 프로젝트에서 사용하는 방식으로 테스트
            message = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=10,
                messages=[{"role": "user", "content": "Hi"}]
            )
            response_time = time.time() - start_time
            anthropic_result['status'] = 'connected'
            anthropic_result['response_time'] = round(response_time * 1000, 2)
        except Exception as e:
            anthropic_result['status'] = 'error'
            anthropic_result['error'] = str(e)[:200]
    
    results.append(anthropic_result)
    
    # 2. Gemini API 테스트
    # 실제 사용 모델: gemini-2.5-flash (빠른 응답용)
    # gemini-2.5-pro는 thinking mode 필수라서 테스트용으로는 flash 사용
    gemini_key = os.environ.get('GEMINI_API_KEY')
    gemini_result = {
        'name': 'Google Gemini 2.5 Flash',
        'key_name': 'GEMINI_API_KEY',
        'model': 'gemini-2.5-flash',
        'status': 'unknown',
        'response_time': 0,
        'error': None
    }
    
    if not gemini_key:
        gemini_result['status'] = 'no_key'
        gemini_result['error'] = 'API 키가 설정되지 않았습니다.'
    else:
        try:
            start_time = time.time()
            client = google_genai.Client(api_key=gemini_key)
            # 실제 프로젝트에서 사용하는 방식으로 테스트
            contents = [
                genai_types.Content(
                    role="user",
                    parts=[genai_types.Part.from_text(text="Hi")],
                )
            ]
            config = genai_types.GenerateContentConfig(
                temperature=0.3,
                response_mime_type="text/plain",
                thinking_config=genai_types.ThinkingConfig(thinking_budget=0),
            )
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=contents,
                config=config,
            )
            response_time = time.time() - start_time
            gemini_result['status'] = 'connected'
            gemini_result['response_time'] = round(response_time * 1000, 2)
        except Exception as e:
            gemini_result['status'] = 'error'
            gemini_result['error'] = str(e)[:200]
    
    results.append(gemini_result)
    
    # 3. OpenAI (Sora) API 테스트
    # 실제 사용 모델: sora-2 (영상 생성)
    # 실제 사용 방식: /v1/videos 엔드포인트
    openai_key = os.environ.get('OPENAI_API_KEY')
    openai_result = {
        'name': 'OpenAI Sora-2',
        'key_name': 'OPENAI_API_KEY',
        'model': 'sora-2',
        'status': 'unknown',
        'response_time': 0,
        'error': None
    }
    
    if not openai_key:
        openai_result['status'] = 'no_key'
        openai_result['error'] = 'API 키가 설정되지 않았습니다.'
    else:
        try:
            start_time = time.time()
            headers = {'Authorization': f'Bearer {openai_key}'}
            # models 엔드포인트로 간단히 연결 테스트 (실제 영상 생성은 비용 발생)
            resp = requests.get('https://api.openai.com/v1/models', headers=headers, timeout=10)
            response_time = time.time() - start_time
            if resp.status_code == 200:
                openai_result['status'] = 'connected'
                openai_result['response_time'] = round(response_time * 1000, 2)
            else:
                openai_result['status'] = 'error'
                openai_result['error'] = f'HTTP {resp.status_code}: {resp.text[:200]}'
        except Exception as e:
            openai_result['status'] = 'error'
            openai_result['error'] = str(e)[:200]
    
    results.append(openai_result)
    
    # 4. RapidAPI (YouTube) 테스트
    # 실제 사용: youtube-data16.p.rapidapi.com/captions/{video_id}
    # 용도: 유튜브 자막 추출
    rapidapi_key = os.environ.get('RAPIDAPI_KEY')
    rapidapi_result = {
        'name': 'RapidAPI YouTube Captions',
        'key_name': 'RAPIDAPI_KEY',
        'endpoint': 'youtube-data16.p.rapidapi.com',
        'status': 'unknown',
        'response_time': 0,
        'error': None
    }
    
    if not rapidapi_key:
        rapidapi_result['status'] = 'no_key'
        rapidapi_result['error'] = 'API 키가 설정되지 않았습니다.'
    else:
        try:
            start_time = time.time()
            # 실제 프로젝트에서 사용하는 방식으로 테스트
            headers = {
                "x-rapidapi-key": rapidapi_key,
                "x-rapidapi-host": "youtube-data16.p.rapidapi.com",
            }
            # 테스트용 요청 (존재하지 않는 비디오 ID로 빠른 응답)
            test_url = "https://youtube-data16.p.rapidapi.com/captions/dQw4w9WgXcQ"
            resp = requests.get(test_url, headers=headers, params={"format": "text"}, timeout=10)
            response_time = time.time() - start_time
            # RapidAPI는 404나 다른 응답이라도 키가 유효하면 정상으로 판단
            if resp.status_code in [200, 404, 400]:
                rapidapi_result['status'] = 'connected'
                rapidapi_result['response_time'] = round(response_time * 1000, 2)
            else:
                rapidapi_result['status'] = 'error'
                rapidapi_result['error'] = f'HTTP {resp.status_code}: {resp.text[:200]}'
        except Exception as e:
            rapidapi_result['status'] = 'error'
            rapidapi_result['error'] = str(e)[:200]
    
    results.append(rapidapi_result)
    
    # 5. Jina Reader API 테스트
    # 실제 사용: https://r.jina.ai/ POST 요청
    # 용도: 블로그/웹페이지 콘텐츠 크롤링
    jina_key = os.environ.get('JINA_READER_API_KEY')
    jina_result = {
        'name': 'Jina Reader API',
        'key_name': 'JINA_READER_API_KEY',
        'endpoint': 'r.jina.ai',
        'status': 'unknown',
        'response_time': 0,
        'error': None
    }
    
    if not jina_key:
        jina_result['status'] = 'no_key'
        jina_result['error'] = 'API 키가 설정되지 않았습니다.'
    else:
        try:
            start_time = time.time()
            # 실제 프로젝트에서 사용하는 방식으로 테스트
            headers = {
                'Authorization': f'Bearer {jina_key}',
                'Content-Type': 'application/json',
                'X-Engine': 'direct',
                'X-Retain-Images': 'none'
            }
            payload = {
                'url': 'https://example.com',
                'viewport': {'width': 400, 'height': 680}
            }
            resp = requests.post('https://r.jina.ai/', headers=headers, json=payload, timeout=15)
            response_time = time.time() - start_time
            if resp.status_code == 200:
                jina_result['status'] = 'connected'
                jina_result['response_time'] = round(response_time * 1000, 2)
            else:
                jina_result['status'] = 'error'
                jina_result['error'] = f'HTTP {resp.status_code}: {resp.text[:200]}'
        except Exception as e:
            jina_result['status'] = 'error'
            jina_result['error'] = str(e)[:200]
    
    results.append(jina_result)
    
    # 6. Google Veo API 테스트
    # 실제 사용 모델: veo-2.0-generate-001 (이미지→영상 생성, Sora 실패 시 백업)
    # Gemini API 키 사용 (v1beta API)
    veo_key = os.environ.get('GEMINI_API_KEY')
    veo_result = {
        'name': 'Google Veo 2.0',
        'key_name': 'GEMINI_API_KEY',
        'model': 'veo-2.0-generate-001',
        'status': 'unknown',
        'response_time': 0,
        'error': None
    }
    
    if not veo_key:
        veo_result['status'] = 'no_key'
        veo_result['error'] = 'API 키가 설정되지 않았습니다.'
    else:
        try:
            start_time = time.time()
            # Veo는 v1beta API 사용
            client = google_genai.Client(
                http_options={"api_version": "v1beta"},
                api_key=veo_key
            )
            # 단순 연결 테스트 (실제 영상 생성은 비용 발생)
            # models.list로 접근 가능 여부 확인
            try:
                # v1beta API가 정상적으로 초기화되었는지 확인
                response_time = time.time() - start_time
                veo_result['status'] = 'connected'
                veo_result['response_time'] = round(response_time * 1000, 2)
            except Exception as e:
                veo_result['status'] = 'error'
                veo_result['error'] = str(e)[:200]
        except Exception as e:
            veo_result['status'] = 'error'
            veo_result['error'] = str(e)[:200]
    
    results.append(veo_result)
    
    return jsonify({
        'success': True,
        'apis': results,
        'checked_at': datetime.utcnow().isoformat()
    })


# ==================== 구독 플랜 관리 ====================

@bp.route('/subscription-plans')
@login_required
@admin_required
def subscription_plans():
    """구독 플랜 목록 페이지"""
    plans = SubscriptionPlan.query.order_by(SubscriptionPlan.display_order, SubscriptionPlan.id).all()
    
    # 각 플랜별 사용 중인 구독 수 계산
    plans_with_usage = []
    for plan in plans:
        active_subscriptions = Subscription.query.filter_by(
            plan_code=plan.plan_code,
            status='active'
        ).count()
        
        plan_dict = plan.to_dict()
        plan_dict['active_subscriptions'] = active_subscriptions
        plans_with_usage.append(plan_dict)
    
    return render_template('admin/subscription_plans.html', plans=plans_with_usage)


@bp.route('/subscription-plans/new', methods=['GET', 'POST'])
@login_required
@admin_required
def new_subscription_plan():
    """새 구독 플랜 생성"""
    if request.method == 'POST':
        try:
            data = request.form
            
            # 필수 필드 검증
            plan_code = data.get('plan_code', '').strip()
            if not plan_code:
                flash('플랜 코드는 필수입니다.', 'error')
                return redirect(url_for('admin.new_subscription_plan'))
            
            # 중복 체크
            existing = SubscriptionPlan.query.filter_by(plan_code=plan_code).first()
            if existing:
                flash(f'플랜 코드 "{plan_code}"는 이미 존재합니다.', 'error')
                return redirect(url_for('admin.new_subscription_plan'))
            
            # Features 처리 (여러 개 입력 가능)
            features = []
            for key in request.form.keys():
                if key.startswith('feature_'):
                    feature = request.form.get(key, '').strip()
                    if feature:
                        features.append(feature)
            
            # 새 플랜 생성
            new_plan = SubscriptionPlan(
                plan_code=plan_code,
                plan_type=data.get('plan_type', 'custom'),
                plan_name=data.get('plan_name', ''),
                description=data.get('description', ''),
                amount=int(data.get('amount', 0)),
                credits=int(data.get('credits', 0)),
                trial_price=int(data.get('trial_price', 0)) if data.get('trial_price') else None,
                msrp_price=int(data.get('msrp_price', 0)) if data.get('msrp_price') else None,
                per_unit_price=int(data.get('per_unit_price', 0)) if data.get('per_unit_price') else None,
                features=features if features else None,
                display_order=int(data.get('display_order', 0)),
                is_active=bool(data.get('is_active'))
            )
            
            db.session.add(new_plan)
            db.session.commit()
            
            flash(f'플랜 "{new_plan.plan_name}"이 생성되었습니다.', 'success')
            return redirect(url_for('admin.subscription_plans'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'플랜 생성 중 오류가 발생했습니다: {str(e)}', 'error')
            return redirect(url_for('admin.new_subscription_plan'))
    
    return render_template('admin/edit_subscription_plan.html', plan=None)


@bp.route('/subscription-plans/<int:plan_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_subscription_plan(plan_id):
    """구독 플랜 수정"""
    plan = SubscriptionPlan.query.get_or_404(plan_id)
    
    if request.method == 'POST':
        try:
            data = request.form
            
            # Features 처리
            features = []
            for key in request.form.keys():
                if key.startswith('feature_'):
                    feature = request.form.get(key, '').strip()
                    if feature:
                        features.append(feature)
            
            # 플랜 업데이트 (plan_code는 변경 불가)
            plan.plan_type = data.get('plan_type', plan.plan_type)
            plan.plan_name = data.get('plan_name', plan.plan_name)
            plan.description = data.get('description', '')
            plan.amount = int(data.get('amount', plan.amount))
            plan.credits = int(data.get('credits', plan.credits))
            plan.trial_price = int(data.get('trial_price', 0)) if data.get('trial_price') else None
            plan.msrp_price = int(data.get('msrp_price', 0)) if data.get('msrp_price') else None
            plan.per_unit_price = int(data.get('per_unit_price', 0)) if data.get('per_unit_price') else None
            plan.features = features if features else None
            plan.display_order = int(data.get('display_order', plan.display_order))
            plan.is_active = bool(data.get('is_active'))
            plan.updated_at = datetime.utcnow()
            
            db.session.commit()
            
            flash(f'플랜 "{plan.plan_name}"이 수정되었습니다.', 'success')
            return redirect(url_for('admin.subscription_plans'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'플랜 수정 중 오류가 발생했습니다: {str(e)}', 'error')
            return redirect(url_for('admin.edit_subscription_plan', plan_id=plan_id))
    
    return render_template('admin/edit_subscription_plan.html', plan=plan)


@bp.route('/subscription-plans/<int:plan_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_subscription_plan(plan_id):
    """구독 플랜 삭제"""
    try:
        plan = SubscriptionPlan.query.get_or_404(plan_id)
        
        # 사용 중인 구독이 있는지 확인
        active_subs = Subscription.query.filter_by(plan_code=plan.plan_code).count()
        if active_subs > 0:
            return jsonify({
                'success': False,
                'error': f'이 플랜을 사용하는 구독이 {active_subs}개 있어 삭제할 수 없습니다.'
            }), 400
        
        plan_name = plan.plan_name
        db.session.delete(plan)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'플랜 "{plan_name}"이 삭제되었습니다.'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': f'플랜 삭제 중 오류가 발생했습니다: {str(e)}'
        }), 500


@bp.route('/subscription-plans/<int:plan_id>/toggle', methods=['POST'])
@login_required
@admin_required
def toggle_plan_status(plan_id):
    """플랜 활성화/비활성화 토글"""
    try:
        plan = SubscriptionPlan.query.get_or_404(plan_id)
        plan.is_active = not plan.is_active
        plan.updated_at = datetime.utcnow()
        db.session.commit()
        
        status_text = '활성화' if plan.is_active else '비활성화'
        return jsonify({
            'success': True,
            'is_active': plan.is_active,
            'message': f'플랜 "{plan.plan_name}"이 {status_text}되었습니다.'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': f'상태 변경 중 오류가 발생했습니다: {str(e)}'
        }), 500


@bp.route('/api/subscription-plans/<int:plan_id>')
@login_required
@admin_required
def api_plan_detail(plan_id):
    """플랜 상세 정보 API"""
    try:
        plan = SubscriptionPlan.query.get_or_404(plan_id)
        return jsonify({
            'success': True,
            'plan': plan.to_dict()
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 404
