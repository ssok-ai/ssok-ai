import json
from .markdown_helper import render_markdown, safe_markdown

def safe_json_dumps(obj, **kwargs):
    """
    한글이 포함된 객체를 JSON 문자열로 안전하게 변환
    """
    return json.dumps(obj, ensure_ascii=False, **kwargs)

def safe_json_loads(s, **kwargs):
    """
    JSON 문자열을 안전하게 객체로 변환
    """
    return json.loads(s, **kwargs) 