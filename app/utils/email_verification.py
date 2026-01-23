import logging
import secrets
from datetime import datetime, timedelta

from app.utils.email_utils import send_simple_email


logger = logging.getLogger(__name__)


def ensure_email_verification_schema(conn, cursor) -> None:
    """Ensure users.is_email_verified column and email_verification_tokens table exist.

    - Adds users.is_email_verified TINYINT(1) NOT NULL DEFAULT 0 if missing
    - Creates email_verification_tokens table if missing
    """
    # Ensure users.is_email_verified
    added_column = False
    try:
        cursor.execute(
            """
            SELECT COUNT(*) AS cnt FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = 'is_email_verified'
            """
        )
        if (cursor.fetchone() or {}).get('cnt', 0) == 0:
            cursor.execute("ALTER TABLE users ADD COLUMN is_email_verified TINYINT(1) NOT NULL DEFAULT 0")
            conn.commit()
            added_column = True
    except Exception as e:
        logger.error(f"Failed ensuring users.is_email_verified: {e}")

    # On first add, mark legacy email/password users as verified to avoid lockout
    if added_column:
        try:
            cursor.execute("UPDATE users SET is_email_verified = 1 WHERE password IS NOT NULL")
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to backfill is_email_verified for legacy users: {e}")

    # Ensure email_verification_tokens table
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS email_verification_tokens (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                token VARCHAR(128) NOT NULL,
                expires_at DATETIME NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY uq_evt_token (token),
                KEY idx_evt_user (user_id),
                KEY idx_evt_expires (expires_at),
                CONSTRAINT fk_evt_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
            """
        )
        conn.commit()
    except Exception as e:
        logger.error(f"Failed ensuring email_verification_tokens: {e}")


def create_and_store_token(conn, cursor, user_id: int, hours_valid: int = 24) -> tuple[str, datetime]:
    """Create a new verification token for the user and store it.

    Returns: (token, expires_at)
    """
    # Clean old tokens for the user (optional, keeps only latest)
    try:
        cursor.execute("DELETE FROM email_verification_tokens WHERE user_id = %s", (user_id,))
    except Exception:
        # Non-fatal
        pass

    token = secrets.token_urlsafe(32)
    expires_at = datetime.utcnow() + timedelta(hours=hours_valid)
    cursor.execute(
        "INSERT INTO email_verification_tokens (user_id, token, expires_at) VALUES (%s, %s, %s)",
        (user_id, token, expires_at),
    )
    conn.commit()
    return token, expires_at

def build_verification_email(verification_url: str) -> tuple[str, str]:
    """한국어 전용 이메일 인증 제목/본문을 반환한다."""
    subject = '[쏙 AI] 이메일 인증을 완료해 주세요'
    body = (
        '회원가입을 요청해 주셔서 감사합니다.\n\n'
        '아래 링크를 클릭하여 이메일 인증을 완료해 주세요. 링크는 24시간 동안 유효합니다.\n\n'
        f'이메일 인증 완료하기: {verification_url}\n\n'
        '만약 본인이 요청한 것이 아니라면 이 메일을 무시하셔도 됩니다.'
    )
    return subject, body


def send_verification_email(to_email: str, verification_url: str) -> bool:
    """인증 메일을 발송한다(한국어)."""
    subject, body = build_verification_email(verification_url)
    return send_simple_email(to_email, subject, body)


def build_password_reset_email(reset_url: str) -> tuple[str, str]:
    """비밀번호 재설정 이메일 제목/본문을 반환한다."""
    subject = '[쏙 AI] 비밀번호 재설정 요청'
    body = (
        '비밀번호 재설정을 요청하셨습니다.\n\n'
        '아래 링크를 클릭하여 비밀번호를 재설정해 주세요. 링크는 1시간 동안 유효합니다.\n\n'
        f'비밀번호 재설정하기: {reset_url}\n\n'
        '만약 본인이 요청한 것이 아니라면 이 메일을 무시하셔도 됩니다.\n'
        '비밀번호는 변경되지 않습니다.'
    )
    return subject, body


def send_password_reset_email(to_email: str, reset_url: str) -> bool:
    """비밀번호 재설정 메일을 발송한다."""
    subject, body = build_password_reset_email(reset_url)
    return send_simple_email(to_email, subject, body)


def build_username_reminder_email(username: str) -> tuple[str, str]:
    """아이디(로그인 ID) 안내 이메일 제목/본문을 반환한다."""
    subject = '[쏙 AI] 아이디(로그인 ID) 안내'
    body = (
        '아이디(로그인 ID) 찾기를 요청하셨습니다.\n\n'
        f'회원님의 아이디(로그인 ID): {username}\n\n'
        '만약 본인이 요청한 것이 아니라면 이 메일을 무시하셔도 됩니다.'
    )
    return subject, body


def send_username_reminder_email(to_email: str, username: str) -> bool:
    """아이디(로그인 ID) 안내 메일을 발송한다."""
    subject, body = build_username_reminder_email(username)
    return send_simple_email(to_email, subject, body)
