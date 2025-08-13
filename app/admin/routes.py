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
)
from app import db
import json
import zipfile
import io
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
    stats = {
        'total_users': User.query.count(),
        'active_users': User.query.filter_by(is_active=True).count(),
        'total_contents': AIGeneratedContent.query.count(),
        'completed_contents': AIGeneratedContent.query.filter_by(status='completed').count(),
        'total_sessions': AIWriterSession.query.count(),
        'total_prompts': AIWriterPrompt.query.count()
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
    users = User.query.order_by(User.created_at.desc()).all()
    return render_template(
        'admin/credits.html',
        default_signup_credits=default_signup_credits,
        users=users,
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
        user.credits = (user.credits or 0) + amount

        tx = CreditTransaction(
            user_id=user.id,
            amount=amount,
            reason=reason,
            details={'by': 'admin_panel'},
            admin_id=current_user.id,
        )
        db.session.add(tx)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': f'{user.username}님에게 {amount} 크래딧을 지급했습니다.',
            'user': {
                'id': user.id,
                'username': user.username,
                'credits': user.credits,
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
            user.credits = (user.credits or 0) + default_credits
            tx = CreditTransaction(
                user_id=user.id,
                amount=default_credits,
                reason='approval_bonus',
                details={'approved_by_admin': current_user.username},
                admin_id=current_user.id
            )
            db.session.add(tx)
        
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
        
        return jsonify({
            'success': True,
            'user': {
                'id': user.id,
                'username': user.username,
                'full_name': user.full_name,
                'email': user.email,
                'bio': user.bio,
                'is_admin': user.is_admin,
                'is_active': user.is_active,
                'approval_status': user.approval_status,
                'business_card_path': user.business_card_path,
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
        if content.status == 'completed' and content.created_at and content.updated_at:
            duration = (content.updated_at - content.created_at).total_seconds()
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
                'updated_at': content.updated_at.strftime('%Y-%m-%d %H:%M:%S') if content.updated_at else None,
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