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
    - SMTP_USER
    - SMTP_PASSWORD
    - SENDER_EMAIL (기본: noreply@alzal.kr)
    """
    try:
        smtp_server = os.environ.get('SMTP_SERVER', 'smtp.gmail.com')
        smtp_port = int(os.environ.get('SMTP_PORT', 587))
        smtp_user = os.environ.get('SMTP_USER')
        smtp_password = os.environ.get('SMTP_PASSWORD')

        sender_email = os.environ.get('SENDER_EMAIL', 'noreply@alzal.kr')

        message = MIMEMultipart()
        message['From'] = sender_email
        message['To'] = to_email
        message['Subject'] = subject
        message.attach(MIMEText(body, 'plain'))

        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(message)

        return True
    except Exception as e:
        logger.error(f"이메일 발송 실패: {e}")
        return False