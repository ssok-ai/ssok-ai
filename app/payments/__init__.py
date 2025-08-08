from flask import Blueprint

# 결제 블루프린트 생성
payments_bp = Blueprint('payments', __name__, url_prefix='/payments')

from app.payments import routes
