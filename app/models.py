from datetime import datetime
from flask_login import UserMixin
from sqlalchemy import func
from app import db

class User(UserMixin, db.Model):
    """사용자 모델"""
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(100), nullable=True)
    bio = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    # 이메일 인증 여부
    is_email_verified = db.Column(db.Boolean, default=False, nullable=False, index=True)
    # 크래딧 잔액
    credits = db.Column(db.Integer, default=0, nullable=False)
    # 승인 관련 필드
    approval_status = db.Column(db.String(20), default='pending', nullable=False, index=True)  # pending, approved, rejected
    business_card_path = db.Column(db.String(255), nullable=True)  # 명함 이미지 경로
    # 무제한 이용권 만료일
    unlimited_until = db.Column(db.DateTime, nullable=True, index=True)  # 프로모션 무제한 이용권
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # 관계 설정
    posts = db.relationship('Post', backref='author', lazy='dynamic', cascade='all, delete-orphan')
    comments = db.relationship('Comment', backref='author', lazy='dynamic', cascade='all, delete-orphan')
    credit_transactions = db.relationship(
        'CreditTransaction',
        backref='user',
        lazy='dynamic',
        cascade='all, delete-orphan',
        foreign_keys='CreditTransaction.user_id'
    )
    # 고객지원 - 문의 티켓/댓글 관계
    support_tickets = db.relationship('SupportTicket', backref='requester', lazy='dynamic', cascade='all, delete-orphan')
    support_ticket_comments = db.relationship('SupportTicketComment', backref='author', lazy='dynamic', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<User {self.username}>'
    
    def has_unlimited_access(self):
        """무제한 이용권이 유효한지 확인"""
        if not self.unlimited_until:
            return False
        return self.unlimited_until > datetime.utcnow()
    
    def to_dict(self):
        """사용자 정보를 딕셔너리로 변환"""
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'full_name': self.full_name,
            'bio': self.bio,
            'is_active': self.is_active,
            'credits': self.credits,
            'approval_status': self.approval_status,
            'business_card_path': self.business_card_path,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }


class EmailVerificationToken(db.Model):
    """이메일 인증 토큰 모델"""
    __tablename__ = 'email_verification_tokens'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    token = db.Column(db.String(128), unique=True, nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # 관계
    user = db.relationship('User', backref=db.backref('email_verification_tokens', lazy='dynamic', cascade='all, delete-orphan'))


class PasswordResetToken(db.Model):
    """비밀번호 재설정 토큰 모델"""
    __tablename__ = 'password_reset_tokens'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    token = db.Column(db.String(128), unique=True, nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # 관계
    user = db.relationship('User', backref=db.backref('password_reset_tokens', lazy='dynamic', cascade='all, delete-orphan'))

class Category(db.Model):
    """카테고리 모델"""
    __tablename__ = 'categories'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)
    slug = db.Column(db.String(100), unique=True, nullable=False, index=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    
    # 관계 설정
    posts = db.relationship('Post', backref='category', lazy='dynamic')
    
    def __repr__(self):
        return f'<Category {self.name}>'
    
    def to_dict(self):
        """카테고리 정보를 딕셔너리로 변환"""
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'slug': self.slug,
            'is_active': self.is_active,
            'post_count': self.posts.filter_by(is_published=True).count()
        }

class Post(db.Model):
    """게시글 모델"""
    __tablename__ = 'posts'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False, index=True)
    slug = db.Column(db.String(200), unique=True, nullable=False, index=True)
    content = db.Column(db.Text, nullable=False)
    excerpt = db.Column(db.Text, nullable=True)
    featured_image = db.Column(db.String(255), nullable=True)
    is_published = db.Column(db.Boolean, default=False, nullable=False, index=True)
    is_featured = db.Column(db.Boolean, default=False, nullable=False)
    view_count = db.Column(db.Integer, default=0, nullable=False)
    published_at = db.Column(db.DateTime, nullable=True, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # 외래키
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=True, index=True)
    
    # 관계 설정
    comments = db.relationship('Comment', backref='post', lazy='dynamic', cascade='all, delete-orphan')
    tags = db.relationship('Tag', secondary='post_tags', backref='posts', lazy='dynamic')
    
    def __repr__(self):
        return f'<Post {self.title}>'
    
    def to_dict(self):
        """게시글 정보를 딕셔너리로 변환"""
        return {
            'id': self.id,
            'title': self.title,
            'slug': self.slug,
            'content': self.content,
            'excerpt': self.excerpt,
            'featured_image': self.featured_image,
            'is_published': self.is_published,
            'is_featured': self.is_featured,
            'view_count': self.view_count,
            'published_at': self.published_at.isoformat() if self.published_at else None,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'author': self.author.username,
            'category': self.category.name if self.category else None,
            'comment_count': self.comments.count()
        }

