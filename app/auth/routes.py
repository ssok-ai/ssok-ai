from flask import render_template, request, redirect, url_for, flash, session, jsonify
from app.auth import bp
from app.models import User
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
            # 세션에 사용자 정보 저장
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
        password_confirm = request.form.get('password_confirm')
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
    session.clear()
    flash('로그아웃되었습니다.', 'info')
    return redirect(url_for('main.index'))

@bp.route('/profile')
def profile():
    """프로필 페이지"""
    if 'user_id' not in session:
        flash('로그인이 필요합니다.', 'error')
        return redirect(url_for('auth.login'))
    
    user = User.query.get(session['user_id'])
    if not user:
        session.clear()
        flash('사용자를 찾을 수 없습니다.', 'error')
        return redirect(url_for('auth.login'))
    
    return render_template('auth/profile.html', user=user)

@bp.route('/profile/edit', methods=['GET', 'POST'])
def edit_profile():
    """프로필 수정"""
    if 'user_id' not in session:
        flash('로그인이 필요합니다.', 'error')
        return redirect(url_for('auth.login'))
    
    user = User.query.get(session['user_id'])
    if not user:
        session.clear()
        flash('사용자를 찾을 수 없습니다.', 'error')
        return redirect(url_for('auth.login'))
    
    if request.method == 'POST':
        full_name = request.form.get('full_name')
        email = request.form.get('email')
        bio = request.form.get('bio')
        
        # 이메일 중복 확인 (자신 제외)
        existing_user = User.query.filter(
            User.email == email,
            User.id != user.id
        ).first()
        
        if existing_user:
            flash('이미 사용 중인 이메일입니다.', 'error')
            return render_template('auth/edit_profile.html', user=user)
        
        try:
            user.full_name = full_name
            user.email = email
            user.bio = bio
            
            db.session.commit()
            flash('프로필이 업데이트되었습니다.', 'success')
            return redirect(url_for('auth.profile'))
            
        except Exception as e:
            db.session.rollback()
            flash('프로필 업데이트 중 오류가 발생했습니다.', 'error')
    
    return render_template('auth/edit_profile.html', user=user)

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