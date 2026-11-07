from flask import Blueprint, render_template, request, redirect, url_for, flash
from datetime import timedelta
from flask_login import login_required, current_user
from app import db
from app.models import (
    User, Student, ClientWallet, TutorWallet,
    TochkaTransaction, Lesson, StudentSubject
)
from app.models.enums import (
    Role, TochkaPaymentStatus, TochkaOperationType, PayoutStatus
)
from decimal import Decimal

wallet_bp = Blueprint('wallet', __name__)


@wallet_bp.route('/')
@login_required
def index():
    """
    Главная страница кошелька.
    Роутинг по ролям:
    - STUDENT/PARENT → ClientWallet (рублёвый баланс)
    - TUTOR → TutorWallet (заморозка/доступно)
    - DIRECTOR/MANAGER → сводка
    """
    role = current_user.role

    # ============================================================
    # КЛИЕНТ (ученик/родитель)
    # ============================================================
    if role in (Role.STUDENT.value, Role.PARENT.value):
        if not current_user.student_id:
            flash('Нет привязанного учебного дела', 'danger')
            return redirect(url_for('dashboard.index'))

        student = Student.query.get(current_user.student_id)
        wallet = ClientWallet.query.filter_by(student_id=student.id).first()

        if not wallet:
            wallet = ClientWallet(student_id=student.id, balance=Decimal('0.00'))
            db.session.add(wallet)
            db.session.commit()

        # Транзакции
        transactions = TochkaTransaction.query.filter_by(
            student_id=student.id
        ).order_by(TochkaTransaction.created_at.desc()).limit(30).all()

        # Неоплаченные занятия (мягкий термин вместо «долг»)
        unpaid_lessons = Lesson.query.filter(
            Lesson.student_id == student.id,
            Lesson.is_paid == False,
            Lesson.outcome.in_(['CONDUCTED', 'CHARGED']),
            Lesson.is_rolled_back == False
        ).order_by(Lesson.scheduled_at.asc()).all()

        # Считаем сумму к оплате
        unpaid_amount = 0
        for lesson in unpaid_lessons:
            if lesson.student_subject:
                unpaid_amount += (
                    lesson.student_subject.client_price *
                    float(lesson.duration_hours)
                )

        return render_template(
            'wallet/client.html',
            title='Мой баланс',
            wallet=wallet,
            transactions=transactions,
            unpaid_lessons=unpaid_lessons,
            unpaid_amount=int(unpaid_amount),
            student=student
        )

    # ============================================================
    # РЕПЕТИТОР
    # ============================================================
    if role == Role.TUTOR.value:
        wallet = TutorWallet.query.filter_by(tutor_id=current_user.id).first()

        if not wallet:
            wallet = TutorWallet(tutor_id=current_user.id)
            db.session.add(wallet)
            db.session.commit()

        # История начислений
        earnings = Lesson.query.filter(
            Lesson.tutor_id == current_user.id,
            Lesson.tutor_earned_rub > 0,
            Lesson.is_rolled_back == False
        ).order_by(Lesson.scheduled_at.desc()).limit(50).all()

        # Статусы для отображения
        status_map = {
            PayoutStatus.PENDING.value: 'Проведён',
            PayoutStatus.FROZEN.value: 'Оплачен клиентом',
            PayoutStatus.AVAILABLE.value: 'Задание',
            PayoutStatus.PAID.value: 'Выплачено',
        }
        hour_counts = {
            'conducted': 0.0,
            'paid': 0.0,
            'task': 0.0,
            'withdrawn': 0.0,
        }
        for lesson in earnings:
            hours = float(lesson.duration_hours or 0)
            if lesson.payout_status == PayoutStatus.PAID.value:
                hour_counts['withdrawn'] += hours
            elif lesson.weekly_task_id:
                hour_counts['task'] += hours
            elif lesson.is_paid:
                hour_counts['paid'] += hours
            else:
                hour_counts['conducted'] += hours

        from collections import defaultdict
        from datetime import datetime
        from app.services.dynamic_rate import quote_rate, context_for

        weeks = defaultdict(lambda: {'hours': 0.0, 'status': 'Проведён', 'start': None})
        for lesson in earnings:
            if not lesson.scheduled_at:
                continue
            day = lesson.scheduled_at.date()
            monday = day - timedelta(days=day.weekday())
            bucket = weeks[monday]
            bucket['start'] = monday
            bucket['hours'] += float(lesson.duration_hours or 0)
            if lesson.payout_status == PayoutStatus.PAID.value:
                bucket['status'] = 'Выплачено'
            elif lesson.weekly_task_id and bucket['status'] != 'Выплачено':
                bucket['status'] = 'Задание'
            elif lesson.is_paid and bucket['status'] == 'Проведён':
                bucket['status'] = 'Оплачен клиентом'
        week_rows = [weeks[key] for key in sorted(weeks, reverse=True)]

        weekly, _days, summer = context_for(current_user.id, None, datetime.utcnow())
        rate_hint = quote_rate('PROGRESS', weekly_hours=weekly, active_days=0, minutes=60, summer=summer)
        rate_hint['weekly_hours'] = weekly

        return render_template(
            'wallet/tutor.html',
            title='Мои часы',
            wallet=wallet,
            earnings=earnings,
            status_map=status_map,
            hour_counts=hour_counts,
            week_rows=week_rows,
            rate_hint=rate_hint,
        )

    # ============================================================
    # ДИРЕКТОР / МЕНЕДЖЕР
    # ============================================================
    if role in (Role.DIRECTOR.value, Role.MANAGER.value):
        # Сводка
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

        # Менеджеры (для директора)
        managers = []
        if role == Role.DIRECTOR.value:
            managers = User.query.filter_by(role=Role.MANAGER.value, is_active=True).all()

        payout = None
        if role == Role.DIRECTOR.value:
            from app.services.console_service import ConsoleService
            payout = ConsoleService.payout_readiness()

        return render_template(
            'wallet/index.html',
            title='Кошельки',
            payout=payout,
            client_wallets=client_wallets,
            total_client_balance=total_client_balance,
            tutor_wallets=tutor_wallets,
            total_frozen=total_frozen,
            total_available=total_available,
            total_withdrawn=total_withdrawn,
            total_revenue=total_revenue,
            pending_txns=pending_txns,
            managers=managers
        )

    # Остальные
    flash('Доступ запрещён', 'danger')
    return redirect(url_for('dashboard.index'))


@wallet_bp.route('/invoices')
@login_required
def invoices():
    """Реестр счетов. Суммы видит руководитель."""
    if current_user.role != Role.DIRECTOR.value:
        flash('Реестр счетов доступен руководителю', 'danger')
        return redirect(url_for('dashboard.index'))
    from app.models.invoice import Invoice
    from app.services.dds_schema import ensure_dds_schema
    ensure_dds_schema()
    rows = Invoice.query.order_by(Invoice.created_at.desc()).limit(200).all()
    return render_template('wallet/invoices.html', title='Счета', invoices=rows)