class Tag(db.Model):
    """태그 모델"""
    __tablename__ = 'tags'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False, index=True)
    slug = db.Column(db.String(50), unique=True, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    
    def __repr__(self):
        return f'<Tag {self.name}>'
    
    def to_dict(self):
        """태그 정보를 딕셔너리로 변환"""
        return {
            'id': self.id,
            'name': self.name,
            'slug': self.slug,
            'post_count': len(self.posts)
        }

# 다대다 관계를 위한 연결 테이블
post_tags = db.Table('post_tags',
    db.Column('post_id', db.Integer, db.ForeignKey('posts.id'), primary_key=True),
    db.Column('tag_id', db.Integer, db.ForeignKey('tags.id'), primary_key=True),
    db.Column('created_at', db.DateTime, default=datetime.utcnow)
)

class Comment(db.Model):
    """댓글 모델"""
    __tablename__ = 'comments'
    
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    is_approved = db.Column(db.Boolean, default=False, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # 외래키
    post_id = db.Column(db.Integer, db.ForeignKey('posts.id'), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    parent_id = db.Column(db.Integer, db.ForeignKey('comments.id'), nullable=True, index=True)
    
    # 자기 참조 관계 (대댓글)
    replies = db.relationship('Comment', backref=db.backref('parent', remote_side=[id]), lazy='dynamic')
    
    def __repr__(self):
        return f'<Comment {self.id}>'
    
    def to_dict(self):
        """댓글 정보를 딕셔너리로 변환"""
        return {
            'id': self.id,
            'content': self.content,
            'is_approved': self.is_approved,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'author': self.author.username,
            'post_id': self.post_id,
            'parent_id': self.parent_id,
            'reply_count': self.replies.count()
        }

class AIWriterPrompt(db.Model):
    """AI 작성기용 프롬프트 템플릿"""
    __tablename__ = 'ai_writer_prompts'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)  # 프롬프트 이름
    type = db.Column(db.String(50), nullable=False)   # title, content, image 등
    template = db.Column(db.Text, nullable=False)     # 프롬프트 템플릿
    variables = db.Column(db.JSON)                     # 필요한 변수 목록
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    def __repr__(self):
        return f'<AIWriterPrompt {self.name}>'
    
    def to_dict(self):
        """프롬프트 정보를 딕셔너리로 변환"""
        return {
            'id': self.id,
            'name': self.name,
            'type': self.type,
            'template': self.template,
            'variables': self.variables,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }

class AIWriterSession(db.Model):
    """AI 작성기 세션 (저장/불러오기용)"""
    __tablename__ = 'ai_writer_sessions'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=True)  # 세션 이름
    
    # 단계별 데이터 저장
    step0_data = db.Column(db.JSON)  # 브랜딩/가치입증 정보
    step1_data = db.Column(db.JSON)  # 글의 뼈대
    step2_data = db.Column(db.JSON)  # 옵션 설정
    step3_data = db.Column(db.JSON)  # 세부 설정
    
    is_completed = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # 관계 설정
    user = db.relationship('User', backref='ai_sessions')
    contents = db.relationship('AIGeneratedContent', backref='session', lazy='dynamic', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<AIWriterSession {self.id}>'
    
    def to_dict(self):
        """세션 정보를 딕셔너리로 변환"""
        return {
            'id': self.id,
            'name': self.name,
            'step0_data': self.step0_data,
            'step1_data': self.step1_data,
            'step2_data': self.step2_data,
            'step3_data': self.step3_data,
            'is_completed': self.is_completed,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'content_count': self.contents.count()
        }

class AIGeneratedContent(db.Model):
    """AI로 생성된 콘텐츠"""
    __tablename__ = 'ai_generated_contents'
    
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('ai_writer_sessions.id'), nullable=True, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    
    # 생성 요청 데이터
    request_data = db.Column(db.JSON)  # 전체 입력 데이터
    
    # 생성된 콘텐츠
    titles = db.Column(db.JSON)        # 생성된 제목들 리스트
    selected_title = db.Column(db.String(200))
    content = db.Column(db.Text)       # 생성된 본문
    images = db.Column(db.JSON)        # 생성된 이미지 URL들
    
    # 상태 관리
    # pending, generating, completed, failed, deleted(소프트 삭제)
    status = db.Column(db.String(50), default='pending', nullable=False, index=True)
    error_message = db.Column(db.Text)
    generation_time = db.Column(db.Float)  # 생성에 걸린 시간(초)
    
    # 생성 작업 ID (백그라운드 작업 추적용)
    task_id = db.Column(db.String(100), unique=True, index=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    completed_at = db.Column(db.DateTime)
    
    # 관계 설정
    user = db.relationship('User', backref='ai_contents')
    
    def __repr__(self):
        return f'<AIGeneratedContent {self.id}>'
    
    def to_dict_summary(self):
        """목록용 경량화된 콘텐츠 정보"""
        return {
            'id': self.id,
            'session_id': self.session_id,
            'request_data': self.request_data,  # 필터링과 표시를 위해 필요
            'selected_title': self.selected_title,
            'content': self.content[:200] + '...' if self.content and len(self.content) > 200 else self.content,  # 처음 200자만
            'status': self.status,
            'generation_time': self.generation_time,
            'created_at': self.created_at.isoformat(),
            'user': self.user.username
        }
    
    def to_dict(self):
        """상세보기용 전체 콘텐츠 정보를 딕셔너리로 변환"""
        from app.utils.markdown_helper import safe_markdown
        
        return {
            'id': self.id,
            'session_id': self.session_id,
            'request_data': self.request_data,
            'titles': self.titles,
            'selected_title': self.selected_title,
            'content': self.content,
            'content_html': safe_markdown(self.content) if self.content else None,  # 마크다운 렌더링된 HTML
            'images': self.images,
            'status': self.status,
            'error_message': self.error_message,
            'generation_time': self.generation_time,
            'task_id': self.task_id,
            'created_at': self.created_at.isoformat(),
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'user': self.user.username
        }

class BillingProfile(db.Model):
    """빌링 프로파일 모델 - 정기결제용 결제 수단 정보"""
    __tablename__ = 'billing_profiles'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    provider = db.Column(db.String(50), nullable=False)  # 결제대행사 (tosspayments)
    channel_key = db.Column(db.String(200), nullable=False)  # 포트원 채널 키
    mid = db.Column(db.String(100), nullable=True)  # 상점아이디
    customer_id = db.Column(db.String(100), nullable=True)  # 고객 ID
    billing_key = db.Column(db.String(255), nullable=False, unique=True, index=True)  # 빌링 키
    status = db.Column(db.String(30), nullable=False, index=True)  # active, inactive, expired
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # 관계 설정
    user = db.relationship('User', backref='billing_profiles')
    subscriptions = db.relationship('Subscription', backref='billing_profile', lazy='dynamic', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<BillingProfile {self.id}>'
    
    def to_dict(self):
        """빌링 프로파일 정보를 딕셔너리로 변환"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'provider': self.provider,
            'channel_key': self.channel_key,
            'mid': self.mid,
            'customer_id': self.customer_id,
            'billing_key': self.billing_key,
            'status': self.status,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }

class Subscription(db.Model):
    """구독 모델 - 정기결제 구독 정보"""
    __tablename__ = 'subscriptions'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    billing_profile_id = db.Column(db.Integer, db.ForeignKey('billing_profiles.id'), nullable=False, index=True)
    plan_code = db.Column(db.String(50), nullable=False)  # text_only_30, text_only_60, premium_30 등
    plan_name = db.Column(db.String(100), nullable=False)  # 플랜 이름
    amount = db.Column(db.Integer, nullable=False)  # 결제 금액 (원)
    currency = db.Column(db.String(10), nullable=False, default='KRW')  # 통화
    payment_id = db.Column(db.String(100), nullable=True, index=True)  # 최근 결제 ID
    order_name = db.Column(db.String(200), nullable=True)  # 주문명
    status = db.Column(db.String(30), nullable=False, index=True)  # active, paused, cancelled, expired
    next_billing_at = db.Column(db.DateTime, nullable=True)  # 다음 결제일
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # 관계 설정
    user = db.relationship('User', backref='subscriptions')
    
    def __repr__(self):
        return f'<Subscription {self.id}>'
    
    def to_dict(self):
        """구독 정보를 딕셔너리로 변환"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'billing_profile_id': self.billing_profile_id,
            'plan_code': self.plan_code,
            'plan_name': self.plan_name,
            'amount': self.amount,
            'currency': self.currency,
            'payment_id': self.payment_id,
            'order_name': self.order_name,
            'status': self.status,
            'next_billing_at': self.next_billing_at.isoformat() if self.next_billing_at else None,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }


class SystemSetting(db.Model):
    """전역 시스템 설정 저장용 모델 (키-값)"""
    __tablename__ = 'system_settings'

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False, index=True)
    value = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f'<SystemSetting {self.key}>'


class CreditTransaction(db.Model):
    """크레딧 거래 내역 (증감 기록)"""
    __tablename__ = 'credit_transactions'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    amount = db.Column(db.Float, nullable=False)  # 양수: 지급, 음수: 차감 (소수 허용)
    reason = db.Column(db.String(100), nullable=False)  # signup_bonus, admin_grant, usage 등
    details = db.Column(db.JSON)
    admin_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)  # 관리자가 지급/차감한 경우
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # 관리자 유저 참조 (nullable)
    admin = db.relationship('User', foreign_keys=[admin_id], backref=db.backref('performed_credit_transactions', lazy='dynamic'))

    def __repr__(self):
        return f'<CreditTransaction user={self.user_id} amount={self.amount} reason={self.reason}>'

class CreditBucket(db.Model):
    """크레딧 만료 관리를 위한 버킷 단위 보관 모델

    - 구매/구독 등으로 지급된 크레딧을 버킷으로 저장
    - 사용 시 만료 임박 순으로 차감(선입선출)
    - 만료일 경과 시 남은 잔량은 소멸 처리
    """
    __tablename__ = 'credit_buckets'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    source = db.Column(db.String(50), nullable=False)  # purchase, subscription 등
    reference_id = db.Column(db.String(100), nullable=True)  # 결제ID/구독ID 등
    amount_total = db.Column(db.Float, nullable=False)  # 지급 총량
    amount_used = db.Column(db.Float, nullable=False, default=0.0)  # 사용량
    expires_at = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), nullable=False, default='active')  # active, expired
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 관계
    user = db.relationship('User', backref='credit_buckets')

    def remaining(self):
        total = float(self.amount_total or 0.0)
        used = float(self.amount_used or 0.0)
        rem = total - used
        return rem if rem > 0 else 0.0


