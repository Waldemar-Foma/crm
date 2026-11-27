from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import (
    Student, ClientWallet, TutorWallet,
    TochkaTransaction, User, StudentSubject
)
from app.models.enums import (
    Role, TochkaPaymentStatus, TochkaOperationType, PayoutStatus
)
from app.api.decorators import api_protected
from app.services.tochka_service import TochkaService
from app.services.balance_service import BalanceService
from app.services.console_service import ConsoleService
from app.services.offer_service import OfferService
from app.services.notification_service import NotificationService
from decimal import Decimal
from app.utils.datetime_utils import DateTimeUtils

wallet_api_bp = Blueprint('wallet_api', __name__)


# ============================================================
# CLIENT WALLET (ученик / родитель)
# ============================================================

def _owned_student_id():
    """Баланс клиента: ученик и родитель — своё дело, менеджер — свои ученики, репетитор — нет."""
    from app.utils.permissions import user_can_access_student

    if current_user.role in (Role.STUDENT.value, Role.PARENT.value):
        student_id = current_user.student_id
    elif current_user.role in (Role.DIRECTOR.value, Role.MANAGER.value):
        student_id = request.args.get('student_id', type=int)
    else:
        return None
    if not student_id or not user_can_access_student(current_user, student_id):
        return None
    return student_id


@wallet_api_bp.route('/client', methods=['GET'])
@login_required
def get_client_wallet():
    """Получить рублёвый баланс клиента (ClientWallet)."""
    student_id = _owned_student_id()
    if not student_id:
        return jsonify({'error': 'Доступ запрещён'}), 403

    wallet = ClientWallet.query.filter_by(student_id=student_id).first()
    if not wallet:
        wallet = ClientWallet(student_id=student_id, balance=Decimal('0.00'))
        db.session.add(wallet)
        db.session.commit()

    return jsonify({
        'student_id': student_id,
        'balance': float(wallet.balance or 0),
        'updated_at': wallet.updated_at.isoformat() if wallet.updated_at else None
    })


@wallet_api_bp.route('/client/replenish', methods=['POST'])
@api_protected
def replenish_client_wallet():
    """
    Создать платёжную ссылку для пополнения ClientWallet через Точку.
    Требует accept_offer=True.
    """
    if current_user.role not in (Role.STUDENT.value, Role.PARENT.value):
        return jsonify({'error': 'Только клиент может пополнять'}), 403

    if not current_user.student_id:
        return jsonify({'error': 'Нет привязанного учебного дела'}), 403

    data = request.get_json() or {}
    amount_raw = data.get('amount')
    accept_offer = data.get('accept_offer', False)

    if not amount_raw:
        return jsonify({'error': 'Укажите сумму'}), 400

    try:
        amount = Decimal(str(amount_raw))
    except Exception:
        return jsonify({'error': 'Неверный формат суммы'}), 400

    if amount < TochkaService.MIN_AMOUNT:
        return jsonify({
            'error': f'Минимальная сумма пополнения: {TochkaService.MIN_AMOUNT} ₽'
        }), 400

    if not accept_offer:
        return jsonify({'error': 'Необходимо принять оферту и правила ИП'}), 400

    student = Student.query.get(current_user.student_id)
    if not student:
        return jsonify({'error': 'Ученик не найден'}), 404

    # Записываем акцепт оферты
    OfferService.accept_offer_client(
        student_id=student.id,
        client_name=current_user.full_name
    )

    try:
        transaction = TochkaService.create_payment_link(
            student_id=student.id,
            amount=amount,
            operation_type=TochkaOperationType.REPLENISHMENT.value
        )
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400

    return jsonify({
        'success': True,
        'transaction_id': transaction.id,
        'payment_id': transaction.payment_id,
        'payment_link': transaction.payment_link,
        'amount': float(transaction.amount),
        'expires_at': transaction.expires_at.isoformat()
    }), 201


@wallet_api_bp.route('/client/transactions', methods=['GET'])
@login_required
def get_client_transactions():
    """История транзакций клиента."""
    student_id = _owned_student_id()
    if not student_id:
        return jsonify({'error': 'Доступ запрещён'}), 403

    txns = TochkaTransaction.query.filter_by(
        student_id=student_id
    ).order_by(TochkaTransaction.created_at.desc()).limit(50).all()

    return jsonify({
        'transactions': [{
            'id': t.id,
            'amount': float(t.amount),
            'operation_type': t.operation_type,
            'status': t.status,
            'payment_link': t.payment_link,
            'created_at': DateTimeUtils.utc_iso(t.created_at) or None,
            'paid_at': DateTimeUtils.utc_iso(t.paid_at) or None,
            'expires_at': DateTimeUtils.utc_iso(t.expires_at) or None,
        } for t in txns]
    })


