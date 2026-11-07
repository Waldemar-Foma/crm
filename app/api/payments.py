from flask import Blueprint, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Student, TochkaTransaction
from app.models.enums import TochkaPaymentStatus

payments_api_bp = Blueprint('payments_api', __name__)


@payments_api_bp.route('/history')
@login_required
def payment_history():
    """История платежей для студента (из TochkaTransaction)."""
    if current_user.role != 'STUDENT':
        return jsonify({'error': 'Доступ запрещён'}), 403

    student = Student.query.filter_by(email=current_user.email).first()
    if not student:
        return jsonify({'payments': []})

    transactions = TochkaTransaction.query.filter_by(
        student_id=student.id,
        status=TochkaPaymentStatus.PAID.value
    ).order_by(TochkaTransaction.paid_at.desc()).limit(50).all()

    payments = []
    for txn in transactions:
        payments.append({
            'id': txn.id,
            'amount': float(txn.amount),
            'operation_type': txn.operation_type,
            'status': txn.status,
            'paid_at': txn.paid_at.strftime('%d.%m.%Y %H:%M') if txn.paid_at else None,
            'payment_link': txn.payment_link,
            'payment_id': txn.payment_id,
        })

    return jsonify({'payments': payments})


@payments_api_bp.route('/pending')
@login_required
def pending_payments():
    """Ожидающие оплаты транзакции."""
    if current_user.role != 'STUDENT':
        return jsonify({'error': 'Доступ запрещён'}), 403

    student = Student.query.filter_by(email=current_user.email).first()
    if not student:
        return jsonify({'payments': []})

    transactions = TochkaTransaction.query.filter_by(
        student_id=student.id,
        status=TochkaPaymentStatus.PENDING.value
    ).order_by(TochkaTransaction.created_at.desc()).all()

    payments = []
    for txn in transactions:
        payments.append({
            'id': txn.id,
            'amount': float(txn.amount),
            'payment_link': txn.payment_link,
            'expires_at': txn.expires_at.strftime('%d.%m.%Y %H:%M') if txn.expires_at else None,
        })

    return jsonify({'payments': payments})