class SupportArticle(db.Model):
    """헬프센터 문서/FAQ"""
    __tablename__ = 'support_articles'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False, index=True)
    slug = db.Column(db.String(220), unique=True, nullable=False, index=True)
    content = db.Column(db.Text, nullable=False)
    is_published = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<SupportArticle {self.title}>'

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'slug': self.slug,
            'content': self.content,
            'is_published': self.is_published,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
        }


class SupportTicket(db.Model):
    """문의 티켓"""
    __tablename__ = 'support_tickets'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    subject = db.Column(db.String(200), nullable=False, index=True)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default='open', index=True)  # open, pending, closed
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 관계
    comments = db.relationship('SupportTicketComment', backref='ticket', lazy='dynamic', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<SupportTicket {self.id} {self.subject}>'

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'subject': self.subject,
            'message': self.message,
            'status': self.status,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
        }


class SupportTicketComment(db.Model):
    """문의 티켓 댓글"""
    __tablename__ = 'support_ticket_comments'

    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey('support_tickets.id'), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    content = db.Column(db.Text, nullable=False)
    is_admin = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def __repr__(self):
        return f'<SupportTicketComment {self.id} ticket={self.ticket_id}>'

    def to_dict(self):
        return {
            'id': self.id,
            'ticket_id': self.ticket_id,
            'author_id': self.author_id,
            'content': self.content,
            'is_admin': self.is_admin,
            'created_at': self.created_at.isoformat(),
        }


