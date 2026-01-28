from flask import render_template, request, redirect, url_for, flash, session, jsonify, current_app, make_response
from flask_login import login_user, logout_user, login_required, current_user
from app.auth import bp
from app.models import User, SystemSetting, CreditTransaction, EmailVerificationToken, CreditBucket, PasswordResetToken
from app.models import Subscription, BillingProfile
from app import db
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import secrets
import os
import logging
from app.utils.email_verification import send_verification_email, send_password_reset_email, send_username_reminder_email
from app.utils.credits import get_available_credits

logger = logging.getLogger(__name__)

@bp.route('/login', methods=['GET', 'POST'])
def login():
    """로그인 페이지"""
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        # 'remember' 체크박스 안전 처리
        remember_raw = request.form.get('remember')
        remember = True if str(remember_raw).lower() in ('1', 'true', 'on', 'y', 'yes') else False
        
        if not username or not password:
            flash('ID와 비밀번호를 입력해주세요.', 'error')
            return render_template('auth/login.html')
        
        user = User.query.filter_by(username=username, is_active=True).first()
        
        if user and check_password_hash(user.password_hash, password):
            # 이메일 인증 여부 확인: 비밀번호가 존재하고 미인증이면 인증 메일 재발송
            if getattr(user, 'password_hash', None) and not getattr(user, 'is_email_verified', False):
                try:
                    # 기존 토큰 제거 후 새 토큰 발급(24시간 유효)
                    try:
                        EmailVerificationToken.query.filter_by(user_id=user.id).delete()
                    except Exception:
                        pass
                    token = secrets.token_urlsafe(32)
                    expires_at = datetime.utcnow() + timedelta(hours=24)
                    evt = EmailVerificationToken(user_id=user.id, token=token, expires_at=expires_at)
                    db.session.add(evt)
                    db.session.commit()

                    verification_url = url_for('auth.verify_email', token=token, _external=True)
                    send_ok = send_verification_email(user.email, verification_url)

                    if send_ok:
                        # 중앙 팝업으로 안내
                        flash('인증 메일을 재발송했습니다. 메일함(스팸함 포함)을 확인해 주세요.', 'modal')
                    else:
                        flash('이메일 재발송에 실패했습니다. 잠시 후 다시 시도해 주세요.', 'error')
                except Exception:
                    db.session.rollback()
                    flash('이메일 재발송 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.', 'error')
                return render_template('auth/login.html')
            # 승인 여부 확인
            if user.approval_status != 'approved':
                if user.approval_status == 'pending':
                    flash('아직 승인 대기 중입니다. 관리자 승인 후 이용 가능합니다.', 'warning')
                else:
                    flash('승인이 거부된 계정입니다. 문의해주세요.', 'error')
                return render_template('auth/login.html')
            
            # Flask-Login으로 사용자 로그인
            login_user(user, remember=remember)
            
            # 세션에 추가 정보 저장 (하위 호환성)
            session['user_id'] = user.id
            session['username'] = user.username
            session['is_admin'] = user.is_admin
            
            flash(f'환영합니다, {user.username}님!', 'success')
            
            # 리다이렉트 URL 처리
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            return redirect(url_for('main.index'))
        else:
            flash('잘못된 ID 또는 비밀번호입니다.', 'error')
    
    return render_template('auth/login.html')