# ============================================================
# TUTOR WALLET (репетитор)
# ============================================================

@wallet_api_bp.route('/tutor', methods=['GET'])
@login_required
def get_tutor_wallet():
    """Кошелёк репетитора: frozen + available."""
    if current_user.role == Role.TUTOR.value:
        tutor_id = current_user.id
    elif current_user.role == Role.DIRECTOR.value:
        tutor_id = request.args.get('tutor_id', type=int)
    elif current_user.role == Role.MANAGER.value:
        tutor_id = request.args.get('tutor_id', type=int)
        tutor = User.query.get(tutor_id) if tutor_id else None
        if not tutor or tutor.role != Role.TUTOR.value or tutor.manager_id != current_user.id:
            return jsonify({'error': 'Доступ запрещён'}), 403
    else:
        return jsonify({'error': 'Доступ запрещён'}), 403

    if not tutor_id:
        return jsonify({'error': 'Укажите tutor_id'}), 400
    if current_user.role == Role.DIRECTOR.value:
        tutor = User.query.get(tutor_id)
        if not tutor or tutor.role != Role.TUTOR.value:
            return jsonify({'error': 'Репетитор не найден'}), 404

    wallet = TutorWallet.query.filter_by(tutor_id=tutor_id).first()
    if not wallet:
        wallet = TutorWallet(tutor_id=tutor_id)
        db.session.add(wallet)
        db.session.commit()

    return jsonify({
        'tutor_id': tutor_id,
        'frozen_balance': wallet.frozen_balance or 0,
        'available_balance': wallet.available_balance or 0,
        'total_withdrawn': wallet.total_withdrawn or 0,
        'updated_at': wallet.updated_at.isoformat() if wallet.updated_at else None
    })


@wallet_api_bp.route('/tutor/withdraw', methods=['POST'])
@api_protected
def withdraw_tutor_funds():
    """Репетитор выводит средства на карту самозанятого."""
    if current_user.role != Role.TUTOR.value:
        return jsonify({'error': 'Только репетитор может выводить'}), 403

    data = request.get_json() or {}
    amount = data.get('amount')

    if amount is not None:
        try:
            amount = int(amount)
        except (TypeError, ValueError):
            return jsonify({'error': 'Неверная сумма'}), 400

    try:
        result = ConsoleService.withdraw_tutor_funds(
            tutor_id=current_user.id,
            amount=amount
        )
        db.session.commit()
        return jsonify({
            'success': True,
            'withdrawn': result['withdrawn'],
            'new_available': result['new_available'],
            'total_withdrawn': result['total_withdrawn']
        })
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400


@wallet_api_bp.route('/tutor/earnings', methods=['GET'])
@login_required
def get_tutor_earnings():
    """История начислений репетитора (без ставок)."""
    if current_user.role != Role.TUTOR.value:
        return jsonify({'error': 'Доступ запрещён'}), 403

    from app.models import Lesson

    lessons = Lesson.query.filter(
        Lesson.tutor_id == current_user.id,
        Lesson.tutor_earned_rub > 0,
        Lesson.is_rolled_back == False
    ).order_by(Lesson.scheduled_at.desc()).limit(100).all()

    status_map = {
        PayoutStatus.PENDING.value: 'Ожидает',
        PayoutStatus.FROZEN.value: 'В заморозке',
        PayoutStatus.AVAILABLE.value: 'Готово к выводу',
        PayoutStatus.PAID.value: 'Выплачено',
    }

    return jsonify({
        'earnings': [{
            'id': l.id,
            'date': DateTimeUtils.format_date(DateTimeUtils.to_user_timezone(l.scheduled_at, DateTimeUtils.viewer_timezone())),
            'subject': l.student_subject.subject.full_name
                if l.student_subject and l.student_subject.subject
                else '—',
            'duration_hours': float(l.duration_hours),
            'earned_rub': l.tutor_earned_rub,
            'payout_status': l.payout_status,
            'payout_status_label': status_map.get(l.payout_status, l.payout_status),
        } for l in lessons]
    })


# ============================================================
# TUTOR: СОЗДАНИЕ СЧЁТА УЧЕНИКУ
# ============================================================

