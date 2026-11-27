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


@wallet_bp.route('/console/<task_id>/accept', methods=['POST'])
@login_required
def accept_console_task(task_id):
    """Репетитор принимает своё задание Консоли."""
    from app.services.console_api_client import ConsoleApiError
    from app.services.console_service import ConsoleService
    from app.utils.csrf import CSRFProtection

    if current_user.role != Role.TUTOR.value:
        flash('Принимать задания Консоли может репетитор', 'danger')
        return redirect(url_for('dashboard.index'))
    if not CSRFProtection.validate_token(
        request.form.get('csrf_token') or request.headers.get('X-CSRFToken')
    ):
        flash('Сессия устарела, обновите страницу', 'danger')
        return redirect(url_for('dashboard.index'))
    try:
        result = ConsoleService.accept_tutor_offer(current_user, task_id)
    except (ConsoleApiError, ValueError) as exc:
        flash(str(exc), 'danger')
        return redirect(url_for('dashboard.index'))
    flash(result.get('message') or 'Задание принято', 'success')
    if result.get('redirect'):
        return redirect(result['redirect'])
    return redirect(url_for('dashboard.index'))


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
            Lesson.outcome.in_(['CONDUCTED', 'CHARGED', 'CUSTOM']),
            Lesson.is_rolled_back == False,
            Lesson.is_trial == False,
        ).order_by(Lesson.scheduled_at.asc()).all()

        # Считаем сумму к оплате
        unpaid_amount = 0
        for lesson in unpaid_lessons:
            if lesson.student_subject:
                unpaid_amount += (
                    lesson.student_subject.client_price *
                    float(lesson.duration_hours)
                )

        from app.services.dds_schema import ensure_dds_schema
        ensure_dds_schema()
        subject_rows = []
        for item in student.subjects:
            prepaid = float(item.hour_balance.prepaid_hours or 0) if item.hour_balance else 0
            debt = sum(
                float(lesson.duration_hours or 0)
                for lesson in unpaid_lessons
                if lesson.student_subject_id == item.id
            )
            subject_rows.append({
                'name': item.subject.full_name if item.subject else 'Предмет',
                'prepaid': round(prepaid, 2),
                'debt': round(debt, 2),
                'left': round(prepaid - debt, 2),
            })
        charges = Lesson.query.filter(
            Lesson.student_id == student.id,
            Lesson.is_trial == False,
            Lesson.is_rolled_back == False,
            Lesson.outcome.in_(['CONDUCTED', 'CHARGED', 'CUSTOM']),
        ).order_by(Lesson.scheduled_at.desc()).limit(30).all()

        return render_template(
            'wallet/client.html',
            title='Мой баланс',
            wallet=wallet,
            transactions=transactions,
            unpaid_lessons=unpaid_lessons,
            unpaid_amount=int(unpaid_amount),
            student=student,
            subject_rows=subject_rows,
            charges=charges,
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
        from app.utils.datetime_utils import DateTimeUtils

        weeks = defaultdict(lambda: {'hours': 0.0, 'status': 'Проведён', 'start': None})
        for lesson in earnings:
            if not lesson.scheduled_at:
                continue
            shown = DateTimeUtils.to_user_timezone(
                lesson.scheduled_at, DateTimeUtils.viewer_timezone()
            )
            day = shown.date() if shown else lesson.scheduled_at.date()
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

        money = {'ready': 0, 'task': 0, 'paid': 0}
        for lesson in earnings:
            amount = int(lesson.tutor_earned_rub or 0)
            if lesson.payout_status == PayoutStatus.PAID.value:
                money['paid'] += amount
            elif lesson.weekly_task_id:
                money['task'] += amount
            elif lesson.is_paid:
                money['ready'] += amount

        return render_template(
            'wallet/tutor.html',
            title='Мой доход',
            wallet=wallet,
            earnings=earnings,
            status_map=status_map,
            hour_counts=hour_counts,
            week_rows=week_rows,
            rate_hint=rate_hint,
            money=money,
        )

    if role in (Role.MANAGER.value, Role.HR.value):
        from datetime import datetime
        from app.models.lead import Lead
        from app.models.task import Task
        month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if role == Role.MANAGER.value:
            done_count = Lead.query.filter(
                Lead.manager_id == current_user.id,
                Lead.is_fixed == True,
                Lead.trial_status == 'TRIAL_CONDUCTED',
                Lead.trial_date >= month_start,
            ).count()
            fixed = int(current_user.fixed_salary or 0)
            bonus = int(current_user.bonus_per_trial or 0)
            bonus_label = 'За проведённый пробный'
        else:
            done_count = Task.query.filter(
                Task.to_user_id == current_user.id,
                Task.status == 'DONE',
                Task.done_at >= month_start,
            ).count()
            fixed = int(current_user.hr_fixed_salary or 0)
            bonus = int(current_user.hr_bonus_per_task or 0)
            bonus_label = 'За выполненную задачу'
        return render_template(
            'wallet/income.html',
            title='Мой доход',
            fixed=fixed,
            bonus=bonus,
            bonus_label=bonus_label,
            done_count=done_count,
            total=fixed + bonus * done_count,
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
        invoices = []
        if role == Role.DIRECTOR.value:
            from app.models.invoice import Invoice
            from app.services.dds_schema import ensure_dds_schema
            ensure_dds_schema()
            invoices = Invoice.query.order_by(Invoice.created_at.desc()).limit(200).all()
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
            managers=managers,
            invoices=invoices,
        )

    # Остальные
    flash('Доступ запрещён', 'danger')
    return redirect(url_for('dashboard.index'))


@wallet_bp.route('/invoices')
@login_required
def invoices():
    """Счета живут в том же разделе, что и кошельки."""
    return redirect(url_for('wallet.index') + '#invoices')