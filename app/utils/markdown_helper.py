"""
마크다운 렌더링 헬퍼 함수들
"""
import markdown
from markdown.extensions import codehilite, fenced_code, tables, toc
import bleach
from markupsafe import Markup

# 허용할 HTML 태그들
ALLOWED_TAGS = [
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    'p', 'br', 'strong', 'em', 'u', 'del', 's',
    'a', 'img', 'ul', 'ol', 'li', 'blockquote',
    'pre', 'code', 'table', 'thead', 'tbody', 'tr', 'th', 'td',
    'div', 'span'
]

# 허용할 HTML 속성들
ALLOWED_ATTRIBUTES = {
    'a': ['href', 'title'],
    'img': ['src', 'alt', 'title', 'width', 'height'],
    'pre': ['class'],
    'code': ['class'],
    'div': ['class'],
    'span': ['class']
}

def render_markdown(text):
    """마크다운을 HTML로 변환"""
    if not text:
        return ''
    
    md = markdown.Markdown(
        extensions=[
            'codehilite',
            'fenced_code', 
            'tables',
            'toc',
            'nl2br'
        ],
        extension_configs={
            'codehilite': {
                'css_class': 'highlight',
                'use_pygments': True
            }
        }
    )
    
    html = md.convert(text)
    return Markup(html)

def safe_markdown(text):
    """안전한 마크다운 렌더링 (HTML 태그 필터링 포함)"""
    if not text:
        return ''
    
    # 마크다운을 HTML로 변환
    html = render_markdown(text)
    
    # HTML 태그 필터링
    clean_html = bleach.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        strip=True
    )
    
    return Markup(clean_html)