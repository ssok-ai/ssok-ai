import os
import threading
import time
from datetime import datetime, timedelta
from typing import List

from flask import current_app

# 앱 컨텍스트 내부에서만 임포트 (순환참조 방지)
# from app import db
# from app.models import AIGeneratedContent


def _web_path_to_local_path(web_path: str) -> str:
    """
    웹 경로("/static/...")를 로컬 파일 경로("app/static/...")로 변환한다.
    기타 경로는 원본을 반환한다.
    """
    if not isinstance(web_path, str) or not web_path:
        return web_path

    cleaned = web_path.split('?')[0].strip()
    if cleaned.startswith('/static/'):
        # Windows에서도 동작하도록 경로 구분자 정규화
        local = os.path.join('app', cleaned.lstrip('/'))
        return os.path.normpath(local)
    return cleaned


def _delete_files_safely(paths: List[str]) -> None:
    """
    주어진 파일 경로 목록을 안전하게 삭제한다. 파일이 없으면 무시한다.
    """
    for p in paths or []:
        try:
            local = _web_path_to_local_path(p)
            if not local:
                continue
            if os.path.isfile(local):
                os.remove(local)
        except Exception:
            # 삭제 실패는 무시 (로그 노이즈 방지)
            pass


def cleanup_expired_ai_contents(days: int = 30) -> int:
    """
    생성 후 N일 지난 AI 콘텐츠를 소프트 삭제하고, 연결된 이미지 파일들을 실제로 삭제한다.

    Returns: 처리된 레코드 수
    """
    from app import db  # 지연 임포트
    from app.models import AIGeneratedContent  # 지연 임포트

    now = datetime.utcnow()
    cutoff = now - timedelta(days=days)

    # 'deleted'가 아닌 오래된 레코드 대상
    targets = (
        AIGeneratedContent.query
        .filter(AIGeneratedContent.created_at <= cutoff)
        .filter(AIGeneratedContent.status != 'deleted')
        .all()
    )

    processed = 0
    for content in targets:
        try:
            # 이미지 파일 실제 삭제
            images = content.images or []
            _delete_files_safely(images)

            # 소프트 삭제 표시 및 이미지 목록 비움
            content.status = 'deleted'
            content.images = []

            db.session.add(content)
            processed += 1
        except Exception:
            # 개별 레코드 실패는 건너뛰고 다음으로 진행
            db.session.rollback()
        else:
            # batch로 커밋하기보다는 각 항목별 커밋으로 보수적으로 처리
            try:
                db.session.commit()
            except Exception:
                db.session.rollback()

    return processed


_scheduler_started = False


def start_ai_content_cleanup_scheduler(app, interval_seconds: int = 3600, days: int = 30) -> None:
    """
    백그라운드 스케줄러 시작. interval_seconds 간격으로 만료 콘텐츠 정리를 수행한다.
    앱 프로세스당 1회만 시작된다.
    """
    global _scheduler_started
    if _scheduler_started:
        return

    def _worker():
        # 첫 실행은 약간 지연 후 수행 (앱 기동 직후 과부하 방지)
        time.sleep(10)
        while True:
            try:
                with app.app_context():
                    cleanup_expired_ai_contents(days=days)
            except Exception:
                # 스케줄러 예외는 삼켜서 멈추지 않도록 함
                pass
            time.sleep(max(60, int(interval_seconds)))

    t = threading.Thread(target=_worker, name='ai-content-cleanup', daemon=True)
    t.start()
    _scheduler_started = True