class Promotion(db.Model):
    """프로모션 코드 마스터"""
    __tablename__ = 'promotions'
    
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(64), nullable=False, unique=True, index=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    start_at = db.Column(db.DateTime, nullable=True, index=True)
    end_at = db.Column(db.DateTime, nullable=True, index=True)
    usage_limit = db.Column(db.Integer, nullable=True)  # NULL이면 무제한
    
    # 즉시 혜택
    immediate_credits = db.Column(db.Integer, nullable=False, default=0)
    immediate_unlimited_days = db.Column(db.Integer, nullable=False, default=0)
    
    # 배수 정책
    double_initial_credits = db.Column(db.Boolean, nullable=False, default=False)  # 첫 결제 2배
    double_initial_period = db.Column(db.Boolean, nullable=False, default=False)  # 첫 결제 크레딧 기간 2배
    double_monthly_credits = db.Column(db.Boolean, nullable=False, default=False)  # 월 충전 2배
    double_months = db.Column(db.Integer, nullable=True)  # 월간 2배 적용 횟수, NULL=무제한
    
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 관계
    user_promotions = db.relationship('UserPromotion', backref='promotion', lazy='dynamic', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Promotion {self.code}>'
    
    def is_valid(self, now=None):
        """프로모션이 현재 유효한지 확인"""
        if now is None:
            now = datetime.utcnow()
        
        if not self.active:
            return False
        
        if self.start_at and now < self.start_at:
            return False
        
        if self.end_at and now > self.end_at:
            return False
        
        # 사용 한도 체크
        if self.usage_limit is not None:
            used_count = UserPromotion.query.filter_by(promotion_id=self.id).count()
            if used_count >= self.usage_limit:
                return False
        
        return True
    
    def to_dict(self):
        return {
            'id': self.id,
            'code': self.code,
            'name': self.name,
            'description': self.description,
            'active': self.active,
            'start_at': self.start_at.isoformat() if self.start_at else None,
            'end_at': self.end_at.isoformat() if self.end_at else None,
            'usage_limit': self.usage_limit,
            'immediate_credits': self.immediate_credits,
            'immediate_unlimited_days': self.immediate_unlimited_days,
            'double_initial_credits': self.double_initial_credits,
            'double_initial_period': self.double_initial_period,
            'double_monthly_credits': self.double_monthly_credits,
            'double_months': self.double_months,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
        }


class UserPromotion(db.Model):
    """사용자별 프로모션 할당/사용 이력"""
    __tablename__ = 'user_promotions'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    promotion_id = db.Column(db.Integer, db.ForeignKey('promotions.id'), nullable=False, index=True)
    code = db.Column(db.String(64), nullable=False)
    status = db.Column(db.String(20), nullable=False, default='active', index=True)  # active, expired, revoked
    assigned_at = db.Column(db.DateTime, nullable=False, server_default=func.now())
    
    # 배수 사용 추적
    initial_bonus_applied = db.Column(db.Boolean, nullable=False, default=False)  # 첫 결제 배수 사용 완료
    monthly_bonus_applied_count = db.Column(db.Integer, nullable=False, default=0)  # 월간 배수 사용 횟수
    last_billing_bonus_at = db.Column(db.DateTime, nullable=True)  # 마지막 월간 배수 적용 일시
    
    # 관계
    user = db.relationship('User', backref='user_promotions')
    
    def __repr__(self):
        return f'<UserPromotion user={self.user_id} code={self.code}>'
    
    def can_apply_monthly_bonus(self):
        """월간 배수 혜택을 적용할 수 있는지 확인"""
        if not self.promotion:
            return False
        
        if not self.promotion.double_monthly_credits:
            return False
        
        # double_months가 NULL이면 무제한
        if self.promotion.double_months is None:
            return True
        
        # 사용 횟수 체크
        return self.monthly_bonus_applied_count < self.promotion.double_months
    
    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'promotion_id': self.promotion_id,
            'code': self.code,
            'status': self.status,
            'assigned_at': self.assigned_at.isoformat(),
            'initial_bonus_applied': self.initial_bonus_applied,
            'monthly_bonus_applied_count': self.monthly_bonus_applied_count,
            'last_billing_bonus_at': self.last_billing_bonus_at.isoformat() if self.last_billing_bonus_at else None,
        }


