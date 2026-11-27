from app import db
from datetime import datetime
from decimal import Decimal
from app.models.enums import TochkaOperationType, TochkaPaymentStatus


class TochkaTransaction(db.Model):
    """
    Транзакция эквайринга Точка Банка.
    
    Жизненный цикл:
    1. Создаётся при вызове API Точка → payment_link (TTL 3 дня)
    2. Вебхук PAID → зачисление на ClientWallet.balance
    3. Вебхук FAILED/EXPIRED → терминальный статус
    """
    __tablename__ = 'tochka_transactions'

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer,
        db.ForeignKey('students.id'),
        nullable=False,
        index=True
    )
    amount = db.Column(db.Numeric(12, 2), nullable=False)

    operation_type = db.Column(
        db.String(30),
        default=TochkaOperationType.REPLENISHMENT.value,
        nullable=False
    )

    payment_link = db.Column(db.String(500), nullable=False)
    payment_id = db.Column(
        db.String(100),
        unique=True,
        nullable=True,
        index=True
    )

    status = db.Column(
        db.String(30),
        default=TochkaPaymentStatus.PENDING.value,
        nullable=False,
        index=True
    )

    expires_at = db.Column(db.DateTime, nullable=False)
    paid_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # Наш номер заказа (уходит в Точку как paymentLinkId). Уникален.
    # bank_operation_id — operationId банка. В песочнице он одинаковый на все ссылки.
    bank_operation_id = db.Column(db.String(120), nullable=True, index=True)
    line_items = db.Column(db.Text, nullable=True)
    purpose = db.Column(db.String(200), nullable=True)
    receipt_status = db.Column(db.String(40), nullable=True)

    # Relations
    student = db.relationship('Student', back_populates='tochka_transactions')   # ✅

    def __repr__(self):
        return f'<TochkaTransaction id={self.id} amount={self.amount} status={self.status}>'


class TochkaWebhookEvent(db.Model):
    """Идемпотентный ключ уже разобранного вебхука Точки."""
    __tablename__ = 'tochka_webhook_events'

    id = db.Column(db.Integer, primary_key=True)
    event_key = db.Column(db.String(64), unique=True, nullable=False, index=True)
    payment_id = db.Column(db.String(100), nullable=True, index=True)
    operation_id = db.Column(db.String(120), nullable=True)
    status = db.Column(db.String(30), nullable=False)
    amount = db.Column(db.String(40), nullable=True)
    outcome = db.Column(db.String(40), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)