@wallet_api_bp.route('/tutor/debt/<int:student_id>', methods=['GET'])
@login_required
def get_student_debt(student_id):
    """
    Возвращает задолженность ученика перед текущим репетитором.
    """
    if current_user.role != Role.TUTOR.value:
        return jsonify({'error': 'Доступ только для репетитора'}), 403

    # Проверка: есть ли StudentSubject связь tutor↔student
    has_relation = StudentSubject.query.filter_by(
        student_id=student_id,
        tutor_id=current_user.id,
    ).first()
    if not has_relation:
        return jsonify({'error': 'Этот ученик не ваш'}), 403

    subjects = BalanceService.billable_subjects(
        student_id=student_id,
        tutor_id=current_user.id,
    )
    pending = BalanceService.get_pending_invoice(student_id)
    total_hours = round(sum(row['hours'] for row in subjects), 2)

    return jsonify({
        'success': True,
        'subjects': subjects,
        'total_hours': total_hours,
        'has_pending_invoice': pending is not None,
        'pending_invoice': {
            'transaction_id': pending.id,
            'payment_link': pending.payment_link,
            'expires_at': pending.expires_at.isoformat()
                if pending.expires_at else None,
        } if pending else None,
    })


@wallet_api_bp.route('/tutor/create-invoice', methods=['POST'])
@api_protected
def create_invoice_for_student():
    """
    Репетитор создаёт счёт на оплату задолженности ученика.

    Body:
        - student_id (int)
        - force_new (bool, опционально) — принудительно пересоздать,
          если есть PENDING с устаревшей суммой
    """
    if current_user.role != Role.TUTOR.value:
        return jsonify({'error': 'Доступ только для репетитора'}), 403

    data = request.get_json() or {}
    student_id = data.get('student_id')
    force_new = bool(data.get('force_new', False))
    items = data.get('items') or []

    if not student_id:
        return jsonify({'error': 'Укажите student_id'}), 400

    # Проверка: есть ли StudentSubject связь tutor↔student
    has_relation = StudentSubject.query.filter_by(
        student_id=student_id,
        tutor_id=current_user.id,
    ).first()
    if not has_relation:
        return jsonify({'error': 'Этот ученик не ваш'}), 403

    try:
        if items:
            result = TochkaService.create_invoice_from_hours(
                student_id=student_id,
                tutor_id=current_user.id,
                items=items,
                force_new=force_new,
            )
        else:
            result = TochkaService.create_invoice_for_student(
                student_id=student_id,
                tutor_id=current_user.id,
                force_new=force_new,
            )
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400

    return jsonify({
        'success': True,
        'is_new': result['is_new'],
        'old_amount': result['old_amount'],
        'transaction_id': result['transaction_id'],
        'payment_id': result['payment_id'],
        'payment_link': result['payment_link'],
        'hours': result.get('hours'),
        'lines': result.get('lines'),
        'expires_at': result['expires_at'],
        'sandbox': result.get('sandbox', False),
    }), 201


@wallet_api_bp.route('/tutor/send-invoice', methods=['POST'])
@api_protected
def send_invoice_to_student():
    """
    Репетитор отправляет ученику липкое уведомление с ссылкой на оплату.

    Body:
        - student_id (int)
        - transaction_id (int)
    """
    if current_user.role != Role.TUTOR.value:
        return jsonify({'error': 'Доступ только для репетитора'}), 403

    data = request.get_json() or {}
    student_id = data.get('student_id')
    transaction_id = data.get('transaction_id')

    if not student_id or not transaction_id:
        return jsonify({'error': 'Укажите student_id и transaction_id'}), 400

    has_relation = StudentSubject.query.filter_by(
        student_id=student_id,
        tutor_id=current_user.id,
    ).first()
    if not has_relation:
        return jsonify({'error': 'Этот ученик не ваш'}), 403

    txn = TochkaTransaction.query.get(transaction_id)
    if not txn or txn.student_id != student_id:
        return jsonify({'error': 'Транзакция не найдена или не для этого ученика'}), 404

    if txn.status != TochkaPaymentStatus.PENDING.value:
        return jsonify({
            'error': f'Транзакция не активна (статус: {txn.status})'
        }), 400

    # Находим аккаунт STUDENT, привязанный к этому Student
    student_user = User.query.filter_by(
        student_id=student_id,
        role=Role.STUDENT.value,
    ).first()

    if not student_user:
        return jsonify({
            'error': 'У ученика нет аккаунта STUDENT. Уведомление не отправлено.'
        }), 404

    amount_int = int(round(float(txn.amount or 0)))

    message = (
        f'Сумма к оплате: {amount_int} ₽\n'
        f'Оплатить можно по ссылке:\n{txn.payment_link}\n\n'
        f'После оплаты задолженность закроется автоматически.'
    )

    try:
        NotificationService.send(
            user_id=student_user.id,
            title=f'Счёт на оплату от {current_user.full_name}',
            message=message,
            type='warning',
            is_sticky=True,
            link=txn.payment_link,
        )
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Ошибка отправки: {str(e)}'}), 500

    return jsonify({
        'success': True,
        'message': 'Уведомление отправлено ученику',
        'student_user_id': student_user.id,
        'transaction_id': txn.id,
    })


