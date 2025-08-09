from flask import render_template, request, redirect, url_for, flash, session, jsonify
from flask_login import login_user, logout_user, login_required, current_user
from app.auth import bp
from app.models import User, SystemSetting, CreditTransaction
from app import db
from werkzeug.security import generate_password_hash, check_password_hash

@bp.route('/login', methods=['GET', 'POST'])
def login():
    """로그인 페이지"""
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = request.form.get('remember', False)
        
        if not username or not password:
            flash('사용자명과 비밀번호를 입력해주세요.', 'error')
            return render_template('auth/login.html')
        
        user = User.query.filter_by(username=username, is_active=True).first()
        
        if user and check_password_hash(user.password_hash, password):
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
                full_name=full_name or username
            )
            
            db.session.add(user)
            db.session.flush()  # user.id 확보

            # 회원가입 기본 크래딧 지급
            try:
                setting = SystemSetting.query.filter_by(key='default_signup_credits').first()
                default_credits = int(setting.value) if setting else 5
            except Exception:
                default_credits = 5

            if default_credits > 0:
                user.credits = (user.credits or 0) + default_credits
                tx = CreditTransaction(
                    user_id=user.id,
                    amount=default_credits,
                    reason='signup_bonus',
                    details={'source': 'registration'}
                )
                db.session.add(tx)

            db.session.commit()
            
            flash('회원가입이 완료되었습니다. 로그인해주세요.', 'success')
            return redirect(url_for('auth.login'))
            
        except Exception as e:
            db.session.rollback()
            flash('회원가입 중 오류가 발생했습니다.', 'error')
    
    return render_template('auth/register.html')

@bp.route('/logout')
def logout():
    """로그아웃"""
    logout_user()
    session.clear()
    flash('로그아웃되었습니다.', 'info')
    return redirect(url_for('main.index'))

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