from flask import Blueprint, render_template, request, jsonify, session, abort
from flask_login import login_required, current_user
from app import db
from app.models import AIWriterSession, AIGeneratedContent, AIWriterPrompt
from app.utils.ai_generator import ai_generator
import json
from datetime import datetime

# Blueprint 생성
bp = Blueprint('ai_writer', __name__, url_prefix='/blog/ai-writer')

@bp.route('/')
@login_required
def index():
    """AI 작성기 메인 페이지"""
    # 사용자의 최근 세션들 가져오기
    recent_sessions = AIWriterSession.query.filter_by(
        user_id=current_user.id
    ).order_by(AIWriterSession.updated_at.desc()).limit(5).all()
    
    # 사용자의 최근 생성 콘텐츠들 가져오기
    recent_contents = AIGeneratedContent.query.filter_by(
        user_id=current_user.id
    ).order_by(AIGeneratedContent.created_at.desc()).limit(10).all()
    
    return render_template('blog/ai_writer.html',
                         recent_sessions=recent_sessions,
                         recent_contents=recent_contents)

@bp.route('/api/session/create', methods=['POST'])
@login_required
def create_session():
    """새 세션 생성"""
    try:
        data = request.get_json()
        
        session_obj = AIWriterSession(
            user_id=current_user.id,
            name=data.get('name', f"세션 {datetime.now().strftime('%Y-%m-%d %H:%M')}"),
            step1_data=data.get('step1_data'),
            step2_data=data.get('step2_data'),
            step3_data=data.get('step3_data'),
            step4_data=data.get('step4_data'),
            is_completed=data.get('is_completed', False)
        )
        
        db.session.add(session_obj)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'session': session_obj.to_dict()
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400

@bp.route('/api/session/<int:session_id>')
@login_required
def get_session(session_id):
    """세션 조회"""
    session_obj = AIWriterSession.query.filter_by(
        id=session_id,
        user_id=current_user.id
    ).first_or_404()
    
    return jsonify({
        'success': True,
        'session': session_obj.to_dict()
    })

@bp.route('/api/session/<int:session_id>/update', methods=['PUT'])
@login_required
def update_session(session_id):
    """세션 업데이트"""
    try:
        session_obj = AIWriterSession.query.filter_by(
            id=session_id,
            user_id=current_user.id
        ).first_or_404()
        
        data = request.get_json()
        
        if 'name' in data:
            session_obj.name = data['name']
        if 'step1_data' in data:
            session_obj.step1_data = data['step1_data']
        if 'step2_data' in data:
            session_obj.step2_data = data['step2_data']
        if 'step3_data' in data:
            session_obj.step3_data = data['step3_data']
        if 'step4_data' in data:
            session_obj.step4_data = data['step4_data']
        if 'is_completed' in data:
            session_obj.is_completed = data['is_completed']
        
        session_obj.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'session': session_obj.to_dict()
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400

@bp.route('/api/session/<int:session_id>/delete', methods=['DELETE'])
@login_required
def delete_session(session_id):
    """세션 삭제"""
    try:
        session_obj = AIWriterSession.query.filter_by(
            id=session_id,
            user_id=current_user.id
        ).first_or_404()
        
        db.session.delete(session_obj)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '세션이 삭제되었습니다.'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400

@bp.route('/api/sessions')
@login_required
def list_sessions():
    """세션 목록 조회"""
    page = request.args.get('page', 1, type=int)
    per_page = 10
    
    sessions = AIWriterSession.query.filter_by(
        user_id=current_user.id
    ).order_by(AIWriterSession.updated_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'success': True,
        'sessions': [session.to_dict() for session in sessions.items],
        'pagination': {
            'page': sessions.page,
            'pages': sessions.pages,
            'per_page': sessions.per_page,
            'total': sessions.total
        }
    })

@bp.route('/api/session/auto-save', methods=['POST'])
@login_required
def auto_save_session():
    """자동 저장"""
    try:
        data = request.get_json()
        session_id = data.get('session_id')
        
        if session_id:
            # 기존 세션 업데이트
            session_obj = AIWriterSession.query.filter_by(
                id=session_id,
                user_id=current_user.id
            ).first()
            
            if session_obj:
                # 기존 세션 업데이트
                if 'step1_data' in data:
                    session_obj.step1_data = data['step1_data']
                if 'step2_data' in data:
                    session_obj.step2_data = data['step2_data']
                if 'step3_data' in data:
                    session_obj.step3_data = data['step3_data']
                if 'step4_data' in data:
                    session_obj.step4_data = data['step4_data']
                
                session_obj.updated_at = datetime.utcnow()
            else:
                # 세션이 없으면 새로 생성
                session_obj = AIWriterSession(
                    user_id=current_user.id,
                    name=f"자동저장 {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                    step1_data=data.get('step1_data'),
                    step2_data=data.get('step2_data'),
                    step3_data=data.get('step3_data'),
                    step4_data=data.get('step4_data'),
                    is_completed=False
                )
                db.session.add(session_obj)
        else:
            # 새 세션 생성
            session_obj = AIWriterSession(
                user_id=current_user.id,
                name=f"자동저장 {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                step1_data=data.get('step1_data'),
                step2_data=data.get('step2_data'),
                step3_data=data.get('step3_data'),
                step4_data=data.get('step4_data'),
                is_completed=False
            )
            db.session.add(session_obj)
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'session_id': session_obj.id
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400

