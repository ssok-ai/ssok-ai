import os
import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart


logger = logging.getLogger(__name__)


def send_simple_email(to_email: str, subject: str, body: str) -> bool:
    """SMTP를 통한 단순 텍스트 이메일 발송 유틸.

    환경변수:
    - SMTP_SERVER (기본: smtp.gmail.com)
    - SMTP_PORT (기본: 587)
    - SMTP_USER (필수)
    - SMTP_PASSWORD (필수)
    - SENDER_EMAIL (기본: noreply@alzal.kr)
    """
    try:
        smtp_server = os.environ.get('SMTP_SERVER', 'smtp.gmail.com')
        smtp_port = int(os.environ.get('SMTP_PORT', 587))
        smtp_user = os.environ.get('SMTP_USER')
        smtp_password = os.environ.get('SMTP_PASSWORD')

        # 필수 환경 변수 체크
        if not smtp_user or not smtp_password:
            logger.error("SMTP 인증 정보 누락: SMTP_USER 또는 SMTP_PASSWORD 환경변수가 설정되지 않았습니다.")
            return False

        sender_email = os.environ.get('SENDER_EMAIL', 'noreply@alzal.kr')

        # 이메일 주소 형식 간단 검증
        if not to_email or '@' not in to_email:
            logger.error(f"잘못된 이메일 주소 형식: {to_email}")
            return False

        message = MIMEMultipart()
        message['From'] = sender_email
        message['To'] = to_email
        message['Subject'] = subject
        message.attach(MIMEText(body, 'plain'))

        with smtplib.SMTP(smtp_server, smtp_port, timeout=30) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(message)

        logger.info(f"이메일 발송 성공: {to_email} (제목: {subject})")
        return True
    except smtplib.SMTPAuthenticationError as e:
        logger.error(f"SMTP 인증 실패: {e} - Gmail 사용 시 앱 비밀번호를 사용하세요.")
        return False
    except smtplib.SMTPRecipientsRefused as e:
        logger.error(f"수신자 거부됨: {to_email} - {e}")
        return False
    except smtplib.SMTPException as e:
        logger.error(f"SMTP 오류: {e}")
        return False
    except Exception as e:
        logger.error(f"이메일 발송 실패 (알 수 없는 오류): {e}", exc_info=True)
        return False


def send_customer_inquiry_email(user_id: int, user_email: str, subject: str, category: str, priority: str, message: str) -> bool:
    """고객 문의 메일을 담당자(들)에게 발송.
    
    Args:
        user_id: 고객 ID
        user_email: 고객 이메일
        subject: 문의 제목
        category: 카테고리
        priority: 긨급도
        message: 문의 내용
    
    환경변수:
    - SUPPORT_EMAIL: 담당자 이메일 주소 (쉼표로 구분하여 여러 명 가능)
      예: support@alzal.kr,admin@alzal.kr
      기본값: support@alzal.kr
    """
    support_emails_raw = os.environ.get('SUPPORT_EMAIL', 'support@alzal.kr')
    # 쉼표로 구분된 이메일 주소를 리스트로 변환하고 공백 제거
    support_emails = [email.strip() for email in support_emails_raw.split(',') if email.strip()]
    
    email_subject = '[쏙AI] 고객센터 문의 접수되었습니다.'
    
    email_body = f"""고객센터에 새로운 문의가 접수되었습니다.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

고객 ID: {user_id}
고객 이메일: {user_email}
제목: {subject}
카테고리: {category}
긴급도: {priority}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

문의 내용:
{message}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

본 메일은 쏙AI 고객센터 시스템에서 자동으로 발송되었습니다.
"""
    
    # 여러 담당자에게 순차적으로 발송
    success_count = 0
    for support_email in support_emails:
        try:
            if send_simple_email(support_email, email_subject, email_body):
                success_count += 1
        except Exception as e:
            logger.error(f"이메일 발송 실패 ({support_email}): {e}")
    
    # 최소 1명 이상에게 성공적으로 발송되었으면 True 반환
    return success_count > 0