@wallet_api_bp.route('/tutor/simulate-payment', methods=['POST'])
@api_protected
def simulate_payment():
    """
    ⚠️ ТОЛЬКО ДЛЯ ПЕСОЧНИЦЫ (TOCHKA_SANDBOX=true).
    Симулирует успешную оплату PENDING-транзакции.
    Полезно для отладки и демонстрации.

    Body: { transaction_id }
    """
    if current_user.role not in (Role.TUTOR.value, Role.DIRECTOR.value, Role.MANAGER.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    data = request.get_json() or {}
    transaction_id = data.get('transaction_id')

    if not transaction_id:
        return jsonify({'error': 'Укажите transaction_id'}), 400

    try:
        result = TochkaService.simulate_payment(transaction_id)
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400

    return jsonify({
        'success': True,
        'result': result,
    })


# ============================================================
# ДИРЕКТОР: задания и выплаты
# ============================================================

@wallet_api_bp.route('/director/payouts', methods=['GET'])
@login_required
def director_payouts():
    if current_user.role != Role.DIRECTOR.value:
        return jsonify({'error': 'Доступ только для руководителя'}), 403
    return jsonify({'success': True, **ConsoleService.payout_readiness()})


@wallet_api_bp.route('/director/issue-tasks', methods=['POST'])
@api_protected
def director_issue_tasks():
    if current_user.role != Role.DIRECTOR.value:
        return jsonify({'error': 'Доступ только для руководителя'}), 403
    try:
        result = ConsoleService.issue_tasks_for_paid_hours(current_user.id)
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400
    return jsonify({'success': True, **result})


@wallet_api_bp.route('/director/pay-tutors', methods=['POST'])
@api_protected
def director_pay_tutors():
    if current_user.role != Role.DIRECTOR.value:
        return jsonify({'error': 'Доступ только для руководителя'}), 403
    data = request.get_json() or {}
    reason = data.get('reason') or (
        'Выплата репетиторам за уже проведённые и оплаченные клиентами часы'
    )
    try:
        result = ConsoleService.pay_issued_tasks(current_user.id, reason)
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400
    return jsonify({'success': True, **result})


# ============================================================
# ADMIN: сводка для директора
# ============================================================

@wallet_api_bp.route('/admin/summary', methods=['GET'])
@login_required
def get_admin_wallet_summary():
    """Сводка по всем кошелькам (только директор)."""
    if current_user.role != Role.DIRECTOR.value:
        return jsonify({'error': 'Доступ запрещён'}), 403

    client_wallets = ClientWallet.query.all()
    total_client_balance = sum(float(w.balance or 0) for w in client_wallets)

    tutor_wallets = TutorWallet.query.all()
    total_frozen = sum(w.frozen_balance or 0 for w in tutor_wallets)
    total_available = sum(w.available_balance or 0 for w in tutor_wallets)
    total_withdrawn = sum(w.total_withdrawn or 0 for w in tutor_wallets)

    paid_txns = TochkaTransaction.query.filter_by(
        status=TochkaPaymentStatus.PAID.value
    ).all()
    total_revenue = sum(float(t.amount or 0) for t in paid_txns)

    pending_txns = TochkaTransaction.query.filter_by(
        status=TochkaPaymentStatus.PENDING.value
    ).count()

    return jsonify({
        'client_wallets': {
            'count': len(client_wallets),
            'total_balance': total_client_balance
        },
        'tutor_wallets': {
            'count': len(tutor_wallets),
            'total_frozen': total_frozen,
            'total_available': total_available,
            'total_withdrawn': total_withdrawn
        },
        'tochka': {
            'paid_count': len(paid_txns),
            'total_revenue': total_revenue,
            'pending_count': pending_txns
        }
    })