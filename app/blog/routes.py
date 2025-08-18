from flask import render_template, request, jsonify, abort, redirect, url_for, flash
from app.blog import bp
from app.models import Post, Category, Tag, Comment
from app import db
from sqlalchemy import func, or_, and_
from flask_login import login_required, current_user
import re
import os
import unicodedata
from datetime import datetime
import uuid
from werkzeug.utils import secure_filename


def _slugify(text):
    """한글 지원 슬러그 생성기: 한글/영문/숫자/하이픈 허용"""
    text = unicodedata.normalize('NFKC', (text or '').strip())
    text = text.lower()
    text = re.sub(r'[^a-z0-9가-힣\s-]', '-', text)
    text = re.sub(r'[\s_-]+', '-', text)
    text = re.sub(r'^-+|-+$', '', text)
    return text or 'post'


def _ensure_unique_slug(base_slug, post_id=None):
    """슬러그 유일성 보장: 동일 슬러그가 있으면 -2, -3 ... 붙임"""
    slug = base_slug
    counter = 2
    while True:
        query = Post.query.filter_by(slug=slug)
        if post_id:
            query = query.filter(Post.id != post_id)
        exists = db.session.query(query.exists()).scalar()
        if not exists:
            return slug
        slug = f"{base_slug}-{counter}"
        counter += 1