@bp.route('/api/generate', methods=['POST'])
@login_required
def generate_content():
    """콘텐츠 생성 시작"""
    try:
        data = request.get_json()
        
        # 요청 데이터 검증
        if not data.get('topic'):
            return jsonify({
                'success': False,
                'error': '포스팅 주제는 필수입니다.'
            }), 400
        
        # AI 생성 콘텐츠 레코드 생성
        content = AIGeneratedContent(
            user_id=current_user.id,
            session_id=data.get('session_id'),
            request_data=data,
            status='pending'
        )
        
        db.session.add(content)
        db.session.commit()
        
        # 백그라운드에서 생성 시작
        task_id = ai_generator.generate_content_async(content.id)
        
        return jsonify({
            'success': True,
            'content_id': content.id,
            'task_id': task_id,
            'message': '콘텐츠 생성이 시작되었습니다.'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/api/status/<task_id>')
@login_required
def check_status(task_id):
    """생성 상태 확인"""
    content = AIGeneratedContent.query.filter_by(
        task_id=task_id,
        user_id=current_user.id
    ).first_or_404()
    
    return jsonify({
        'success': True,
        'content': content.to_dict()
    })

@bp.route('/api/content/<int:content_id>')
@login_required
def get_content(content_id):
    """생성된 콘텐츠 조회"""
    content = AIGeneratedContent.query.filter_by(
        id=content_id,
        user_id=current_user.id
    ).first_or_404()
    
    return jsonify({
        'success': True,
        'content': content.to_dict()
    })

@bp.route('/api/content/<int:content_id>/select-title', methods=['PUT', 'POST'])
@login_required
def select_title(content_id):
    """제목 선택"""
    try:
        content = AIGeneratedContent.query.filter_by(
            id=content_id,
            user_id=current_user.id
        ).first_or_404()
        
        data = request.get_json()
        # POST와 PUT 방식 모두 지원
        selected_title = data.get('selected_title') or data.get('title')
        
        if not selected_title:
            return jsonify({
                'success': False,
                'error': '선택된 제목이 없습니다.'
            }), 400
        
        content.selected_title = selected_title
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '제목이 선택되었습니다.',
            'selected_title': selected_title,
            'content': content.to_dict()
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400

@bp.route('/api/contents')
@login_required
def list_contents():
    """생성된 콘텐츠 목록 조회"""
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status')  # pending, generating, completed, failed
    per_page = 10
    
    # User 테이블과 조인하여 N+1 쿼리 방지
    query = AIGeneratedContent.query.join(
        AIGeneratedContent.user
    ).filter(AIGeneratedContent.user_id == current_user.id)
    
    if status:
        query = query.filter(AIGeneratedContent.status == status)
    
    contents = query.order_by(AIGeneratedContent.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'success': True,
        'contents': [content.to_dict_summary() for content in contents.items],
        'pagination': {
            'page': contents.page,
            'pages': contents.pages,
            'per_page': contents.per_page,
            'total': contents.total
        }
    })

@bp.route('/api/content/<int:content_id>/regenerate', methods=['POST'])
@login_required
def regenerate_content(content_id):
    """콘텐츠 재생성"""
    try:
        # 기존 콘텐츠 조회
        old_content = AIGeneratedContent.query.filter_by(
            id=content_id,
            user_id=current_user.id
        ).first_or_404()
        
        # 새로운 콘텐츠 레코드 생성
        new_content = AIGeneratedContent(
            user_id=current_user.id,
            session_id=old_content.session_id,
            request_data=old_content.request_data,
            status='pending'
        )
        
        db.session.add(new_content)
        db.session.commit()
        
        # 백그라운드에서 생성 시작
        task_id = ai_generator.generate_content_async(new_content.id)
        
        return jsonify({
            'success': True,
            'content_id': new_content.id,
            'task_id': task_id,
            'message': '콘텐츠 재생성이 시작되었습니다.'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500



@bp.route('/history')
@login_required
def history():
    """생성 히스토리 페이지"""
    return render_template('blog/ai_writer_history.html')

 