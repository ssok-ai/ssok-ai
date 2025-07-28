from flask import render_template, request, jsonify
from app.main import bp
from app.models import Post, Category, Tag
from app import db

@bp.route('/')
def index():
    """메인 페이지"""
    page = request.args.get('page', 1, type=int)
    per_page = 6
    
    # 최신 게시글 가져오기
    posts = Post.query.filter_by(is_published=True).order_by(
        Post.published_at.desc()
    ).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    # 추천 게시글
    featured_posts = Post.query.filter_by(
        is_published=True, is_featured=True
    ).order_by(Post.published_at.desc()).limit(3).all()
    
    # 인기 카테고리
    popular_categories = db.session.query(Category).join(Post).filter(
        Post.is_published == True
    ).group_by(Category.id).order_by(
        db.func.count(Post.id).desc()
    ).limit(5).all()
    
    return render_template('main/index.html',
                         posts=posts,
                         featured_posts=featured_posts,
                         popular_categories=popular_categories)

@bp.route('/about')
def about():
    """소개 페이지"""
    return render_template('main/about.html')

@bp.route('/pricing')
def pricing():
    """가격 페이지"""
    return render_template('main/pricing.html')

@bp.route('/contact')
def contact():
    """연락처 페이지"""
    return render_template('main/contact.html')

@bp.route('/search')
def search():
    """검색 페이지"""
    query = request.args.get('q', '')
    page = request.args.get('page', 1, type=int)
    per_page = 10
    
    if query:
        posts = Post.query.filter(
            Post.is_published == True,
            Post.title.contains(query) | Post.content.contains(query)
        ).order_by(Post.published_at.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
    else:
        posts = None
    
    return render_template('main/search.html', posts=posts, query=query)

@bp.route('/api/posts')
def api_posts():
    """게시글 API"""
    page = request.args.get('page', 1, type=int)
    per_page = 10
    category_id = request.args.get('category_id', type=int)
    
    query = Post.query.filter_by(is_published=True)
    
    if category_id:
        query = query.filter_by(category_id=category_id)
    
    posts = query.order_by(Post.published_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'posts': [post.to_dict() for post in posts.items],
        'total': posts.total,
        'pages': posts.pages,
        'current_page': page,
        'has_prev': posts.has_prev,
        'has_next': posts.has_next
    }) 