from flask import render_template, request, redirect, url_for, flash, session, jsonify, current_app, make_response
from flask_login import login_user, logout_user, login_required, current_user
from app.auth import bp
from app.models import User, SystemSetting, CreditTransaction
from app import db
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os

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
            flash('사용자명과 비밀번호를 입력해주세요.', 'error')
            return render_template('auth/login.html')
        
        user = User.query.filter_by(username=username, is_active=True).first()
        
        if user and check_password_hash(user.password_hash, password):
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
            flash('잘못된 사용자명 또는 비밀번호입니다.', 'error')
    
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
        
        # 초대코드 검증
        valid_invite_code = "SSOKAI_SUCCESS_JOIN_1205987"
        approval_status = 'pending'
        business_card_path = None
        
        if invite_code:
            if invite_code == valid_invite_code:
                approval_status = 'approved'
            else:
                flash('잘못된 초대코드입니다.', 'error')
                return render_template('auth/register.html')
        elif business_card:
            # 명함 업로드 처리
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
        else:
            flash('초대코드를 입력하거나 명함을 업로드해주세요.', 'error')
            return render_template('auth/register.html')
        
        # 중복 확인
        if User.query.filter_by(username=username).first():
            flash('이미 사용 중인 사용자명입니다.', 'error')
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

            db.session.commit()
            
            if approval_status == 'approved':
                flash('회원가입이 완료되었습니다. 로그인해주세요.', 'success')
            else:
                flash('회원가입이 완료되었습니다. 관리자 승인 후 이용 가능합니다.', 'info')
            
            return redirect(url_for('auth.login'))
            
        except Exception as e:
            db.session.rollback()
            flash('회원가입 중 오류가 발생했습니다.', 'error')
    
    return render_template('auth/register.html')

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
    
    return render_template('auth/profile.html', 
                         user=current_user,
                         ai_sessions_count=ai_sessions_count,
                         ai_contents_count=ai_contents_count,
                         posts_count=posts_count,
                         comments_count=comments_count)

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
    """사용자명 중복 확인 API"""
    username = request.args.get('username')
    if not username:
        return jsonify({'available': False, 'message': '사용자명을 입력해주세요.'})
    
    user = User.query.filter_by(username=username).first()
    if user:
        return jsonify({'available': False, 'message': '이미 사용 중인 사용자명입니다.'})
    
    return jsonify({'available': True, 'message': '사용 가능한 사용자명입니다.'})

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