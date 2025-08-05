from datetime import datetime
from flask_login import UserMixin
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
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # 관계 설정
    posts = db.relationship('Post', backref='author', lazy='dynamic', cascade='all, delete-orphan')
    comments = db.relationship('Comment', backref='author', lazy='dynamic', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<User {self.username}>'
    
    def to_dict(self):
        """사용자 정보를 딕셔너리로 변환"""
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'full_name': self.full_name,
            'bio': self.bio,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }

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
    
    # 4단계 데이터 저장
    step1_data = db.Column(db.JSON)  # 글의 뼈대
    step2_data = db.Column(db.JSON)  # 신뢰도와 깊이
    step3_data = db.Column(db.JSON)  # 옵션 설정
    step4_data = db.Column(db.JSON)  # 세부 설정
    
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
            'step1_data': self.step1_data,
            'step2_data': self.step2_data,
            'step3_data': self.step3_data,
            'step4_data': self.step4_data,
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
    status = db.Column(db.String(50), default='pending', nullable=False, index=True)  # pending, generating, completed, failed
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