@bp.route('/register', methods=['GET', 'POST'])
def register():
    """회원가입 페이지"""
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        password_confirm = request.form.get('password_confirm') or request.form.get('confirm_password')
        full_name = request.form.get('full_name')
        invite_code = request.form.get('invite_code', '').strip()
        promo_code = request.form.get('promo_code', '').strip()
        business_card = request.files.get('business_card')
        
        # 입력 값 검증
        if not all([username, email, password, password_confirm]):
            flash('모든 필수 항목을 입력해주세요.', 'error')
            return render_template('auth/register.html')
        
        if password != password_confirm:
            flash('비밀번호가 일치하지 않습니다.', 'error')
            return render_template('auth/register.html')
        
        if len(password) < 6:
            flash('비밀번호는 최소 6자 이상이어야 합니다.', 'error')
            return render_template('auth/register.html')
        
        # 초대코드 검증 (필수)
        valid_invite_code = "SSOKAI_SUCCESS_JOIN_1205987"
        approval_status = 'approved'
        business_card_path = None
        
        # 초대코드가 없으면 가입 불가
        if not invite_code:
            flash('초대코드를 입력해주세요.', 'error')
            return render_template('auth/register.html')
        
        # 초대코드 검증
        if invite_code != valid_invite_code:
            flash('잘못된 초대코드입니다.', 'error')
            return render_template('auth/register.html')
        
        # 초대코드가 올바르면 승인 상태로 설정
        approval_status = 'approved'
        
        # 명함 업로드 처리 (선택사항)
        if business_card:
            if business_card.filename and business_card.filename.lower().endswith(('.png', '.jpg', '.jpeg')):
                filename = secure_filename(f"{username}_{business_card.filename}")
                upload_dir = os.path.join('app', 'static', 'business_cards')
                os.makedirs(upload_dir, exist_ok=True)
                business_card_path = os.path.join(upload_dir, filename)
                business_card.save(business_card_path)
                business_card_path = f'/static/business_cards/{filename}'
            else:
                flash('명함은 PNG, JPG 파일만 업로드 가능합니다.', 'error')
                return render_template('auth/register.html')
        
        # 중복 확인
        if User.query.filter_by(username=username).first():
            flash('이미 사용 중인 ID입니다.', 'error')
            return render_template('auth/register.html')
        
        if User.query.filter_by(email=email).first():
            flash('이미 사용 중인 이메일입니다.', 'error')
            return render_template('auth/register.html')
        
        try:
            # 새 사용자 생성
            user = User(
                username=username,
                email=email,
                password_hash=generate_password_hash(password),
                full_name=full_name or username,
                approval_status=approval_status,
                business_card_path=business_card_path
            )
            
            db.session.add(user)
            db.session.flush()  # user.id 확보

            # 이메일 인증 토큰 생성 (24시간 유효)
            try:
                EmailVerificationToken.query.filter_by(user_id=user.id).delete()
            except Exception:
                pass
            token = secrets.token_urlsafe(32)
            expires_at = datetime.utcnow() + timedelta(hours=24)
            evt = EmailVerificationToken(user_id=user.id, token=token, expires_at=expires_at)
            db.session.add(evt)

            # 승인된 사용자에게만 기본 크래딧 지급
            if approval_status == 'approved':
                try:
                    setting = SystemSetting.query.filter_by(key='default_signup_credits').first()
                    default_credits = int(setting.value) if setting else 5
                except Exception:
                    default_credits = 5

                if default_credits > 0:
                    # 버킷으로 지급하여 30일 만료 반영
                    from app.utils.credits import add_credit_bucket
                    add_credit_bucket(
                        user_id=user.id,
                        amount=float(default_credits),
                        source='signup_bonus',
                        reference_id=None,
                        days_valid=30,
                        transaction_reason='signup_bonus',
                        transaction_details={'source': 'registration'}
                    )
            
            # 프로모션 코드 적용 (승인 상태와 무관하게 적용 가능)
            if promo_code:
                from app.utils.promotions import get_active_promotion, apply_promotion_to_user
                
                try:
                    promotion = get_active_promotion(promo_code)
                    if promotion:
                        success, message, benefits = apply_promotion_to_user(
                            user_id=user.id,
                            promotion_id=promotion.id,
                            code=promo_code
                        )
                        if success:
                            logger.info(f"회원가입 시 프로모션 적용 성공: user={user.id}, code={promo_code}, benefits={benefits}")
                            flash(f'프로모션 "{promotion.name}"이 적용되었습니다!', 'success')
                            
                            # 혜택 내역 알림
                            if benefits.get('immediate_credits'):
                                flash(f'즉시 크레딧 {benefits["immediate_credits"]}개가 지급되었습니다!', 'info')
                            if benefits.get('unlimited_days'):
                                flash(f'{benefits["unlimited_days"]}일간 무제한 이용권이 부여되었습니다!', 'info')
                        else:
                            logger.warning(f"회원가입 시 프로모션 적용 실패: user={user.id}, code={promo_code}, message={message}")
                            flash(f'프로모션 적용 실패: {message}', 'warning')
                    else:
                        logger.warning(f"유효하지 않은 프로모션 코드: {promo_code}")
                        flash('유효하지 않거나 만료된 프로모션 코드입니다.', 'warning')
                except Exception as e:
                    logger.error(f"회원가입 시 프로모션 적용 오류: {e}", exc_info=True)
                    flash('프로모션 코드 처리 중 오류가 발생했습니다. 가입은 완료되었습니다.', 'warning')

            db.session.commit()
            
            # 인증 메일 발송
            try:
                verification_url = url_for('auth.verify_email', token=token, _external=True)
                send_ok = send_verification_email(user.email, verification_url)
                if send_ok:
                    flash('이메일 인증 링크를 전송했습니다. 메일함(스팸함 포함)을 확인해 주세요.', 'success')
                else:
                    flash('회원가입은 완료되었으나 이메일 발송에 실패했습니다. 잠시 후 다시 시도해 주세요.', 'warning')
            except Exception:
                flash('회원가입은 완료되었으나 이메일 발송 중 오류가 발생했습니다.', 'warning')
            
            if approval_status != 'approved':
                flash('관리자 승인 후 이용 가능합니다.', 'info')
            
            return redirect(url_for('auth.login'))
            
        except Exception as e:
            db.session.rollback()
            flash('회원가입 중 오류가 발생했습니다.', 'error')
    
    return render_template('auth/register.html')

