import logging
import secrets
from datetime import datetime, timedelta

from utils.email_utils import send_simple_email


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

def build_verification_email(language: str, verification_url: str) -> tuple[str, str]:
    """Return (subject, body) for the verification email in the given language."""
    if language == 'ko':
        subject = '[상세페이지 AI] 이메일 인증을 완료해 주세요'
        body = (
            '회원가입을 요청해 주셔서 감사합니다.\n\n'
            '아래 링크를 클릭하여 이메일 인증을 완료해 주세요. 링크는 24시간 동안 유효합니다.\n\n'
            f'이메일 인증 완료하기: {verification_url}\n\n'
            '만약 본인이 요청한 것이 아니라면 이 메일을 무시하셔도 됩니다.'
        )
        return subject, body
    elif language == 'ja':
        subject = '[상세페이지 AI] メールアドレスの認証をお願いします'
        body = (
            '会員登録をお申し込みいただき、ありがとうございます。\n\n'
            '下記のリンクをクリックしてメールアドレスの認証を完了してください。リンクは24時間有効です。\n\n'
            f'メールアドレス認証を完了する: {verification_url}\n\n'
            'ご本人様が要求されたものでない場合は、このメールを無視してください。'
        )
        return subject, body
    else:
        subject = '[Detail Page AI] Please verify your email address'
        body = (
            'Thanks for signing up!\n\n'
            'Please click the link below to verify your email. The link is valid for 24 hours.\n\n'
            f'Verify Email Address: {verification_url}\n\n'
            'If you did not request this, you can safely ignore this email.'
        )
        return subject, body


def send_verification_email(to_email: str, language: str, verification_url: str) -> bool:
    """Send the verification email using the simple email utility."""
    subject, body = build_verification_email(language, verification_url)
    return send_simple_email(to_email, subject, body)


