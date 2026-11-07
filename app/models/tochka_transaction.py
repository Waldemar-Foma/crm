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

    # Relations
    student = db.relationship('Student', back_populates='tochka_transactions')   # ✅

    def __repr__(self):
        return f'<TochkaTransaction id={self.id} amount={self.amount} status={self.status}>'