@bp.route('/verify-email/<token>')
def verify_email(token):
    """이메일 인증 링크 처리"""
    if not token:
        flash('유효하지 않은 인증 링크입니다.', 'error')
        return redirect(url_for('auth.login'))
    try:
        evt = EmailVerificationToken.query.filter_by(token=token).first()
        if not evt:
            flash('존재하지 않거나 이미 사용된 인증 링크입니다.', 'error')
            return redirect(url_for('auth.login'))
        if evt.expires_at and evt.expires_at < datetime.utcnow():
            # 만료된 토큰은 제거
            try:
                db.session.delete(evt)
                db.session.commit()
            except Exception:
                db.session.rollback()
            flash('인증 링크가 만료되었습니다. 다시 인증 메일을 요청해 주세요.', 'error')
            return redirect(url_for('auth.login'))

        user = User.query.get(evt.user_id)
        if not user:
            flash('인증 처리 중 오류가 발생했습니다.', 'error')
            return redirect(url_for('auth.login'))

        # 이메일 인증 완료 처리
        try:
            user.is_email_verified = True
            # 동일 사용자 토큰 정리
            EmailVerificationToken.query.filter_by(user_id=user.id).delete()
            db.session.commit()
        except Exception:
            db.session.rollback()
            flash('인증 처리에 실패했습니다. 잠시 후 다시 시도해 주세요.', 'error')
            return redirect(url_for('auth.login'))

        if user.approval_status != 'approved':
            flash('이메일 인증이 완료되었습니다. 관리자 승인 후 이용 가능합니다.', 'success')
        else:
            flash('이메일 인증이 완료되었습니다. 이제 로그인하실 수 있습니다.', 'success')
        return redirect(url_for('auth.login'))
    except Exception:
        flash('인증 처리 중 오류가 발생했습니다.', 'error')
        return redirect(url_for('auth.login'))