@bp.route('/')
def index():
    """블로그 메인 페이지"""
    page = request.args.get('page', 1, type=int)
    category_slug = request.args.get('category')
    tag_slug = request.args.get('tag')
    q = (request.args.get('q') or '').strip()
    mine = request.args.get('mine', 0, type=int)
    mine_active = bool(mine) and current_user.is_authenticated
    per_page = 8
    
    query = Post.query
    if mine_active:
        query = query.filter(Post.author_id == current_user.id)
    else:
        query = query.filter_by(is_published=True)
    
    # 카테고리 필터링
    if category_slug:
        category = Category.query.filter_by(slug=category_slug).first_or_404()
        query = query.filter_by(category_id=category.id)
    
    # 태그 필터링
    if tag_slug:
        tag = Tag.query.filter_by(slug=tag_slug).first_or_404()
        query = query.filter(Post.tags.contains(tag))
    
    # 검색어 필터링 (제목/본문)
    if q:
        like_expr = f"%{q}%"
        query = query.filter(or_(Post.title.ilike(like_expr), Post.content.ilike(like_expr)))
    
    posts = query.order_by(Post.published_at.desc() if not mine_active else Post.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    # 사이드바 데이터
    if mine_active:
        recent_posts = Post.query.filter(Post.author_id == current_user.id).order_by(
            Post.created_at.desc()
        ).limit(5).all()
    else:
        recent_posts = Post.query.filter_by(is_published=True).order_by(
            Post.published_at.desc()
        ).limit(5).all()
    
    popular_tags = db.session.query(Tag, func.count(Post.id).label('post_count')).join(
        Post.tags
    ).filter(Post.is_published == True).group_by(Tag.id).order_by(
        func.count(Post.id).desc()
    ).limit(10).all()
    
    categories = Category.query.filter_by(is_active=True).all()
    # 카테고리 + 게시글 수 집계 (mine과 전체 분기)
    if mine_active:
        counts = db.session.query(Category, func.count(Post.id)).outerjoin(
            Post, and_(Post.category_id == Category.id, Post.author_id == current_user.id)
        ).filter(Category.is_active == True).group_by(Category.id).order_by(Category.name.asc()).all()
    else:
        counts = db.session.query(Category, func.count(Post.id)).outerjoin(
            Post, and_(Post.category_id == Category.id, Post.is_published == True)
        ).filter(Category.is_active == True).group_by(Category.id).order_by(Category.name.asc()).all()
    categories_with_counts = [
        { 'category': c, 'post_count': cnt }
        for c, cnt in counts
    ]

    # 추천 글
    featured_post = None
    if not mine_active:
        featured_post = Post.query.filter_by(is_published=True, is_featured=True).order_by(
            Post.published_at.desc()
        ).first()
    
    return render_template(
        'blog/index.html',
        posts=posts.items,
        pagination=posts,
        recent_posts=recent_posts,
        popular_tags=popular_tags,
        categories=categories,
        current_category=category_slug,
        current_tag=tag_slug,
        q=q,
        mine=mine_active,
        categories_with_counts=categories_with_counts,
        featured_post=featured_post,
    )

@bp.route('/post/<slug>')
def post_detail(slug):
    """게시글 상세 페이지 (미발행 글은 작성자/관리자만 접근)"""
    post = Post.query.filter_by(slug=slug).first_or_404()
    if not post.is_published:
        if not (current_user.is_authenticated and (current_user.id == post.author_id or getattr(current_user, 'is_admin', False))):
            abort(404)
    
    # 조회수 증가 (발행된 글만)
    if post.is_published:
        post.view_count += 1
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
    
    # 댓글 가져오기 (승인된 댓글만)
    comments = Comment.query.filter_by(
        post_id=post.id,
        is_approved=True,
        parent_id=None,
    ).order_by(Comment.created_at.asc()).all()
    
    # 관련 게시글
    related_posts = []
    if post.category_id:
        related_posts = Post.query.filter(
            Post.category_id == post.category_id,
            Post.id != post.id,
            Post.is_published == True
        ).order_by(Post.published_at.desc()).limit(3).all()
    
    # 이전/다음 게시글
    prev_post = None
    next_post = None
    if post.published_at is not None:
        prev_post = Post.query.filter(
            Post.published_at < post.published_at,
            Post.is_published == True
        ).order_by(Post.published_at.desc()).first()
        next_post = Post.query.filter(
            Post.published_at > post.published_at,
            Post.is_published == True
        ).order_by(Post.published_at.asc()).first()
    
    return render_template(
        'blog/post_detail.html',
        post=post,
        comments=comments,
        related_posts=related_posts,
        prev_post=prev_post,
        next_post=next_post,
    )

@bp.route('/category/<slug>')
def category_posts(slug):
    """카테고리별 게시글 목록"""
    category = Category.query.filter_by(slug=slug, is_active=True).first_or_404()
    page = request.args.get('page', 1, type=int)
    per_page = 8
    
    posts = Post.query.filter_by(
        category_id=category.id, 
        is_published=True
    ).order_by(Post.published_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return render_template('blog/category_posts.html', posts=posts, category=category)

@bp.route('/tag/<slug>')
def tag_posts(slug):
    """태그별 게시글 목록"""
    tag = Tag.query.filter_by(slug=slug).first_or_404()
    page = request.args.get('page', 1, type=int)
    per_page = 8
    
    posts = Post.query.filter(
        Post.tags.contains(tag),
        Post.is_published == True
    ).order_by(Post.published_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return render_template('blog/tag_posts.html', posts=posts, tag=tag)

@bp.route('/archive')
def archive():
    """아카이브 페이지"""
    # 연도별 게시글 수
    archive_data = db.session.query(
        func.year(Post.published_at).label('year'),
        func.month(Post.published_at).label('month'),
        func.count(Post.id).label('post_count')
    ).filter(Post.is_published == True).group_by(
        func.year(Post.published_at),
        func.month(Post.published_at)
    ).order_by(
        func.year(Post.published_at).desc(),
        func.month(Post.published_at).desc()
    ).all()
    
    return render_template('blog/archive.html', archive_data=archive_data)


def _get_or_create_tags_from_input(raw_tags: str):
    """쉼표로 구분된 태그 문자열을 Tag 객체 리스트로 변환/생성"""
    tag_names = [t.strip() for t in (raw_tags or '').split(',') if t.strip()]
    tags = []
    for name in tag_names:
        slug = _slugify(name)
        tag = Tag.query.filter_by(slug=slug).first()
        if not tag:
            tag = Tag(name=name, slug=slug)
            db.session.add(tag)
        tags.append(tag)
    return tags


@bp.route('/post/new', methods=['GET', 'POST'])
@login_required
def new_post():
    """새 게시글 작성"""
    categories = Category.query.filter_by(is_active=True).order_by(Category.name.asc()).all()

    # 관리자만 작성 가능
    if not getattr(current_user, 'is_admin', False):
        flash('관리자만 새 글을 작성할 수 있습니다.', 'error')
        return redirect(url_for('blog.index'))

    if request.method == 'POST':
        title = (request.form.get('title') or '').strip()
        content = (request.form.get('content') or '').strip()
        excerpt = (request.form.get('excerpt') or '').strip() or None
        featured_image = (request.form.get('featured_image') or '').strip() or None
        category_id = request.form.get('category_id', type=int)
        is_published = bool(request.form.get('is_published'))
        raw_tags = request.form.get('tags', '')

        if not title or not content:
            flash('제목과 본문은 필수입니다.', 'error')
            return render_template('blog/post_form.html', mode='create', categories=categories)

        base_slug = _slugify(title)
        slug = _ensure_unique_slug(base_slug)

        # 대표 이미지 파일 업로드 처리 (파일이 있으면 URL보다 우선)
        file = request.files.get('featured_image_file')
        if file and file.filename:
            filename = secure_filename(file.filename)
            ext = os.path.splitext(filename)[1].lower()
            if ext not in {'.png', '.jpg', '.jpeg', '.gif', '.webp'}:
                flash('이미지 파일은 png/jpg/jpeg/gif/webp만 허용됩니다.', 'error')
                return render_template('blog/post_form.html', mode='create', categories=categories)
            upload_dir = os.path.join('app', 'static', 'uploads', 'posts', datetime.utcnow().strftime('%Y'), datetime.utcnow().strftime('%m'))
            os.makedirs(upload_dir, exist_ok=True)
            saved_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{slug}{ext}"
            save_path = os.path.join(upload_dir, saved_name)
            file.save(save_path)
            featured_image = f"/static/uploads/posts/{datetime.utcnow().strftime('%Y')}/{datetime.utcnow().strftime('%m')}/{saved_name}"

        post = Post(
            title=title,
            slug=slug,
            content=content,
            excerpt=excerpt,
            featured_image=featured_image,
            author_id=current_user.id,
            category_id=category_id if category_id else None,
            is_published=is_published,
        )

        if is_published:
            post.published_at = datetime.utcnow()

        try:
            db.session.add(post)
            # 태그 설정
            tags = _get_or_create_tags_from_input(raw_tags)
            for t in tags:
                post.tags.append(t)
            db.session.commit()
            flash('게시글이 작성되었습니다.', 'success')
            return redirect(url_for('blog.post_detail', slug=post.slug))
        except Exception:
            db.session.rollback()
            flash('게시글 작성 중 오류가 발생했습니다.', 'error')

    return render_template('blog/post_form.html', mode='create', categories=categories)


@bp.route('/post/<int:post_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_post(post_id):
    """게시글 수정 (작성자 또는 관리자만)"""
    post = Post.query.get_or_404(post_id)
    if post.author_id != current_user.id and not getattr(current_user, 'is_admin', False):
        abort(403)

    categories = Category.query.filter_by(is_active=True).order_by(Category.name.asc()).all()

    if request.method == 'POST':
        title = (request.form.get('title') or '').strip()
        content = (request.form.get('content') or '').strip()
        excerpt = (request.form.get('excerpt') or '').strip() or None
        featured_image = (request.form.get('featured_image') or '').strip() or None
        category_id = request.form.get('category_id', type=int)
        is_published = bool(request.form.get('is_published'))
        raw_tags = request.form.get('tags', '')

        if not title or not content:
            flash('제목과 본문은 필수입니다.', 'error')
            return render_template('blog/post_form.html', mode='edit', post=post, categories=categories)

        # 제목이 변경되었으면 슬러그도 갱신 (유니크 보장)
        if title != post.title:
            base_slug = _slugify(title)
            post.slug = _ensure_unique_slug(base_slug, post_id=post.id)

        post.title = title
        post.content = content
        post.excerpt = excerpt
        # 대표 이미지 파일 업로드 처리
        file = request.files.get('featured_image_file')
        if file and file.filename:
            filename = secure_filename(file.filename)
            ext = os.path.splitext(filename)[1].lower()
            if ext not in {'.png', '.jpg', '.jpeg', '.gif', '.webp'}:
                flash('이미지 파일은 png/jpg/jpeg/gif/webp만 허용됩니다.', 'error')
                return render_template('blog/post_form.html', mode='edit', post=post, categories=categories)
            upload_dir = os.path.join('app', 'static', 'uploads', 'posts', datetime.utcnow().strftime('%Y'), datetime.utcnow().strftime('%m'))
            os.makedirs(upload_dir, exist_ok=True)
            saved_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{post.slug}{ext}"
            save_path = os.path.join(upload_dir, saved_name)
            file.save(save_path)
            post.featured_image = f"/static/uploads/posts/{datetime.utcnow().strftime('%Y')}/{datetime.utcnow().strftime('%m')}/{saved_name}"
        else:
            post.featured_image = featured_image
        post.category_id = category_id if category_id else None
        post.is_published = is_published

        if is_published and not post.published_at:
            post.published_at = datetime.utcnow()

        try:
            # 태그 업데이트 (간단 동기화)
            new_tags = _get_or_create_tags_from_input(raw_tags)
            existing_tags = set(post.tags.all())
            new_tags_set = set(new_tags)
            # 제거
            for t in existing_tags - new_tags_set:
                post.tags.remove(t)
            # 추가
            for t in new_tags_set - existing_tags:
                post.tags.append(t)

            db.session.commit()
            flash('게시글이 수정되었습니다.', 'success')
            return redirect(url_for('blog.post_detail', slug=post.slug))
        except Exception:
            db.session.rollback()
            flash('게시글 수정 중 오류가 발생했습니다.', 'error')

    return render_template('blog/post_form.html', mode='edit', post=post, categories=categories)


@bp.route('/post/<int:post_id>/delete', methods=['POST'])
@login_required
def delete_post(post_id):
    """게시글 삭제 (작성자 또는 관리자만)"""
    post = Post.query.get_or_404(post_id)
    if post.author_id != current_user.id and not getattr(current_user, 'is_admin', False):
        abort(403)

    try:
        db.session.delete(post)
        db.session.commit()
        flash('게시글이 삭제되었습니다.', 'success')
    except Exception:
        db.session.rollback()
        flash('게시글 삭제 중 오류가 발생했습니다.', 'error')

    return redirect(url_for('blog.index'))


@bp.route('/post/<int:post_id>/comments', methods=['POST'])
@login_required
def add_comment(post_id):
    """댓글 작성 (로그인 필요). 관리자는 자동 승인."""
    post = Post.query.get_or_404(post_id)
    content = (request.form.get('content') or '').strip()
    parent_id = request.form.get('parent_id', type=int)

    if not content:
        flash('댓글 내용을 입력해주세요.', 'error')
        return redirect(url_for('blog.post_detail', slug=post.slug) + '#comments')

    comment = Comment(
        content=content,
        # 모든 사용자 댓글 즉시 노출
        is_approved=True,
        post_id=post.id,
        author_id=current_user.id,
        parent_id=parent_id if parent_id else None,
    )

    try:
        db.session.add(comment)
        db.session.commit()
        flash('댓글이 등록되었습니다.', 'success')
    except Exception:
        db.session.rollback()
        flash('댓글 등록 중 오류가 발생했습니다.', 'error')

    return redirect(url_for('blog.post_detail', slug=post.slug) + '#comments')

@bp.route('/post/upload-image', methods=['POST'])
@login_required
def upload_post_image():
    """Summernote 이미지 업로드 처리"""
    file = request.files.get('file')
    if not file or not file.filename:
        return jsonify({'success': False, 'message': '업로드할 파일이 없습니다.'}), 400

    filename = file.filename
    ext = os.path.splitext(filename)[1].lower()
    allowed = {'.png', '.jpg', '.jpeg', '.gif', '.webp'}
    if ext not in allowed:
        return jsonify({'success': False, 'message': '이미지 파일만 업로드할 수 있습니다.'}), 400

    # 저장 경로 생성
    year = datetime.utcnow().strftime('%Y')
    month = datetime.utcnow().strftime('%m')
    upload_dir = os.path.join('app', 'static', 'uploads', 'posts', year, month)
    os.makedirs(upload_dir, exist_ok=True)

    safe_stem = uuid.uuid4().hex[:12]
    saved_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{safe_stem}{ext}"
    save_path = os.path.join(upload_dir, saved_name)

    try:
        file.save(save_path)
    except Exception as e:
        return jsonify({'success': False, 'message': f'저장 실패: {e}'}), 500

    url = f"/static/uploads/posts/{year}/{month}/{saved_name}"
    return jsonify({'success': True, 'url': url})

# AI Writer 라우트는 ai_writer.py로 이동됨 