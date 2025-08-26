from flask import Blueprint, render_template, request, jsonify, session, abort
from flask_login import login_required, current_user
from app import db
from app.models import AIWriterSession, AIGeneratedContent, AIWriterPrompt, User, CreditTransaction, Subscription
from app.utils.ai_generator import ai_generator
import json
from datetime import datetime
import os
import re
import requests
from google import genai as google_genai
from google.genai import types as genai_types
import html
from werkzeug.utils import secure_filename
from app.utils.ai_generator_video_util import generate_gif_from_image_with_veo
import time
from app.utils.credits import get_available_credits, deduct_credits

# Blueprint 생성
bp = Blueprint('ai_writer', __name__, url_prefix='/blog/ai-writer')

@bp.route('/')
@login_required
def index():
    """AI 작성기 메인 페이지"""
    # 사용자의 최근 세션들 가져오기
    recent_sessions = AIWriterSession.query.filter_by(
        user_id=current_user.id
    ).order_by(AIWriterSession.updated_at.desc()).all()
    
    # 사용자의 최근 생성 콘텐츠들 가져오기
    recent_contents = AIGeneratedContent.query.filter_by(
        user_id=current_user.id
    ).order_by(AIGeneratedContent.created_at.desc()).limit(10).all()
    
    has_active_subscription = Subscription.query.filter_by(
        user_id=current_user.id,
        status='active'
    ).first() is not None

    return render_template('blog/ai_writer.html',
                         recent_sessions=recent_sessions,
                         recent_contents=recent_contents,
                         has_active_subscription=has_active_subscription)