@bp.route('/logout')
def logout():
    """로그아웃"""
    # Flask-Login 세션 로그아웃
    logout_user()

    # 서버 세션 비우기
    session.clear()

    # 응답 생성 (쿠키 강제 삭제 포함)
    response = make_response(redirect(url_for('main.index')))

    try:
        # Remember me 쿠키 강제 삭제
        remember_cookie_name = current_app.config.get('REMEMBER_COOKIE_NAME', 'remember_token')
        remember_cookie_domain = current_app.config.get('REMEMBER_COOKIE_DOMAIN', current_app.config.get('SESSION_COOKIE_DOMAIN'))
        remember_cookie_path = current_app.config.get('REMEMBER_COOKIE_PATH', '/')
        response.delete_cookie(remember_cookie_name, domain=remember_cookie_domain, path=remember_cookie_path)

        # 세션 쿠키도 정리 (필수는 아님)
        session_cookie_name = current_app.config.get('SESSION_COOKIE_NAME', 'session')
        session_cookie_domain = current_app.config.get('SESSION_COOKIE_DOMAIN')
        session_cookie_path = current_app.config.get('SESSION_COOKIE_PATH', '/')
        response.delete_cookie(session_cookie_name, domain=session_cookie_domain, path=session_cookie_path)
    except Exception:
        # 쿠키 삭제 실패는 무시 (플랫폼/도메인에 따라 차이 가능)
        pass

    flash('로그아웃되었습니다.', 'info')
    return response

@bp.route('/profile')
@login_required
def profile():
    """프로필 페이지"""
    # 관계형 데이터의 개수를 미리 계산
    ai_sessions_count = len(current_user.ai_sessions) if hasattr(current_user, 'ai_sessions') and current_user.ai_sessions else 0
    ai_contents_count = len(current_user.ai_contents) if hasattr(current_user, 'ai_contents') and current_user.ai_contents else 0
    posts_count = current_user.posts.count() if hasattr(current_user, 'posts') else 0
    comments_count = current_user.comments.count() if hasattr(current_user, 'comments') else 0
    
    # 현재 활성 구독 정보 (가장 최근 생성 기준)
    current_subscription = None
    try:
        current_subscription = Subscription.query.filter_by(user_id=current_user.id).order_by(Subscription.created_at.desc()).first()
    except Exception:
        current_subscription = None

    # 크레딧 정보 추가 (버킷 기준으로 동기화)
    user_credits = get_available_credits(current_user.id, auto_commit=True)

    return render_template('auth/profile.html', 
                         user=current_user,
                         ai_sessions_count=ai_sessions_count,
                         ai_contents_count=ai_contents_count,
                         posts_count=posts_count,
                         comments_count=comments_count,
                         current_subscription=current_subscription,
                         user_credits=user_credits)

@bp.route('/profile/edit', methods=['GET', 'POST'])
@login_required
def edit_profile():
    """프로필 수정"""
    if request.method == 'POST':
        full_name = request.form.get('full_name')
        email = request.form.get('email')
        bio = request.form.get('bio')
        
        # 이메일 중복 확인 (자신 제외)
        existing_user = User.query.filter(
            User.email == email,
            User.id != current_user.id
        ).first()
        
        if existing_user:
            flash('이미 사용 중인 이메일입니다.', 'error')
            return render_template('auth/edit_profile.html', user=current_user)
        
        try:
            current_user.full_name = full_name
            current_user.email = email
            current_user.bio = bio
            
            db.session.commit()
            flash('프로필이 업데이트되었습니다.', 'success')
            return redirect(url_for('auth.profile'))
            
        except Exception as e:
            db.session.rollback()
            flash('프로필 업데이트 중 오류가 발생했습니다.', 'error')
    
    return render_template('auth/edit_profile.html', user=current_user)

