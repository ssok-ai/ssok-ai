from flask import render_template, request, jsonify
from flask_login import current_user, login_required
from app.main import bp
from app.models import Post, Category, Tag, Subscription, PopupNotice, SubscriptionPlan
from app import db
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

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
    current_subscription = None
    available_upgrades = []
    user_promotion = None
    
    # DB에서 활성화된 플랜 목록 조회
    active_plans = SubscriptionPlan.query.filter_by(is_active=True).order_by(SubscriptionPlan.display_order).all()
    plans_dict = {plan.plan_code: plan.to_dict() for plan in active_plans}
    
    # 로그인된 사용자의 구독(최신 1건) 확인
    if current_user.is_authenticated:
        from app.utils.promotions import get_user_promotion
        
        latest_sub = Subscription.query.filter_by(user_id=current_user.id).order_by(Subscription.created_at.desc()).first()
        now = datetime.utcnow()
        # 만료 전(=next_billing_at >= now)이면 재구독 가능 창으로 간주
        within_paid_through = bool(latest_sub and latest_sub.next_billing_at and latest_sub.next_billing_at >= now)
        # 화면 표시는 최신 구독을 그대로 전달
        current_subscription = latest_sub
        
        # 현재 활성 상태면 업그레이드 가능한 플랜 계산
        if latest_sub and latest_sub.status == 'active':
            available_upgrades = _get_available_upgrades(latest_sub.plan_code)
        
        # 사용자의 활성 프로모션 조회
        user_promotion = get_user_promotion(current_user.id)
    
    return render_template('main/pricing.html', 
                         current_subscription=current_subscription,
                         available_upgrades=available_upgrades,
                         within_paid_through=within_paid_through if current_user.is_authenticated else False,
                         user_promotion=user_promotion,
                         plans=plans_dict)

def _get_available_upgrades(current_plan_code):
    """현재 플랜에서 업그레이드 가능한 플랜들을 반환 (DB 기반 동적 계산)"""
    
    def get_plan_level(plan):
        """플랜 객체로부터 레벨 계산
        규칙: 프리미엄 플랜이 원고만 플랜보다 무조건 상위
        같은 타입 내에서는 크레딧 수가 많을수록 상위
        """
        # 타입별 기본 레벨: text_only=0, premium=1000
        type_base = 1000 if plan.plan_type == 'premium' else 0
        # 크레딧 수를 레벨에 추가
        return type_base + plan.credits
    
    # 현재 플랜 조회
    current_plan = SubscriptionPlan.query.filter_by(plan_code=current_plan_code).first()
    if not current_plan:
        return []
    
    current_level = get_plan_level(current_plan)
    available_upgrades = []
    
    # DB에서 활성화된 플랜 조회
    active_plans = SubscriptionPlan.query.filter_by(is_active=True).order_by(SubscriptionPlan.display_order).all()
    
    for plan in active_plans:
        plan_level = get_plan_level(plan)
        
        # 현재 플랜보다 레벨이 높은 플랜만 업그레이드 가능
        if plan_level > current_level:
            available_upgrades.append({
                'plan_code': plan.plan_code,
                'name': plan.plan_name,
                'price': plan.amount,
                'type': plan.plan_type,
                'count': plan.credits
            })
    
    return available_upgrades

@bp.route('/check-promo', methods=['GET'])
@login_required
def check_promo():
    """프로모션 적용 여부 확인 API"""
    from app.utils.promotions import get_user_promotion
    
    user_promotion = get_user_promotion(current_user.id)
    
    return jsonify({
        'has_promotion': user_promotion is not None,
        'promotion': user_promotion.to_dict() if user_promotion else None
    })


@bp.route('/apply-promo', methods=['POST'])
@login_required
def apply_promo():
    """프로모션 코드 적용 API"""
    from app.utils.promotions import get_active_promotion, apply_promotion_to_user, get_user_promotion
    
    try:
        data = request.get_json()
        promo_code = data.get('code', '').strip()
        
        if not promo_code:
            return jsonify({
                'success': False,
                'error': '프로모션 코드를 입력해주세요.'
            }), 400
        
        # 이미 프로모션이 적용되어 있는지 확인
        existing = get_user_promotion(current_user.id)
        if existing:
            return jsonify({
                'success': False,
                'error': '이미 프로모션이 적용되어 있습니다.'
            }), 400
        
        # 프로모션 유효성 확인
        promotion = get_active_promotion(promo_code)
        if not promotion:
            return jsonify({
                'success': False,
                'error': '유효하지 않은 프로모션 코드입니다.'
            }), 404
        
        # 프로모션 적용
        success, message, benefits = apply_promotion_to_user(
            user_id=current_user.id,
            promotion_id=promotion.id,
            code=promo_code
        )
        
        if success:
            return jsonify({
                'success': True,
                'message': message,
                'benefits': benefits,
                'promotion': promotion.to_dict()
            })
        else:
            return jsonify({
                'success': False,
                'error': message
            }), 400
            
    except Exception as e:
        logger.error(f"프로모션 적용 오류: {e}")
        return jsonify({
            'success': False,
            'error': '프로모션 적용 중 오류가 발생했습니다.'
        }), 500


@bp.route('/contact')
def contact():
    """연락처 페이지"""
    return render_template('main/contact.html')

@bp.route('/terms')
def terms():
    """이용약관 페이지"""
    return render_template('main/terms.html')

@bp.route('/privacy')
def privacy():
    """개인정보 처리방침 페이지"""
    return render_template('main/privacy.html')

@bp.route('/refund')
def refund():
    """환불정책 페이지"""
    return render_template('main/refund.html')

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


@bp.route('/api/popup-notices/active')
def api_active_popup_notices():
    """활성 팝업 공지 조회 API (기한/활성/우선순위 반영)

    Query params:
    - limit: 최대 개수 (기본 1)
    """
    try:
        limit = max(1, int(request.args.get('limit', 1)))
    except Exception:
        limit = 1

    now = datetime.utcnow()
    q = PopupNotice.query.filter(
        PopupNotice.is_active == True,
    )
    # 기간 필터 (start_at/end_at이 비어 있으면 무시)
    q = q.filter(
        (PopupNotice.start_at == None) | (PopupNotice.start_at <= now)
    ).filter(
        (PopupNotice.end_at == None) | (PopupNotice.end_at >= now)
    ).order_by(PopupNotice.priority.desc(), PopupNotice.created_at.desc())

    rows = q.limit(limit).all()
    return jsonify({
        'success': True,
        'notices': [n.to_dict() for n in rows]
    })