@bp.route('/api/session/create', methods=['POST'])
@login_required
def create_session():
    """새 세션 생성"""
    try:
        data = request.get_json()
        
        # step5_data는 모델에 없으므로 step0_data._step5에 내장 저장
        step0_data = data.get('step0_data') or {}
        if 'step5_data' in data:
            step0_data['_step5'] = data['step5_data']

        session_obj = AIWriterSession(
            user_id=current_user.id,
            name=data.get('name', f"템플릿 {datetime.now().strftime('%Y-%m-%d %H:%M')}"),
            step0_data=step0_data,
            step1_data=data.get('step1_data'),
            step2_data=data.get('step2_data'),
            step3_data=data.get('step3_data'),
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
        if 'step0_data' in data:
            session_obj.step0_data = data['step0_data']
        if 'step1_data' in data:
            session_obj.step1_data = data['step1_data']
        if 'step2_data' in data:
            session_obj.step2_data = data['step2_data']
        if 'step3_data' in data:
            session_obj.step3_data = data['step3_data']
        # 5단계 데이터(원장 사진 경로)는 step5_data 키로 저장 시, step0_data에 내장 저장
        if 'step5_data' in data:
            base = session_obj.step0_data or {}
            base['_step5'] = data['step5_data']
            session_obj.step0_data = base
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
        
        # 크래딧 확인 (1 크레딧 필요) - 차감은 완료 시점에 수행
        user = User.query.get(current_user.id)
        if not user or get_available_credits(user.id) < 1.0:
            return jsonify({
                'success': False,
                'error': '크레딧이 부족합니다. 크레딧을 충전하세요.'
            }), 400

        # AI 생성 콘텐츠 레코드 생성
        content = AIGeneratedContent(
            user_id=user.id,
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
    
    # 진행 단계(백엔드 추적) 포함
    try:
        from app.utils.ai_generator import get_progress
        progress = get_progress(task_id)
    except Exception:
        progress = None
    
    data = content.to_dict()
    if progress:
        data['progress'] = progress
    
    # 남은 크레딧도 포함하여 반환 (완료 시점 차감 반영)
    return jsonify({'success': True, 'content': data, 'remaining_credits': get_available_credits(current_user.id)})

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

        # 크래딧 확인 (1 크래딧 필요) - 차감은 완료 시점에 수행
        user = User.query.get(current_user.id)
        if not user or get_available_credits(user.id) < 1.0:
            return jsonify({'success': False, 'error': '크레딧이 부족합니다. 크레딧을 충전하세요.'}), 400

        # 새로운 콘텐츠 레코드 생성
        new_content = AIGeneratedContent(
            user_id=user.id,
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


@bp.route('/api/content/<int:content_id>/regenerate-image', methods=['POST'])
@login_required
def regenerate_image(content_id):
    """단일 이미지를 재생성하고 images 배열에서 교체"""
    try:
        print(f"[regenerate-image] content_id={content_id} user_id={current_user.id}")
        content = AIGeneratedContent.query.filter_by(
            id=content_id,
            user_id=current_user.id
        ).first_or_404()

        data = request.get_json(silent=True) or {}
        print(f"[regenerate-image] request data keys={list(data.keys())}")
        original_image_url = (data.get('image_url') or '').strip()
        custom_prompt = (data.get('prompt') or '').strip() or None

        # 크레딧 확인 (0.1 크레딧 필요)
        user = User.query.get(current_user.id)
        if not user or get_available_credits(user.id) < 0.1:
            return jsonify({
                'success': False,
                'error': '이미지 재생성에는 0.1 크레딧이 필요합니다. 크레딧을 충전하세요.',
                'required_credits': 0.1,
                'current_credits': get_available_credits(user.id) if user else 0
            }), 400

        if not original_image_url:
            return jsonify({'success': False, 'error': 'image_url이 필요합니다.'}), 400

        # 기존 이미지가 images 배열에 있는지 확인
        current_images = content.images or []
        try:
            image_index = current_images.index(original_image_url)
        except ValueError:
            return jsonify({'success': False, 'error': '해당 이미지를 찾을 수 없습니다.'}), 400

        # AI 이미지 재생성 (ai_generator 사용)
        print(f"[regenerate-image] regenerating image at index {image_index}")
        from app.utils.ai_generator import ai_generator
        
        # 기존 요청 데이터에서 이미지 프롬프트 추출 또는 기본 프롬프트 사용
        request_data = content.request_data or {}
        image_prompt = custom_prompt or "Create a high-quality, professional image for a blog post"
        
        # 단일 이미지 생성
        new_images = ai_generator._generate_images([image_prompt], task_id=f"regen_{content_id}_{image_index}")
        
        if not new_images:
            return jsonify({'success': False, 'error': '이미지 재생성에 실패했습니다.'}), 500

        new_image_url = new_images[0]
        print(f"[regenerate-image] new image generated: {new_image_url}")

        # images 배열에서 기존 이미지를 새 이미지로 교체
        current_images[image_index] = new_image_url
        content.images = current_images
        
        # SQLAlchemy에서 JSON 필드 변경을 감지하도록 명시적으로 표시
        from sqlalchemy.orm.attributes import flag_modified
        flag_modified(content, 'images')

        # 크레딧 차감 (0.1) - 버킷 FIFO
        new_balance = deduct_credits(
            user_id=user.id,
            amount=0.1,
            reason='usage',
            details={'feature': 'image_regeneration', 'content_id': content.id, 'image_url': original_image_url}
        )
        
        db.session.commit()
        print(f"[regenerate-image] DB committed, image replaced at index {image_index}")
        print(f"[regenerate-image] Credit deducted: 0.1, user remaining credits: {new_balance}")

        return jsonify({
            'success': True,
            'original_image_url': original_image_url,
            'new_image_url': new_image_url,
            'content': content.to_dict(),
            'credits_used': 0.1,
            'remaining_credits': new_balance
        })
    except Exception as e:
        db.session.rollback()
        print(f"[regenerate-image] error: {repr(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@bp.route('/api/content/<int:content_id>/gif-from-image', methods=['POST'])
@login_required
def gif_from_image(content_id):
    """단일 이미지로부터 Veo3 영상을 생성해 GIF 변환 후 images 배열에 추가"""
    try:
        print(f"[gif-from-image] content_id={content_id} user_id={current_user.id}")
        content = AIGeneratedContent.query.filter_by(
            id=content_id,
            user_id=current_user.id
        ).first_or_404()

        # 구독자 전용 기능 가드
        if not Subscription.query.filter_by(user_id=current_user.id, status='active').first():
            return jsonify({
                'success': False,
                'error': '구독자 전용 기능입니다. 요금제를 업그레이드하세요.'
            }), 403

        data = request.get_json(silent=True) or {}
        print(f"[gif-from-image] request data keys={list(data.keys())}")
        image_url = (data.get('image_url') or '').strip()
        custom_prompt = (data.get('prompt') or '').strip() or None
        negative_prompt = (data.get('negative_prompt') or '').strip() or None
        aspect_ratio = (data.get('aspect_ratio') or '').strip() or None
        person_generation = (data.get('person_generation') or '').strip() or None

        # 크레딧 확인 (2 크레딧 필요)
        user = User.query.get(current_user.id)
        if not user or get_available_credits(user.id) < 2.0:
            return jsonify({
                'success': False,
                'error': 'GIF 생성에는 2 크레딧이 필요합니다. 크레딧을 충전하세요.',
                'required_credits': 2.0,
                'current_credits': get_available_credits(user.id) if user else 0
            }), 400

        if not image_url:
            return jsonify({'success': False, 'error': 'image_url이 필요합니다.'}), 400

        # 영상 생성 후 GIF 변환 및 경로 반환 (시간이 오래 걸리는 작업)
        print(f"[gif-from-image] calling util: url={image_url} prompt?={bool(custom_prompt)}")
        gif_web_path = generate_gif_from_image_with_veo(
            image_url,
            prompt=custom_prompt,
            negative_prompt=negative_prompt,
            aspect_ratio=aspect_ratio,
            # person_generation은 image-to-video에서 허용되지 않으므로 제외
            duration_seconds=data.get('duration_seconds'),
            number_of_videos=data.get('number_of_videos'),
        )
        print(f"[gif-from-image] generated gif: {gif_web_path}")

        # GIF 생성 완료 후 DB에서 최신 상태를 다시 읽어와서 병합 저장
        from sqlalchemy.orm.attributes import flag_modified
        import uuid
        request_id = str(uuid.uuid4())[:8]
        print(f"[gif-from-image][{request_id}] Starting DB update for gif: {gif_web_path}")
        
        max_retries = 10
        remaining_credits = None
        last_err = None
        
        for attempt in range(max_retries):
            try:
                print(f"[gif-from-image][{request_id}] Attempt {attempt + 1}/{max_retries}")
                
                # 새로운 트랜잭션 시작
                db.session.begin()
                
                # 행 잠금으로 최신 콘텐츠 재조회
                locked_content = (
                    AIGeneratedContent.query.filter_by(
                        id=content_id,
                        user_id=current_user.id
                    ).with_for_update().first_or_404()
                )
                
                print(f"[gif-from-image][{request_id}] BEFORE merge - current images: {locked_content.images}")
                
                # 최신 images 상태에서 병합 (중복 방지)
                current_images = locked_content.images or []
                if gif_web_path not in current_images:
                    current_images = list(current_images)  # 새로운 리스트 생성
                    current_images.append(gif_web_path)
                    locked_content.images = current_images
                    flag_modified(locked_content, 'images')
                    print(f"[gif-from-image][{request_id}] Added gif to images, new count: {len(current_images)}")
                else:
                    print(f"[gif-from-image][{request_id}] GIF already exists in images, skipping")

                # 사용자 크레딧 차감 (2.0) - 버킷 FIFO (동일 트랜잭션)
                new_balance = deduct_credits(
                    user_id=current_user.id,
                    amount=2.0,
                    reason='usage',
                    details={'feature': 'gif_generation', 'content_id': locked_content.id, 'image_url': image_url, 'request_id': request_id}
                )

                # 강제로 flush해서 DB에 반영
                db.session.flush()
                
                # 다시 한번 확인
                print(f"[gif-from-image][{request_id}] AFTER flush - images: {locked_content.images}")
                
                db.session.commit()
                print(f"[gif-from-image][{request_id}] SUCCESS - DB committed, final images count: {len(locked_content.images)}")
                print(f"[gif-from-image][{request_id}] Credit deducted: 2.0, user remaining credits: {new_balance}")
                
                content = locked_content  # 응답용 최신 객체
                remaining_credits = new_balance
                last_err = None
                break
                
            except Exception as _e:
                print(f"[gif-from-image][{request_id}] FAILED attempt {attempt + 1}: {_e}")
                db.session.rollback()
                last_err = _e
                # 재시도 전 대기 시간 증가
                wait_time = 0.2 * (attempt + 1)
                print(f"[gif-from-image][{request_id}] Retrying in {wait_time}s...")
                time.sleep(wait_time)

        if last_err:
            print(f"[gif-from-image][{request_id}] FINAL FAILURE after {max_retries} attempts: {last_err}")
            raise last_err

        return jsonify({
            'success': True,
            'gif_url': gif_web_path,
            'content': content.to_dict(),
            'credits_used': 2.0,
            'remaining_credits': remaining_credits
        })
    except Exception as e:
        db.session.rollback()
        print(f"[gif-from-image] error: {repr(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500



@bp.route('/history')
@login_required
def history():
    """생성 히스토리 페이지"""
    has_active_subscription = Subscription.query.filter_by(
        user_id=current_user.id,
        status='active'
    ).first() is not None
    return render_template('blog/ai_writer_history.html', has_active_subscription=has_active_subscription)


# -------------------------
# 유튜브 링크 → 1단계 자동 채움 API
# -------------------------

def _extract_video_id_from_url(youtube_url: str) -> str:
    """일반적인 YouTube URL에서 11자 영상 ID를 추출"""
    if not youtube_url:
        return ''
    pattern = r'(?:v=|\/)([0-9A-Za-z_-]{11})'
    match = re.search(pattern, youtube_url)
    return match.group(1) if match else ''


@bp.route('/api/autofill-from-youtube', methods=['POST'])
@login_required
def autofill_from_youtube():
    """유튜브 링크를 받아 1단계 입력값 초안을 반환한다."""
    try:
        data = request.get_json(silent=True) or {}
        youtube_url = data.get('url', '').strip()
        if not youtube_url:
            return jsonify({'success': False, 'error': '유튜브 링크가 필요합니다.'}), 400

        video_id = _extract_video_id_from_url(youtube_url)
        if not video_id:
            return jsonify({'success': False, 'error': '올바른 유튜브 링크가 아닙니다.'}), 400

        # 메타 정보는 사용하지 않음. 기본 언어 시도 순서만 지정
        default_lang = 'ko'

        # 1) 자막 추출 (RapidAPI captions)
        captions_text = ''
        rapidapi_key = os.environ.get('RAPIDAPI_KEY', '')
        try:
            if rapidapi_key:
                cap_url = f"https://youtube-data16.p.rapidapi.com/captions/{video_id}"
                headers = {
                    "x-rapidapi-key": rapidapi_key,
                    "x-rapidapi-host": "youtube-data16.p.rapidapi.com",
                }
                # 우선순위: 기본 언어 → ko → en → 자동
                for lang_try in [default_lang, 'ko', 'en', '']:
                    params = {"lang": lang_try, "format": "text"} if lang_try != '' else {"format": "text"}
                    r = requests.get(cap_url, headers=headers, params=params, timeout=12)
                    if r.ok and r.text and r.text.strip():
                        import html as _html
                        captions_text = _html.unescape(r.text)
                        break
        except Exception:
            pass

        if not captions_text:
            return jsonify({'success': False, 'error': '자막을 찾을 수 없습니다. 영상 설정 또는 권한으로 인해 자막 접근이 제한될 수 있습니다.'}), 404

        # 2) 자막 기반 AI 요약 → 1단계 초안 생성 (Gemini)
        gemini_api_key = os.environ.get('GEMINI_API_KEY')
        if not gemini_api_key:
            return jsonify({'success': False, 'error': 'GEMINI_API_KEY가 설정되어 있지 않아 AI 요약을 수행할 수 없습니다.'}), 500

        client = google_genai.Client(api_key=gemini_api_key)

        transcript = captions_text.strip()
        if len(transcript) > 8000:
            transcript = transcript[:8000]

        instruction = (
            "아래 유튜브 자막 내용을 바탕으로 블로그 글 작성 1단계 입력값을 매우 상세하게 한국어로 만들어줘. "
            "JSON만 반환해. 키는 topic, target_audience, key_message(자막 내용 바탕으로 보고서 작성하듯 자세히 설명), keywords(최대 5개 해시태그를 쉼표로 구분, #포함)."
        )

        prompt = f"""{instruction}

[자막]
{transcript}

출력 형식 예시:
{{
  \"topic\": \"...\",
  \"target_audience\": \"...\",
  \"key_message\": \"...\",
  \"keywords\": \"#키워드1, #키워드2, #키워드3\"
}}"""

        contents = [
            genai_types.Content(
                role="user",
                parts=[genai_types.Part.from_text(text=prompt)],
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

        text = response.text if hasattr(response, 'text') else str(response)
        data_json = _extract_json(text)
        if not isinstance(data_json, dict):
            return jsonify({'success': False, 'error': 'AI 응답 처리에 실패했습니다.'}), 500

        topic = (data_json.get('topic') or '').strip() or f"유튜브 자막 기반 주제 ({video_id})"
        target_audience = (data_json.get('target_audience') or '').strip() or "일반 시청자"
        key_message = (data_json.get('key_message') or '').strip() or "영상 핵심 내용을 블로그 문맥에 맞게 요약 및 확장"
        keywords = (data_json.get('keywords') or '').strip()
        if not keywords:
            words = re.findall(r"[\w가-힣]{2,}", topic)
            keywords = ', '.join([f"#{w[:20]}" for w in words[:5]]) if words else "#블로그, #AI요약"

        return jsonify({
            'success': True,
            'data': {
                'topic': topic,
                'target_audience': target_audience,
                'key_message': key_message,
                'keywords': keywords,
            },
            'video_id': video_id,
            'default_lang': default_lang,
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


def _extract_json(text: str):
    try:
        start = text.find('{')
        end = text.rfind('}')
        if start != -1 and end != -1 and end > start:
            import json as _json
            return _json.loads(text[start:end + 1])
    except Exception:
        pass
    return None


# -------------------------
# 파일 업로드: 원장님 사진
# -------------------------

ALLOWED_IMAGE_EXT = {'png', 'jpg', 'jpeg', 'webp'}

def _allowed_image(filename: str) -> bool:
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_IMAGE_EXT

@bp.route('/api/upload-director-photo', methods=['POST'])
@login_required
def upload_director_photo():
    try:
        # 구독자 전용 기능 가드
        if not Subscription.query.filter_by(user_id=current_user.id, status='active').first():
            return jsonify({'success': False, 'error': '구독자 전용 기능입니다. 요금제를 업그레이드하세요.'}), 403

        if 'file' not in request.files:
            return jsonify({'success': False, 'error': '파일이 없습니다.'}), 400
        f = request.files['file']
        if f.filename == '':
            return jsonify({'success': False, 'error': '파일명이 비어 있습니다.'}), 400
        if not _allowed_image(f.filename):
            return jsonify({'success': False, 'error': '허용되지 않는 파일 형식입니다.'}), 400

        filename = secure_filename(f.filename)
        # 사용자별/날짜별 디렉토리 구분
        save_dir = os.path.join('app', 'static', 'generated_images', 'director_photos', str(current_user.id))
        os.makedirs(save_dir, exist_ok=True)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        name, ext = os.path.splitext(filename)
        final_name = f"director_{timestamp}{ext.lower()}"
        abs_path = os.path.join(save_dir, final_name)
        f.save(abs_path)

        # 정적 경로 반환 (슬래시 정규화)
        normalized = abs_path.replace('\\', '/')
        normalized = normalized.lstrip('/')
        if normalized.startswith('app/'):
            normalized = normalized[len('app/'):]
        web_path = '/' + normalized  # '/static/...' 형태
        return jsonify({'success': True, 'path': web_path})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

 