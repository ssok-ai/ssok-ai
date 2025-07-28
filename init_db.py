#!/usr/bin/env python3
"""
데이터베이스 초기화 및 샘플 데이터 생성 스크립트
"""

import os
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from app import create_app, db
from app.models import User, Category, Post, Tag, Comment

def create_sample_data():
    """샘플 데이터 생성"""
    
    # 관리자 사용자 생성
    admin = User(
        username='admin',
        email='admin@alzalblog.com',
        password_hash=generate_password_hash('admin123'),
        full_name='관리자',
        bio='Alzal Blog의 관리자입니다.',
        is_admin=True
    )
    db.session.add(admin)
    
    # 일반 사용자 생성
    users_data = [
        {
            'username': 'writer1',
            'email': 'writer1@example.com',
            'password': 'password123',
            'full_name': '김작가',
            'bio': '기술과 일상을 기록하는 작가입니다.'
        },
        {
            'username': 'blogger',
            'email': 'blogger@example.com',
            'password': 'password123',
            'full_name': '이블로거',
            'bio': '여행과 음식을 좋아하는 블로거입니다.'
        },
        {
            'username': 'developer',
            'email': 'dev@example.com',
            'password': 'password123',
            'full_name': '박개발자',
            'bio': '풀스택 개발자로 일하고 있습니다.'
        }
    ]
    
    users = []
    for user_data in users_data:
        user = User(
            username=user_data['username'],
            email=user_data['email'],
            password_hash=generate_password_hash(user_data['password']),
            full_name=user_data['full_name'],
            bio=user_data['bio']
        )
        users.append(user)
        db.session.add(user)
    
    # 카테고리 생성
    categories_data = [
        {
            'name': '기술',
            'slug': 'tech',
            'description': '프로그래밍, 개발, IT 관련 글들'
        },
        {
            'name': '일상',
            'slug': 'daily',
            'description': '일상 생활과 개인적인 이야기들'
        },
        {
            'name': '여행',
            'slug': 'travel',
            'description': '여행 경험과 추천 장소들'
        },
        {
            'name': '음식',
            'slug': 'food',
            'description': '맛집 리뷰와 요리 레시피'
        },
        {
            'name': '책',
            'slug': 'books',
            'description': '독서 후기와 책 추천'
        }
    ]
    
    categories = []
    for cat_data in categories_data:
        category = Category(
            name=cat_data['name'],
            slug=cat_data['slug'],
            description=cat_data['description']
        )
        categories.append(category)
        db.session.add(category)
    
    # 태그 생성
    tags_data = [
        'Python', 'Flask', 'JavaScript', 'React', 'TailwindCSS',
        '웹개발', '프론트엔드', '백엔드', '데이터베이스', 'MySQL',
        '일상', '생각', '경험', '성장', '학습',
        '서울', '부산', '제주도', '해외여행', '국내여행',
        '카페', '맛집', '레시피', '요리', '디저트',
        '소설', '에세이', '자기계발', '기술서적', '추천도서'
    ]
    
    tags = []
    for tag_name in tags_data:
        tag = Tag(
            name=tag_name,
            slug=tag_name.lower().replace(' ', '-')
        )
        tags.append(tag)
        db.session.add(tag)
    
    db.session.commit()  # 사용자, 카테고리, 태그 먼저 커밋
    
    # 샘플 게시글 생성
    posts_data = [
        {
            'title': 'Flask와 TailwindCSS로 만드는 현대적인 블로그',
            'slug': 'modern-blog-with-flask-tailwindcss',
            'content': '''
# Flask와 TailwindCSS로 만드는 현대적인 블로그

Flask는 Python의 경량 웹 프레임워크로, 간단하면서도 강력한 웹 애플리케이션을 만들 수 있습니다.

## 주요 특징

1. **경량성**: 최소한의 코어만 제공하여 필요한 기능만 추가 가능
2. **유연성**: 다양한 확장 패키지 지원
3. **Jinja2 템플릿**: 강력한 템플릿 엔진 내장

### TailwindCSS의 장점

TailwindCSS는 유틸리티 우선 CSS 프레임워크입니다.

- 빠른 개발 속도
- 일관된 디자인 시스템
- 반응형 디자인 지원
- 커스터마이징 용이

## 결론

Flask와 TailwindCSS의 조합은 현대적이고 아름다운 웹 애플리케이션을 만들기에 완벽한 선택입니다.
''',
            'excerpt': 'Flask와 TailwindCSS를 사용하여 현대적인 블로그 플랫폼을 만드는 방법을 소개합니다.',
            'author': admin,
            'category': categories[0],  # 기술
            'tags': [tags[0], tags[1], tags[4]],  # Python, Flask, TailwindCSS
            'is_published': True,
            'is_featured': True,
            'view_count': 125
        },
        {
            'title': '개발자가 추천하는 효율적인 코딩 습관',
            'slug': 'efficient-coding-habits',
            'content': '''
# 개발자가 추천하는 효율적인 코딩 습관

좋은 코딩 습관은 개발자의 생산성을 크게 향상시킵니다.

## 1. 명확한 변수명 사용

변수명은 그 역할을 명확히 표현해야 합니다.

```python
# 나쁜 예
x = user.get_data()

# 좋은 예
user_profile = user.get_profile_data()
```

## 2. 함수는 한 가지 일만

하나의 함수는 하나의 책임만 가져야 합니다.

## 3. 주석과 문서화

코드 자체로 설명이 어려운 부분은 반드시 주석을 작성하세요.

## 4. 테스트 코드 작성

테스트는 코드의 안정성을 보장합니다.

이러한 습관들을 통해 더 나은 개발자가 될 수 있습니다!
''',
            'excerpt': '생산성 높은 개발자가 되기 위한 필수 코딩 습관들을 소개합니다.',
            'author': users[2],  # developer
            'category': categories[0],  # 기술
            'tags': [tags[5], tags[13], tags[14]],  # 웹개발, 성장, 학습
            'is_published': True,
            'is_featured': False,
            'view_count': 87
        },
        {
            'title': '제주도 3박 4일 여행 후기',
            'slug': 'jeju-travel-review',
            'content': '''
# 제주도 3박 4일 여행 후기

오랜만에 다녀온 제주도 여행 후기를 공유합니다.

## 1일차 - 서귀포 도착

김포공항에서 1시간 반 정도 비행 후 제주공항에 도착했습니다.
렌트카를 빌려 서귀포로 향했어요.

### 점심 - 흑돼지 맛집

서귀포에 도착해서 유명한 흑돼지 맛집에서 점심을 먹었습니다.
정말 부드럽고 맛있었어요!

## 2일차 - 한라산 등반

한라산 백록담 코스로 등반했습니다.
생각보다 힘들었지만 정상에서 본 경치는 정말 장관이었어요.

## 3일차 - 해변 드라이브

동쪽 해안선을 따라 드라이브를 즐겼습니다.
성산일출봉, 우도 등을 둘러봤어요.

## 4일차 - 쇼핑과 출발

마지막 날에는 쇼핑을 하고 공항으로 향했습니다.

제주도는 언제 와도 좋은 곳인 것 같아요!
''',
            'excerpt': '아름다운 제주도에서의 3박 4일 여행 경험을 공유합니다.',
            'author': users[1],  # blogger
            'category': categories[2],  # 여행
            'tags': [tags[17], tags[18]],  # 제주도, 국내여행
            'is_published': True,
            'is_featured': True,
            'view_count': 203
        },
        {
            'title': '집에서 만드는 간단한 파스타 레시피',
            'slug': 'simple-pasta-recipe',
            'content': '''
# 집에서 만드는 간단한 파스타 레시피

요리 초보도 쉽게 만들 수 있는 파스타 레시피를 소개합니다.

## 재료 (2인분)

- 스파게티 면 200g
- 올리브오일 3큰술
- 마늘 3쪽
- 양파 1/2개
- 토마토 2개
- 바질 잎 몇 장
- 파마산 치즈
- 소금, 후추

## 만드는 방법

### 1단계: 면 삶기
큰 냄비에 물을 끓이고 소금을 넣은 후 스파게티를 삶습니다.

### 2단계: 소스 만들기
팬에 올리브오일을 두르고 다진 마늘을 볶습니다.
양파를 넣고 투명해질 때까지 볶아주세요.

### 3단계: 토마토 추가
토마토를 넣고 으깨가며 볶습니다.
바질과 조미료로 간을 맞춰주세요.

### 4단계: 완성
삶은 면과 소스를 섞고 파마산 치즈를 뿌려 완성!

집에서도 맛있는 파스타를 즐기세요 🍝
''',
            'excerpt': '요리 초보도 쉽게 따라 할 수 있는 맛있는 파스타 레시피입니다.',
            'author': users[1],  # blogger
            'category': categories[3],  # 음식
            'tags': [tags[22], tags[23]],  # 레시피, 요리
            'is_published': True,
            'is_featured': False,
            'view_count': 156
        },
        {
            'title': '개발자가 읽어야 할 추천 도서 10선',
            'slug': 'recommended-books-for-developers',
            'content': '''
# 개발자가 읽어야 할 추천 도서 10선

개발자로 성장하는 데 도움이 되는 책들을 추천합니다.

## 기술서적

### 1. 클린 코드
로버트 C. 마틴의 명작. 읽기 좋은 코드 작성법을 배울 수 있습니다.

### 2. 리팩터링
마틴 파울러의 책으로 코드 개선 기법을 다룹니다.

### 3. 디자인 패턴
GoF의 디자인 패턴은 객체지향 설계의 필수서입니다.

## 자기계발

### 4. 프래그매틱 프로그래머
실용적인 프로그래밍 철학을 제시합니다.

### 5. 소프트웨어 장인
개발자의 마인드셋과 태도에 대해 다룹니다.

## 알고리즘

### 6. 알고리즘 문제 해결 전략
프로그래밍 대회를 준비하는 데 좋은 책입니다.

## 기타

### 7. 피플웨어
소프트웨어 프로젝트의 인간적 요소를 다룹니다.

### 8. 맨먼스 미신
소프트웨어 프로젝트 관리의 고전입니다.

### 9. 조엘 온 소프트웨어
소프트웨어 개발에 대한 통찰력 있는 에세이집입니다.

### 10. 해커와 화가
폴 그레이엄의 에세이로 창의적 사고를 기를 수 있습니다.

지속적인 학습이 개발자의 핵심 역량입니다!
''',
            'excerpt': '개발자의 성장에 도움이 되는 필독서 10권을 소개합니다.',
            'author': users[2],  # developer
            'category': categories[4],  # 책
            'tags': [tags[27], tags[28], tags[29]],  # 자기계발, 기술서적, 추천도서
            'is_published': True,
            'is_featured': True,
            'view_count': 94
        }
    ]
    
    # 게시글 생성
    for i, post_data in enumerate(posts_data):
        published_at = datetime.utcnow() - timedelta(days=len(posts_data) - i)
        
        post = Post(
            title=post_data['title'],
            slug=post_data['slug'],
            content=post_data['content'],
            excerpt=post_data['excerpt'],
            author=post_data['author'],
            category=post_data['category'],
            is_published=post_data['is_published'],
            is_featured=post_data['is_featured'],
            view_count=post_data['view_count'],
            published_at=published_at
        )
        
        # 태그 추가
        for tag in post_data['tags']:
            post.tags.append(tag)
        
        db.session.add(post)
    
    db.session.commit()
    
    # 댓글 생성
    posts = Post.query.all()
    for post in posts[:3]:  # 처음 3개 게시글에만 댓글 추가
        comment1 = Comment(
            content='정말 유용한 정보네요! 감사합니다.',
            post=post,
            author=users[0],
            is_approved=True
        )
        db.session.add(comment1)
        
        comment2 = Comment(
            content='저도 비슷한 경험이 있어서 공감됩니다.',
            post=post,
            author=users[1],
            is_approved=True
        )
        db.session.add(comment2)
    
    db.session.commit()
    print("✅ 샘플 데이터가 성공적으로 생성되었습니다!")

