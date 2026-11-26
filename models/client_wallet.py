from app import db
from datetime import datetime
from decimal import Decimal


class ClientWallet(db.Model):
    """
    Сквозной рублёвый баланс клиента (единый кошелёк).
    
    Инварианты:
    - Один Student → один ClientWallet
    - Баланс ведётся в рублях, без изоляции по предметам
    - Пополнение и оплата — через Точка Банк
    """
    __tablename__ = 'client_wallets'

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer,
        db.ForeignKey('students.id'),
        nullable=False,
        unique=True,
        index=True
    )
    balance = db.Column(
        db.Numeric(12, 2),
        default=Decimal('0.00'),
        nullable=False
    )
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False
    )

    # Relations
    student = db.relationship('Student', back_populates='wallet')

    def __repr__(self):
        return f'<ClientWallet student_id={self.student_id} balance={self.balance}>'