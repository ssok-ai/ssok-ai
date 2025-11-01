from flask import render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.support import bp
from app.models import SupportArticle, SupportTicket, SupportTicketComment
from app import db
from app.utils.email_utils import send_customer_inquiry_email
import re
import os
from datetime import datetime
from werkzeug.utils import secure_filename


def _slugify(text: str) -> str:
    text = (text or '').strip().lower()
    text = re.sub(r'[^a-z0-9\s-]', '-', text)
    text = re.sub(r'[\s_-]+', '-', text)
    text = re.sub(r'^-+|-+$', '', text)
    return text or 'article'


@bp.route('/help-center')
def help_center():
    """헬프센터: 공개 문서 목록"""
    articles = SupportArticle.query.filter_by(is_published=True).order_by(SupportArticle.updated_at.desc()).all()
    return render_template('support/help_center.html', articles=articles)


@bp.route('/help-center/<slug>')
def help_article(slug):
    """헬프센터: 문서 상세"""
    article = SupportArticle.query.filter_by(slug=slug, is_published=True).first_or_404()
    return render_template('support/help_article.html', article=article)


@bp.route('/contact', methods=['GET', 'POST'])
@login_required
def contact():
    """문의하기: 티켓 생성 및 내 티켓 목록 표시"""
    if request.method == 'POST':
        subject = (request.form.get('subject') or '').strip()
        message = (request.form.get('message') or '').strip()
        category = (request.form.get('category') or '일반').strip()
        priority = (request.form.get('priority') or '보통').strip()
        
        if not subject or not message:
            flash('제목과 내용을 입력해주세요.', 'error')
            return redirect(url_for('support.contact'))
        try:
            ticket = SupportTicket(user_id=current_user.id, subject=subject, message=message, status='open')
            db.session.add(ticket)
            db.session.commit()
            
            # 담당자에게 메일 발송
            try:
                send_customer_inquiry_email(
                    user_id=current_user.id,
                    user_email=current_user.email,
                    subject=subject,
                    category=category,
                    priority=priority,
                    message=message
                )
            except Exception as email_error:
                # 메일 발송 실패는 티켓 생성에 영향을 주지 않음
                import logging
                logging.getLogger(__name__).error(f'문의 메일 발송 실패: {email_error}')
            
            flash('문의가 접수되었습니다. 빠르게 답변드리겠습니다.', 'success')
            return redirect(url_for('support.contact'))
        except Exception as e:
            db.session.rollback()
            flash(f'등록 실패: {e}', 'error')
            return redirect(url_for('support.contact'))

    my_tickets = SupportTicket.query.filter_by(user_id=getattr(current_user, 'id', None)).order_by(SupportTicket.created_at.desc()).all()
    return render_template('support/contact.html', tickets=my_tickets)


@bp.route('/contact/ticket/<int:ticket_id>', methods=['GET', 'POST'])
@login_required
def ticket_detail(ticket_id):
    """나의 티켓 상세/댓글"""
    ticket = SupportTicket.query.get_or_404(ticket_id)
    if ticket.user_id != current_user.id and not getattr(current_user, 'is_admin', False):
        flash('접근 권한이 없습니다.', 'error')
        return redirect(url_for('support.contact'))

    if request.method == 'POST':
        content = (request.form.get('content') or '').strip()
        if not content:
            flash('내용을 입력해주세요.', 'error')
            return redirect(url_for('support.ticket_detail', ticket_id=ticket.id))
        try:
            comment = SupportTicketComment(
                ticket_id=ticket.id,
                author_id=current_user.id,
                content=content,
                is_admin=bool(getattr(current_user, 'is_admin', False)),
            )
            db.session.add(comment)
            db.session.commit()
            flash('댓글이 등록되었습니다.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'등록 실패: {e}', 'error')
        return redirect(url_for('support.ticket_detail', ticket_id=ticket.id))

    comments = SupportTicketComment.query.filter_by(ticket_id=ticket.id).order_by(SupportTicketComment.created_at.asc()).all()
    return render_template('support/ticket_detail.html', ticket=ticket, comments=comments)


# 간단한 관리자용 API (상태 변경)
@bp.route('/api/tickets/<int:ticket_id>/status', methods=['POST'])
@login_required
def update_ticket_status(ticket_id):
    ticket = SupportTicket.query.get_or_404(ticket_id)
    if not getattr(current_user, 'is_admin', False):
        return jsonify({'success': False, 'message': '관리자만 변경할 수 있습니다.'}), 403
    status = (request.form.get('status') or '').strip()
    if status not in {'open', 'pending', 'closed'}:
        return jsonify({'success': False, 'message': '잘못된 상태입니다.'}), 400
    try:
        ticket.status = status
        db.session.commit()
        # 관리자 화면에서 온 경우 리다이렉트, 그 외(JSON 기대)면 JSON
        if request.referrer and '/admin/support/tickets' in request.referrer:
            return redirect(url_for('admin.admin_ticket_detail', ticket_id=ticket.id))
        return jsonify({'success': True, 'status': status})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 400


@bp.route('/upload-image', methods=['POST'])
@login_required
def upload_support_image():
    """헬프 문서용 이미지 업로드 (관리자만)"""
    if not getattr(current_user, 'is_admin', False):
        return jsonify({'success': False, 'message': '관리자만 업로드할 수 있습니다.'}), 403
    file = request.files.get('file')
    if not file or not file.filename:
        return jsonify({'success': False, 'message': '업로드할 파일이 없습니다.'}), 400
    filename = secure_filename(file.filename)
    ext = os.path.splitext(filename)[1].lower()
    allowed = {'.png', '.jpg', '.jpeg', '.gif', '.webp'}
    if ext not in allowed:
        return jsonify({'success': False, 'message': '이미지 파일만 업로드할 수 있습니다.'}), 400
    year = datetime.utcnow().strftime('%Y')
    month = datetime.utcnow().strftime('%m')
    upload_dir = os.path.join('app', 'static', 'uploads', 'support', year, month)
    os.makedirs(upload_dir, exist_ok=True)
    safe_stem = datetime.utcnow().strftime('%Y%m%d%H%M%S')
    saved_name = f"{safe_stem}_{secure_filename(os.path.splitext(filename)[0])}{ext}"
    save_path = os.path.join(upload_dir, saved_name)
    try:
        file.save(save_path)
    except Exception as e:
        return jsonify({'success': False, 'message': f'저장 실패: {e}'}), 500
    url = f"/static/uploads/support/{year}/{month}/{saved_name}"
    return jsonify({'success': True, 'url': url})