@bp.route('/profile/change-password', methods=['POST'])
@login_required
def change_password():
    """비밀번호 변경"""
    current_password = request.form.get('current_password', '')
    new_password = request.form.get('new_password', '')
    confirm_password = request.form.get('confirm_password', '')

    # 입력값 검증
    if not current_password or not new_password or not confirm_password:
        flash('현재 비밀번호와 새 비밀번호를 모두 입력해주세요.', 'error')
        return redirect(url_for('auth.edit_profile'))

    if not check_password_hash(current_user.password_hash, current_password):
        flash('현재 비밀번호가 올바르지 않습니다.', 'error')
        return redirect(url_for('auth.edit_profile'))

    if len(new_password) < 6:
        flash('새 비밀번호는 최소 6자 이상이어야 합니다.', 'error')
        return redirect(url_for('auth.edit_profile'))

    if new_password != confirm_password:
        flash('새 비밀번호와 비밀번호 확인이 일치하지 않습니다.', 'error')
        return redirect(url_for('auth.edit_profile'))

    # 동일 비밀번호 방지
    if check_password_hash(current_user.password_hash, new_password):
        flash('현재 비밀번호와 동일한 비밀번호로 변경할 수 없습니다.', 'error')
        return redirect(url_for('auth.edit_profile'))

    try:
        current_user.password_hash = generate_password_hash(new_password)
        db.session.commit()
        flash('비밀번호가 변경되었습니다.', 'success')
    except Exception:
        db.session.rollback()
        flash('비밀번호 변경 중 오류가 발생했습니다.', 'error')

    return redirect(url_for('auth.edit_profile'))

@bp.route('/api/check-username')
def check_username():
    """ID 중복 확인 API"""
    username = request.args.get('username')
    if not username:
        return jsonify({'available': False, 'message': 'ID를 입력해주세요.'})
    
    user = User.query.filter_by(username=username).first()
    if user:
        return jsonify({'available': False, 'message': '이미 사용 중인 ID입니다.'})
    
    return jsonify({'available': True, 'message': '사용 가능한 ID입니다.'})

@bp.route('/api/check-email')
def check_email():
    """이메일 중복 확인 API"""
    email = request.args.get('email')
    if not email:
        return jsonify({'available': False, 'message': '이메일을 입력해주세요.'})
    
    user = User.query.filter_by(email=email).first()
    if user:
        return jsonify({'available': False, 'message': '이미 사용 중인 이메일입니다.'})
    
    return jsonify({'available': True, 'message': '사용 가능한 이메일입니다.'})

