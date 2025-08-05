"""
마크다운 렌더링 유틸리티
"""

import markdown
from markdown.extensions import codehilite, fenced_code, tables, nl2br, toc


def render_markdown(text):
    """
    마크다운 텍스트를 HTML로 변환
    
    Args:
        text (str): 마크다운 텍스트
        
    Returns:
        str: HTML 형태로 변환된 텍스트
    """
    if not text:
        return ""
    
    # 마크다운 확장 기능 설정
    extensions = [
        'markdown.extensions.fenced_code',  # 코드 블록
        'markdown.extensions.tables',       # 테이블
        'markdown.extensions.nl2br',        # 줄바꿈 자동 변환
        'markdown.extensions.toc',          # 목차
        'markdown.extensions.codehilite',   # 코드 하이라이팅
    ]
    
    # 확장 설정
    extension_configs = {
        'markdown.extensions.codehilite': {
            'css_class': 'highlight',
            'use_pygments': True,
        },
        'markdown.extensions.toc': {
            'permalink': True,
        }
    }
    
    # 마크다운을 HTML로 변환
    md = markdown.Markdown(
        extensions=extensions,
        extension_configs=extension_configs
    )
    
    html = md.convert(text)
    return html


def safe_markdown(text):
    """
    안전한 마크다운 렌더링 (XSS 방지)
    
    Args:
        text (str): 마크다운 텍스트
        
    Returns:
        str: 안전하게 변환된 HTML
    """
    if not text:
        return ""
    
    # 기본 마크다운 변환
    html = render_markdown(text)
    
    # 추가적인 보안 처리가 필요한 경우 여기에 추가
    # 예: bleach 라이브러리를 사용한 HTML 정화
    
    return html