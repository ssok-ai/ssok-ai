"""
AI Writer 프롬프트 점검 스크립트
용도: 현재 DB에 들어있는 ai_writer_prompts를 종류별로 조회/출력

실행:
  python scripts/print_ai_writer_prompts.py
"""
import os
import sys

# 프로젝트 루트 추가
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.append(ROOT)

from app import create_app, db
from app.models import AIWriterPrompt


def main():
    app = create_app()
    with app.app_context():
        types = [
            'title',
            'system_title',
            'content',
            'system_content',
            'system_content_informational',
            'image',
        ]

        print("================ AI WRITER PROMPTS ================")
        for t in types:
            prompts = AIWriterPrompt.query.filter_by(type=t).order_by(AIWriterPrompt.id.asc()).all()
            print(f"\n## type={t} (count={len(prompts)})")
            for p in prompts:
                name = (p.name or '').strip()
                tmpl_preview = ((p.template or '').strip().replace('\n', ' '))[:120]
                print(f"- id={p.id}, name='{name}', active={p.is_active}, vars={p.variables}")
                print(f"  template: {tmpl_preview}{' …' if len((p.template or '')) > 120 else ''}")

        print("\nDone.")


if __name__ == '__main__':
    main()