class PopupNotice(db.Model):
    """사이트 전역 팝업 공지 모델"""
    __tablename__ = 'popup_notices'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False, index=True)
    content = db.Column(db.Text, nullable=True)  # HTML (Summernote)
    image_url = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    priority = db.Column(db.Integer, nullable=False, default=0, index=True)
    start_at = db.Column(db.DateTime, nullable=True, index=True)
    end_at = db.Column(db.DateTime, nullable=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<PopupNotice {self.id} {self.title}>'

    def is_currently_active(self, now=None):
        from datetime import datetime as _dt
        now = now or _dt.utcnow()
        if not self.is_active:
            return False
        if self.start_at and now < self.start_at:
            return False
        if self.end_at and now > self.end_at:
            return False
        return True

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'content': self.content,
            'image_url': self.image_url,
            'is_active': self.is_active,
            'priority': self.priority,
            'start_at': self.start_at.isoformat() if self.start_at else None,
            'end_at': self.end_at.isoformat() if self.end_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class SubscriptionPlan(db.Model):
    """구독 플랜 마스터 테이블"""
    __tablename__ = 'subscription_plans'
    
    id = db.Column(db.Integer, primary_key=True)
    plan_code = db.Column(db.String(50), unique=True, nullable=False, index=True)
    plan_type = db.Column(db.String(20), nullable=False, index=True)  # text_only, premium, custom
    plan_name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    amount = db.Column(db.Integer, nullable=False)  # 월 구독 금액
    credits = db.Column(db.Integer, nullable=False)  # 월 지급 크레딧
    trial_price = db.Column(db.Integer)  # 체험단 비교 가격
    msrp_price = db.Column(db.Integer)  # 정가
    per_unit_price = db.Column(db.Integer)  # 건당 단가
    features = db.Column(db.JSON)  # 플랜 기능 목록
    display_order = db.Column(db.Integer, nullable=False, default=0, index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def to_dict(self):
        """API 응답용 딕셔너리 변환"""
        return {
            'id': self.id,
            'plan_code': self.plan_code,
            'plan_type': self.plan_type,
            'plan_name': self.plan_name,
            'description': self.description,
            'amount': self.amount,
            'credits': self.credits,
            'trial_price': self.trial_price,
            'msrp_price': self.msrp_price,
            'per_unit_price': self.per_unit_price,
            'features': self.features if self.features else [],
            'display_order': self.display_order,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
    
    def __repr__(self):
        return f'<SubscriptionPlan {self.plan_code}: {self.plan_name}>'