from flask import render_template, request, jsonify, abort
from app.blog import bp
from app.models import Post, Category, Tag, Comment
from app import db
from sqlalchemy import func

@bp.route('/')
def index():
    """블로그 메인 페이지"""
    page = request.args.get('page', 1, type=int)
    category_slug = request.args.get('category')
    tag_slug = request.args.get('tag')
    per_page = 8
    
    query = Post.query.filter_by(is_published=True)
    
    # 카테고리 필터링
    if category_slug:
        category = Category.query.filter_by(slug=category_slug).first_or_404()
        query = query.filter_by(category_id=category.id)
    
    # 태그 필터링
    if tag_slug:
        tag = Tag.query.filter_by(slug=tag_slug).first_or_404()
        query = query.filter(Post.tags.contains(tag))
    
    posts = query.order_by(Post.published_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    # 사이드바 데이터
    recent_posts = Post.query.filter_by(is_published=True).order_by(
        Post.published_at.desc()
    ).limit(5).all()
    
    popular_tags = db.session.query(Tag, func.count(Post.id).label('post_count')).join(
        Post.tags
    ).filter(Post.is_published == True).group_by(Tag.id).order_by(
        func.count(Post.id).desc()
    ).limit(10).all()
    
    categories = Category.query.filter_by(is_active=True).all()
    
    return render_template('blog/index.html',
                         posts=posts,
                         recent_posts=recent_posts,
                         popular_tags=popular_tags,
                         categories=categories,
                         current_category=category_slug,
                         current_tag=tag_slug)

@bp.route('/post/<slug>')
def post_detail(slug):
    """게시글 상세 페이지"""
    post = Post.query.filter_by(slug=slug, is_published=True).first_or_404()
    
    # 조회수 증가
    post.view_count += 1
    db.session.commit()
    
    # 댓글 가져오기 (승인된 댓글만)
    comments = Comment.query.filter_by(
        post_id=post.id, 
        is_approved=True,
        parent_id=None
    ).order_by(Comment.created_at.asc()).all()
    
    # 관련 게시글
    related_posts = Post.query.filter(
        Post.category_id == post.category_id,
        Post.id != post.id,
        Post.is_published == True
    ).order_by(Post.published_at.desc()).limit(3).all()
    
    # 이전/다음 게시글
    prev_post = Post.query.filter(
        Post.published_at < post.published_at,
        Post.is_published == True
    ).order_by(Post.published_at.desc()).first()
    
    next_post = Post.query.filter(
        Post.published_at > post.published_at,
        Post.is_published == True
    ).order_by(Post.published_at.asc()).first()
    
    return render_template('blog/post_detail.html',
                         post=post,
                         comments=comments,
                         related_posts=related_posts,
                         prev_post=prev_post,
                         next_post=next_post)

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
    
    return render_template('blog/category_posts.html',
                         posts=posts,
                         category=category)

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
    
    return render_template('blog/tag_posts.html',
                         posts=posts,
                         tag=tag)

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

@bp.route('/ai-writer')
def ai_writer():
    """블로그 AI 생성 페이지"""
    return render_template('blog/ai_writer.html') 