@bp.route('/api/credit-history')
@login_required
def get_credit_history():
    """사용자의 크레딧 거래 내역 조회"""
    try:
        # 크레딧 트랜잭션 조회 (최근 100건)
        transactions = CreditTransaction.query.filter_by(
            user_id=current_user.id
        ).order_by(CreditTransaction.created_at.desc()).limit(100).all()
        
        # 크레딧 버킷 조회 (활성 버킷)
        buckets = CreditBucket.query.filter_by(
            user_id=current_user.id
        ).order_by(CreditBucket.created_at.desc()).all()
        
        # 현재 보유 크레딧
        available_credits = get_available_credits(current_user.id, auto_commit=True)
        
        # 트랜잭션 데이터 변환
        transaction_list = []
        for tx in transactions:
            # reason에 따른 한글 설명
            reason_map = {
                # 지급
                'signup_bonus': '가입 보너스',
                'approval_bonus': '승인 보너스',
                'admin_grant': '관리자 지급',
                'purchase_grant': '크레딧 구매',
                'subscription_grant': '구독 지급',
                'subscription_first_month_bonus': '구독 첫 달 보너스',
                'subscription_renewal_grant': '구독 갱신',
                'subscription_upgrade_grant': '플랜 업그레이드',
                'promotion_immediate_grant': '프로모션 즉시 지급',
                # 사용 (details.feature로 상세 구분)
                'usage': '사용',
            }
            
            reason_text = reason_map.get(tx.reason, tx.reason)
            
            # details에서 추가 정보 추출
            detail_text = ''
            if tx.details:
                if isinstance(tx.details, dict):
                    # usage인 경우 details.feature로 상세 항목 판별
                    feature = tx.details.get('feature', '')
                    content_id = tx.details.get('content_id', '')
                    promotion_code = tx.details.get('promotion_code', '')
                    promotion_name = tx.details.get('promotion_name', '')
                    
                    # feature별 상세 텍스트 매핑
                    feature_map = {
                        'ai_writer_generate': '블로그 글 생성',
                        'ai_writer_generate_or_regenerate': '블로그 글 생성',
                        'image_regeneration': '이미지 재생성',
                        'gif_generation': 'GIF 생성',
                    }
                    
                    if feature:
                        detail_text = feature_map.get(feature, feature)
                        if content_id:
                            detail_text += f' (콘텐츠 #{content_id})'
                    elif promotion_code or promotion_name:
                        # 프로모션 정보 표시
                        if promotion_name:
                            detail_text = f'{promotion_name}'
                            if promotion_code:
                                detail_text += f' (코드: {promotion_code})'
                        else:
                            detail_text = f'프로모션 코드: {promotion_code}'
                    elif 'note' in tx.details:
                        detail_text = tx.details['note']
                    elif 'content_id' in tx.details:
                        detail_text = f'콘텐츠 #{content_id}'
            
            transaction_list.append({
                'id': tx.id,
                'amount': float(tx.amount),
                'reason': tx.reason,
                'reason_text': reason_text,
                'detail_text': detail_text,
                'created_at': tx.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                'admin_id': tx.admin_id
            })
        
        # 버킷 데이터 변환
        bucket_list = []
        now = datetime.utcnow()
        for bucket in buckets:
            remaining = max(0.0, float(bucket.amount_total or 0.0) - float(bucket.amount_used or 0.0))
            is_expired = bucket.expires_at <= now if bucket.expires_at else False
            
            source_map = {
                'purchase': '단건 구매',
                'subscription': '구독',
                'subscription_renewal': '구독 갱신',
                'admin_grant': '관리자 지급',
                'signup_bonus': '가입 보너스',
                'promotion': '프로모션',
                'promotion_immediate': '프로모션 즉시 지급',
            }
            
            bucket_list.append({
                'id': bucket.id,
                'source': source_map.get(bucket.source, bucket.source),
                'amount_total': float(bucket.amount_total),
                'amount_used': float(bucket.amount_used),
                'remaining': remaining,
                'expires_at': bucket.expires_at.strftime('%Y-%m-%d %H:%M:%S') if bucket.expires_at else None,
                'status': bucket.status,
                'is_expired': is_expired,
                'created_at': bucket.created_at.strftime('%Y-%m-%d %H:%M:%S')
            })
        
        return jsonify({
            'success': True,
            'available_credits': available_credits,
            'transactions': transaction_list,
            'buckets': bucket_list
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """비밀번호 찾기 페이지"""
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        
        if not email:
            flash('이메일을 입력해주세요.', 'error')
            return render_template('auth/forgot_password.html')
        
        # 사용자 조회
        user = User.query.filter_by(email=email, is_active=True).first()
        
        # 보안을 위해 사용자 존재 여부와 관계없이 동일한 메시지 표시
        if user:
            try:
                # 기존 토큰 제거
                PasswordResetToken.query.filter_by(user_id=user.id).delete()
                
                # 새 토큰 생성 (1시간 유효)
                token = secrets.token_urlsafe(32)
                expires_at = datetime.utcnow() + timedelta(hours=1)
                reset_token = PasswordResetToken(
                    user_id=user.id,
                    token=token,
                    expires_at=expires_at
                )
                db.session.add(reset_token)
                db.session.commit()
                
                # 비밀번호 재설정 이메일 발송
                reset_url = url_for('auth.reset_password', token=token, _external=True)
                send_ok = send_password_reset_email(user.email, reset_url)
                
                if not send_ok:
                    logger.error(f"비밀번호 재설정 이메일 발송 실패: {user.email}")
            except Exception as e:
                db.session.rollback()
                logger.error(f"비밀번호 재설정 토큰 생성 오류: {e}", exc_info=True)
        
        # 보안을 위해 항상 성공 메시지 표시
        flash('비밀번호 재설정 링크가 이메일로 전송되었습니다. 메일함을 확인해주세요.', 'success')
        return redirect(url_for('auth.login'))
    
    return render_template('auth/forgot_password.html')


@bp.route('/forgot-username', methods=['GET', 'POST'])
def forgot_username():
    """아이디(로그인 ID) 찾기 페이지"""
    if request.method == 'POST':
        email = request.form.get('email', '').strip()

        if not email:
            flash('이메일을 입력해주세요.', 'error')
            return render_template('auth/forgot_username.html')

        # 사용자 조회
        user = User.query.filter_by(email=email, is_active=True).first()

        # 보안을 위해 사용자 존재 여부와 관계없이 동일한 메시지 표시
        if user:
            try:
                send_ok = send_username_reminder_email(user.email, user.username)
                if not send_ok:
                    logger.error(f"아이디 안내 이메일 발송 실패: {user.email}")
            except Exception as e:
                logger.error(f"아이디 안내 이메일 발송 오류: {e}", exc_info=True)

        flash('아이디 안내 메일이 전송되었습니다. 메일함(스팸함 포함)을 확인해주세요.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/forgot_username.html')


@bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    """비밀번호 재설정 페이지"""
    if not token:
        flash('유효하지 않은 링크입니다.', 'error')
        return redirect(url_for('auth.login'))
    
    # 토큰 조회
    reset_token = PasswordResetToken.query.filter_by(token=token).first()
    
    if not reset_token:
        flash('존재하지 않거나 이미 사용된 링크입니다.', 'error')
        return redirect(url_for('auth.login'))
    
    # 토큰 만료 확인
    if reset_token.expires_at < datetime.utcnow():
        try:
            db.session.delete(reset_token)
            db.session.commit()
        except Exception:
            db.session.rollback()
        flash('링크가 만료되었습니다. 다시 비밀번호 재설정을 요청해주세요.', 'error')
        return redirect(url_for('auth.forgot_password'))
    
    # 사용자 조회
    user = User.query.get(reset_token.user_id)
    if not user or not user.is_active:
        flash('유효하지 않은 사용자입니다.', 'error')
        return redirect(url_for('auth.login'))
    
    if request.method == 'POST':
        new_password = request.form.get('new_password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        # 입력값 검증
        if not new_password or not confirm_password:
            flash('모든 필드를 입력해주세요.', 'error')
            return render_template('auth/reset_password.html', token=token)
        
        if len(new_password) < 6:
            flash('비밀번호는 최소 6자 이상이어야 합니다.', 'error')
            return render_template('auth/reset_password.html', token=token)
        
        if new_password != confirm_password:
            flash('비밀번호가 일치하지 않습니다.', 'error')
            return render_template('auth/reset_password.html', token=token)
        
        try:
            # 비밀번호 변경
            user.password_hash = generate_password_hash(new_password)
            
            # 토큰 삭제
            PasswordResetToken.query.filter_by(user_id=user.id).delete()
            
            db.session.commit()
            
            flash('비밀번호가 성공적으로 변경되었습니다. 새 비밀번호로 로그인해주세요.', 'success')
            return redirect(url_for('auth.login'))
        except Exception as e:
            db.session.rollback()
            logger.error(f"비밀번호 재설정 오류: {e}", exc_info=True)
            flash('비밀번호 변경 중 오류가 발생했습니다.', 'error')
    
    return render_template('auth/reset_password.html', token=token)


@bp.route('/promotions')
@login_required
def promotions():
    """프로모션 페이지"""
    from app.utils.promotions import get_user_promotion
    
    # 현재 사용자의 활성 프로모션 조회
    user_promo = get_user_promotion(current_user.id)
    
    # 프로모션 정보와 혜택 상세 준비
    promotion_data = None
    if user_promo and user_promo.promotion:
        promo = user_promo.promotion
        promotion_data = {
            'code': user_promo.code,
            'name': promo.name,
            'description': promo.description,
            'status': user_promo.status,
            'assigned_at': user_promo.assigned_at,
            # 즉시 혜택
            'immediate_credits': promo.immediate_credits,
            'immediate_unlimited_days': promo.immediate_unlimited_days,
            # 배수 정책
            'double_initial_credits': promo.double_initial_credits,
            'double_initial_period': promo.double_initial_period,
            'double_monthly_credits': promo.double_monthly_credits,
            'double_months': promo.double_months,
            # 사용 상태
            'initial_bonus_applied': user_promo.initial_bonus_applied,
            'monthly_bonus_applied_count': user_promo.monthly_bonus_applied_count,
            'last_billing_bonus_at': user_promo.last_billing_bonus_at,
        }
    
    return render_template('auth/promotions.html', promotion_data=promotion_data)

@bp.route('/delete-account', methods=['GET', 'POST'])
@login_required
def delete_account():
    """회원탈퇴"""
    if request.method == 'GET':
        # 회원탈퇴 확인 페이지
        return render_template('auth/delete_account.html')
    
    # POST 요청 처리
    password = request.form.get('password', '')
    confirm_text = request.form.get('confirm_text', '')
    
    # 비밀번호 확인
    if not password:
        flash('비밀번호를 입력해주세요.', 'error')
        return render_template('auth/delete_account.html')
    
    if not check_password_hash(current_user.password_hash, password):
        flash('비밀번호가 올바르지 않습니다.', 'error')
        return render_template('auth/delete_account.html')
    
    # 확인 텍스트 확인
    if confirm_text != '탈퇴':
        flash('확인 텍스트를 정확히 입력해주세요.', 'error')
        return render_template('auth/delete_account.html')
    
    try:
        user_id = current_user.id
        
        # 1. 활성 구독 취소
        active_subscriptions = Subscription.query.filter_by(
            user_id=user_id,
            status='active'
        ).all()
        
        for subscription in active_subscriptions:
            subscription.status = 'cancelled'
            subscription.updated_at = datetime.utcnow()
            logger.info(f"회원탈퇴: 구독 취소 - 사용자: {user_id}, 구독ID: {subscription.id}")
        
        # 2. 빌링 프로파일 비활성화
        billing_profiles = BillingProfile.query.filter_by(
            user_id=user_id,
            status='active'
        ).all()
        
        for billing_profile in billing_profiles:
            billing_profile.status = 'inactive'
            billing_profile.updated_at = datetime.utcnow()
            logger.info(f"회원탈퇴: 빌링 프로파일 비활성화 - 사용자: {user_id}, 프로파일ID: {billing_profile.id}")
        
        # 3. 사용자 계정 비활성화 (삭제 대신 비활성화로 처리)
        current_user.is_active = False
        current_user.updated_at = datetime.utcnow()
        
        # 4. 이메일과 username을 변경하여 재가입 방지 (선택사항)
        # 현재는 비활성화만 처리
        
        db.session.commit()
        
        logger.info(f"회원탈퇴 완료 - 사용자: {user_id}, 사용자명: {current_user.username}")
        
        # 로그아웃 처리
        logout_user()
        session.clear()
        
        flash('회원탈퇴가 완료되었습니다. 이용해주셔서 감사합니다.', 'success')
        return redirect(url_for('main.index'))
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"회원탈퇴 오류: {str(e)}", exc_info=True)
        flash('회원탈퇴 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해주세요.', 'error')
        return render_template('auth/delete_account.html') 