def init_database():
    """데이터베이스 초기화"""
    
    app = create_app(os.getenv('FLASK_CONFIG') or 'default')
    
    with app.app_context():
        # 모든 테이블 생성
        db.create_all()
        print("✅ 데이터베이스 테이블이 생성되었습니다!")
        
        # 기존 데이터 확인
        if User.query.count() > 0:
            print("⚠️  데이터베이스에 이미 데이터가 존재합니다.")
            response = input("기존 데이터를 삭제하고 새로 생성하시겠습니까? (y/N): ")
            if response.lower() != 'y':
                print("❌ 초기화가 취소되었습니다.")
                return
            
            # 모든 테이블 삭제 후 재생성
            db.drop_all()
            db.create_all()
            print("🔄 데이터베이스가 초기화되었습니다!")
        
        # 샘플 데이터 생성
        create_sample_data()
        
        print("\n🎉 데이터베이스 초기화가 완료되었습니다!")
        print("\n📋 생성된 계정 정보:")
        print("👑 관리자: admin / admin123")
        print("👤 작가: writer1 / password123")
        print("👤 블로거: blogger / password123") 
        print("👤 개발자: developer / password123")
        print("\n🌐 애플리케이션을 실행하려면: python app.py")

if __name__ == '__main__':
    init_database() 