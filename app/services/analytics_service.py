# app/services/analytics_service.py
from app import db
from app.models import (
    User, Student, Lead, Lesson,
    StudentSubject, Task, FunnelDaily, Notification,
    ClientWallet, TutorWallet, TochkaTransaction,
    ConsolePayoutBatch
)
from app.models.enums import (
    Role, LeadStatus, LeadOutcome,
    LessonOutcome, StudentStatus, TaskStatus,
    TochkaPaymentStatus, PayoutStatus
)
from app.services.funnel_service import FunnelService
from app.services.unit_economics_service import UnitEconomicsService
from datetime import datetime, date, timedelta
from decimal import Decimal


class AnalyticsService:

    # ============================================================
    # ДАШБОРД РУКОВОДИТЕЛЯ
    # ============================================================
    @staticmethod
    def get_director_dashboard():
        """Дашборд руководителя."""
        now = datetime.utcnow()
        today = date.today()
        month_start = today.replace(day=1)
        month_start_dt = datetime.combine(month_start, datetime.min.time())

        # --- Выручка за месяц (оплаченные TochkaTransaction) ---
        paid_transactions = TochkaTransaction.query.filter(
            TochkaTransaction.status == TochkaPaymentStatus.PAID.value,
            TochkaTransaction.paid_at >= month_start_dt
        ).all()

        revenue = int(sum(t.amount or 0 for t in paid_transactions))

        # --- Активные ученики ---
        active_students = Student.query.filter_by(
            status=StudentStatus.ACTIVE.value
        ).count()
        total_students = Student.query.count()

        retention = round(active_students / total_students * 100, 1) if total_students > 0 else 0
        churn = round((1 - active_students / total_students) * 100, 1) if total_students > 0 else 0

        new_students = Student.query.filter(
            Student.activated_at >= month_start_dt
        ).count()

        # --- Загрузка репетиторов ---
        tutors = User.query.filter_by(role=Role.TUTOR.value, is_active=True).all()
        tutor_load = {'free': 0, 'optimal': 0, 'overload': 0, 'detail': []}

        for tutor in tutors:
            hours = db.session.query(db.func.sum(Lesson.duration_hours)).filter(
            Lesson.tutor_id == tutor.id,
            Lesson.scheduled_at >= month_start_dt,
            Lesson.outcome == LessonOutcome.CONDUCTED.value
            ).scalar() or 0

            hours = float(hours)

            if hours < 54:
                tutor_load['free'] += 1
                status = 'free'
            elif hours <= 60:
                tutor_load['optimal'] += 1
                status = 'optimal'
            else:
                tutor_load['overload'] += 1
                status = 'overload'

            # ✅ Конверсия: проведённые / все назначенные (за месяц)
            total_lessons = Lesson.query.filter(
                Lesson.tutor_id == tutor.id,
                Lesson.scheduled_at >= month_start_dt
            ).count()

            conducted_lessons = Lesson.query.filter(
                Lesson.tutor_id == tutor.id,
                Lesson.scheduled_at >= month_start_dt,
                Lesson.outcome == LessonOutcome.CONDUCTED.value
            ).count()

            conversion = round(
                conducted_lessons / total_lessons * 100, 1
            ) if total_lessons > 0 else 0.0

            tutor_load['detail'].append({
                'id': tutor.id,
                'name': tutor.full_name,
                'hours': hours,
                'status': status,
                'conversion': conversion,   # ✅ ДОБАВЛЕНО
                'conducted_lessons': conducted_lessons,
                'total_lessons': total_lessons
            })

        # --- Воронка ---
        funnel = FunnelService.get_all_managers_funnel()

        # --- Юнит-экономика ---
        unit_economics = UnitEconomicsService.get_unit_economics()

        # --- Рейтинг менеджеров ---
        managers = User.query.filter_by(role=Role.MANAGER.value, is_active=True).all()
        leaderboard = []

        for manager in managers:
            manager_leads = Lead.query.filter_by(manager_id=manager.id).filter(
                Lead.created_at >= month_start_dt
            ).all()

            responses = len(manager_leads)
            trial = sum(1 for l in manager_leads if l.trial_status == LeadStatus.TRIAL_CONDUCTED.value)
            regular = sum(1 for l in manager_leads if l.outcome == LeadOutcome.AGREED.value)
            conversion = round(regular / responses * 100, 1) if responses > 0 else 0

            leaderboard.append({
                'id': manager.id,
                'name': manager.full_name,
                'responses': responses,
                'trial': trial,
                'regular': regular,
                'conversion': conversion
            })

        leaderboard.sort(key=lambda x: x['conversion'], reverse=True)

        # --- Аудит-алерты ---
        audit_alerts = []

        # 1. Отрицательные балансы ClientWallet
        negative_wallets = ClientWallet.query.filter(
            ClientWallet.balance < 0
        ).limit(5).all()

        for w in negative_wallets:
            if not w.student:
                continue
            audit_alerts.append({
                'title': f'Отрицательный баланс: {w.student.full_name}',
                'description': f'Баланс: {w.balance} ₽',
                'created_at': now.strftime('%d.%m.%Y %H:%M'),
                'link': f'/students/{w.student_id}'
            })

        # 2. Просроченные TochkaTransaction
        expired_txns = TochkaTransaction.query.filter(
            TochkaTransaction.status == TochkaPaymentStatus.EXPIRED.value
        ).limit(5).all()

        for t in expired_txns:
            if not t.student:
                continue
            audit_alerts.append({
                'title': f'Просроченная транзакция #{t.id}',
                'description': f'Ученик: {t.student.full_name}, сумма: {t.amount} ₽',
                'created_at': now.strftime('%d.%m.%Y %H:%M'),
                'link': f'/students/{t.student_id}'
            })

        # 3. Просроченные задачи
        overdue_tasks = Task.query.filter(
            Task.status != TaskStatus.DONE.value,
            Task.due_date < now
        ).limit(5).all()

        for task in overdue_tasks:
            audit_alerts.append({
                'title': f'Просроченная задача: {task.title}',
                'description': f'Исполнитель: {task.to_user.full_name if task.to_user else "—"}',
                'created_at': now.strftime('%d.%m.%Y %H:%M'),
                'link': f'/tasks/{task.id}'
            })

        # --- Финансовые показатели ---
        tutor_payouts = db.session.query(
            db.func.sum(TutorWallet.frozen_balance + TutorWallet.available_balance)
        ).scalar() or 0

        manager_payouts = sum(m.fixed_salary or 0 for m in managers)

        hr_users = User.query.filter_by(role=Role.HR.value, is_active=True).all()
        hr_payouts = sum(h.hr_fixed_salary or 0 for h in hr_users)

        tax = 0  # TODO: SystemSettings.get_int('tax_amount', 0)

        gross_profit = revenue - tutor_payouts
        operating_profit = gross_profit - manager_payouts - hr_payouts
        net_profit = operating_profit - tax

        return {
            'net_profit': net_profit,
            'revenue': revenue,
            'gross_profit': gross_profit,
            'operating_profit': operating_profit,
            'tax': tax,
            'net_profit_margin': round(net_profit / revenue * 100, 1) if revenue > 0 else 0,
            'active_students': active_students,
            'new_students': new_students,
            'retention': retention,
            'churn': churn,
            'total_users': User.query.count(),
            'total_tutors': len(tutors),
            'managers_count': len(managers),
            'tutor_load': tutor_load,
            'funnel': funnel['total'],
            'leaderboard': leaderboard,
            'audit_alerts': audit_alerts,
            'romi': unit_economics.get('romi', {}),
            'ltv': unit_economics.get('ltv', 0),
            'cac': unit_economics.get('cac', {}),
            'month': month_start.strftime('%B %Y')
        }

    # ============================================================
    # ДАШБОРД МЕНЕДЖЕРА
    # ============================================================
    @staticmethod
    def get_manager_dashboard(manager_id):
        """Дашборд менеджера."""
        now = datetime.utcnow()
        today = date.today()
        month_start = today.replace(day=1)
        month_start_dt = datetime.combine(month_start, datetime.min.time())

        leads = Lead.query.filter_by(manager_id=manager_id).filter(
            Lead.created_at >= month_start_dt
        ).all()

        total_leads = len(leads)
        agreed_leads = sum(1 for l in leads if l.outcome == LeadOutcome.AGREED.value)
        conversion = round(agreed_leads / total_leads * 100, 1) if total_leads > 0 else 0

        students = Student.query.filter_by(manager_id=manager_id).all()
        active_students = sum(1 for s in students if s.status == StudentStatus.ACTIVE.value)

        # Выручка по транзакциям учеников менеджера
        student_ids = [s.id for s in students]
        revenue = 0
        if student_ids:
            txns = TochkaTransaction.query.filter(
                TochkaTransaction.student_id.in_(student_ids),
                TochkaTransaction.status == TochkaPaymentStatus.PAID.value,
                TochkaTransaction.paid_at >= month_start_dt
            ).all()
            revenue = int(sum(t.amount or 0 for t in txns))

        recent_leads = Lead.query.filter_by(manager_id=manager_id).order_by(
            Lead.created_at.desc()
        ).limit(5).all()

        return {
            'leads_count': total_leads,
            'conversions': conversion,
            'students_count': active_students,
            'revenue': revenue,
            'target': 100000,
            'month': month_start.strftime('%B %Y'),
            'recent_leads': [
                {
                    'name': l.student_name,
                    'date': l.created_at.strftime('%d.%m.%Y') if l.created_at else '—',
                    'status': l.trial_status
                } for l in recent_leads
            ]
        }

    # ============================================================
    # ДАШБОРД РЕПЕТИТОРА
    # ============================================================
    def get_tutor_dashboard(self, tutor_id):
        """
        Дашборд репетитора с разбивкой по предметам.

        Возвращает:
        - subjects: список предметов репетитора с разбивкой (ученики, часы)
        - students_count: уникальные ученики по всем предметам
        - hours_this_month / hours_last_month: суммарно
        - today_lessons / upcoming_lessons: с цветом предмета
        - финансы (frozen_balance, available_balance, total_withdrawn)
        """
        from app import db
        from app.models import User, Lesson, StudentSubject
        from app.models.enums import LessonOutcome
        from sqlalchemy import func
        from datetime import datetime, timedelta

        tutor = User.query.get(tutor_id)
        if not tutor:
            return {}

        now = datetime.utcnow()
        month_start = datetime(now.year, now.month, 1)
        if now.month == 1:
            prev_month_start = datetime(now.year - 1, 12, 1)
        else:
            prev_month_start = datetime(now.year, now.month - 1, 1)

        # ─── Предметы репетитора ───
        tutor_subjects = [
            ts for ts in tutor.tutor_subjects
            if ts.is_active and ts.subject
        ]

        subject_stats = []
        all_student_ids = set()
        total_hours_this_month = 0.0
        total_hours_last_month = 0.0

        for ts in tutor_subjects:
            # Ученики, у которых репетитор ведёт этот предмет
            student_subjects = StudentSubject.query.filter_by(
                tutor_id=tutor.id,
                subject_id=ts.subject_id,
                is_active=True,
            ).all()

            student_ids = {ss.student_id for ss in student_subjects}
            all_student_ids.update(student_ids)

            ss_ids = [ss.id for ss in student_subjects]

            hours_this = 0.0
            hours_last = 0.0

            if ss_ids:
                hours_this = db.session.query(
                    func.coalesce(func.sum(Lesson.duration_hours), 0)
                ).filter(
                    Lesson.tutor_id == tutor.id,
                    Lesson.student_subject_id.in_(ss_ids),
                    Lesson.scheduled_at >= month_start,
                    Lesson.outcome == LessonOutcome.CONDUCTED.value,
                ).scalar() or 0

                hours_last = db.session.query(
                    func.coalesce(func.sum(Lesson.duration_hours), 0)
                ).filter(
                    Lesson.tutor_id == tutor.id,
                    Lesson.student_subject_id.in_(ss_ids),
                    Lesson.scheduled_at >= prev_month_start,
                    Lesson.scheduled_at < month_start,
                    Lesson.outcome == LessonOutcome.CONDUCTED.value,
                ).scalar() or 0

            subject_stats.append({
                'id': ts.subject.id,
                'name': ts.subject.full_name,
                'short_name': ts.subject.abbreviation or ts.subject.full_name,
                'color': ts.subject.color_hex or '#6C5CE7',
                'is_primary': ts.is_primary,
                'students_count': len(student_ids),
                'hours_this_month': round(float(hours_this), 1),
                'hours_last_month': round(float(hours_last), 1),
            })

            total_hours_this_month += float(hours_this)
            total_hours_last_month += float(hours_last)

        # Сортировка: основной сверху, дальше по алфавиту
        subject_stats.sort(key=lambda s: (not s['is_primary'], s['name']))

        def _fmt_lesson(l):
            subj_name = '—'
            color = '#6C5CE7'
            subject_id = None
            if l.student_subject and l.student_subject.subject:
                subj_name = (
                    l.student_subject.subject.abbreviation
                    or l.student_subject.subject.full_name
                )
                color = l.student_subject.subject.color_hex or color
                subject_id = l.student_subject.subject.id

            student_name = '—'
            if l.student:
                student_name = l.student.full_name
            elif l.lead:
                student_name = l.lead.student_name

            return {
                'id': l.id,
                'time': l.scheduled_at.strftime('%H:%M'),
                'date': l.scheduled_at.strftime('%d.%m'),
                'datetime': l.scheduled_at.isoformat(),
                'student': student_name,
                'subject': subj_name,
                'subject_id': subject_id,
                'subject_color': color,
            }

        # ─── Занятия сегодня ───
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today_end = today_start + timedelta(days=1)

        today_lessons = Lesson.query.filter(
            Lesson.tutor_id == tutor.id,
            Lesson.scheduled_at >= today_start,
            Lesson.scheduled_at < today_end,
            Lesson.outcome.is_(None),
        ).order_by(Lesson.scheduled_at).all()

        # ─── Занятия на неделю вперёд ───
        upcoming_lessons = Lesson.query.filter(
            Lesson.tutor_id == tutor.id,
            Lesson.scheduled_at >= today_end,
            Lesson.scheduled_at < today_end + timedelta(days=7),
            Lesson.outcome.is_(None),
        ).order_by(Lesson.scheduled_at).limit(10).all()

        # ─── Финансы ───
        wallet = tutor.tutor_wallet
        frozen_balance = wallet.frozen_balance if wallet else 0
        available_balance = wallet.available_balance if wallet else 0
        total_withdrawn = wallet.total_withdrawn if wallet else 0

        return {
            'subjects': subject_stats,
            'students_count': len(all_student_ids),
            'hours_this_month': round(total_hours_this_month, 1),
            'hours_last_month': round(total_hours_last_month, 1),
            'today_lessons': [_fmt_lesson(l) for l in today_lessons],
            'upcoming_lessons': [_fmt_lesson(l) for l in upcoming_lessons],
            'month': now.strftime('%B %Y'),
            'frozen_balance': frozen_balance,
            'available_balance': available_balance,
            'total_withdrawn': total_withdrawn,
        }

    # ============================================================
    # ДАШБОРД УЧЕНИКА
    # ============================================================
    @staticmethod
    def get_student_dashboard(student_id):
        """Дашборд ученика."""
        student = Student.query.get_or_404(student_id)

        # Кошелёк (рублёвый)
        wallet = ClientWallet.query.filter_by(student_id=student.id).first()
        balance = float(wallet.balance) if wallet else 0.0

        # Предметы
        subjects_data = []
        for ss in student.subjects:
            if ss.is_active:
                subjects_data.append({
                    'name': ss.subject.full_name,
                    'tutor': ss.tutor.full_name,
                    'client_price': ss.client_price
                })

        # Сегодняшние занятия
        today = date.today()
        today_start = datetime.combine(today, datetime.min.time())
        today_end = datetime.combine(today, datetime.max.time())

        today_lessons = Lesson.query.filter(
            Lesson.student_id == student.id,
            Lesson.scheduled_at >= today_start,
            Lesson.scheduled_at <= today_end
        ).all()

        # Неоплаченные занятия (мягкий термин вместо «долг»)
        unpaid_count = Lesson.query.filter(
            Lesson.student_id == student.id,
            Lesson.is_paid == False,
            Lesson.outcome.in_(['CONDUCTED', 'CHARGED']),
            Lesson.is_rolled_back == False
        ).count()

        return {
            'name': student.full_name,
            'balance': balance,
            'subjects': subjects_data,
            'today_lessons': today_lessons,
            'unpaid_lessons_count': unpaid_count,
            'has_negative_balance': balance < 0
        }

    # ============================================================
    # ДАШБОРД HR
    # ============================================================
    @staticmethod
    def get_hr_dashboard(hr_id):
        """Дашборд HR."""
        now = datetime.utcnow()

        hr_tasks = Task.query.filter_by(to_user_id=hr_id).all()

        active_tasks = sum(1 for t in hr_tasks if t.status != TaskStatus.DONE.value)
        overdue_tasks = sum(
            1 for t in hr_tasks
            if t.due_date and t.due_date < now and t.status != TaskStatus.DONE.value
        )

        employees_count = User.query.filter_by(is_active=True).count()
        tutors_count = User.query.filter_by(role=Role.TUTOR.value, is_active=True).count()

        recent_tasks = Task.query.filter_by(to_user_id=hr_id).order_by(
            Task.created_at.desc()
        ).limit(5).all()

        return {
            'employees_count': employees_count,
            'tasks_count': active_tasks,
            'overdue_tasks': overdue_tasks,
            'tutors_count': tutors_count,
            'recent_tasks': [
                {
                    'title': t.title,
                    'assignee': t.to_user.full_name,
                    'status': t.status
                } for t in recent_tasks
            ]
        }

    # ============================================================
    # ДАШБОРД ГОСТЯ
    # ============================================================
    @staticmethod
    def get_guest_dashboard(guest_id):
        """Дашборд гостя (пробный урок)."""
        guest_lesson = Lesson.query.filter_by(
            is_trial=True
        ).filter(
            Lesson.guest_sessions.any(user_id=guest_id)
        ).first()

        if not guest_lesson:
            return {}

        now = datetime.utcnow()
        can_join = (guest_lesson.scheduled_at - now) <= timedelta(minutes=10)

        return {
            'subject': guest_lesson.student_subject.subject.full_name
                if guest_lesson.student_subject and guest_lesson.student_subject.subject
                else 'Пробное занятие',
            'tutor': guest_lesson.tutor.full_name,
            'lesson_date': guest_lesson.scheduled_at.strftime('%d.%m.%Y %H:%M'),
            'duration': float(guest_lesson.duration_hours),
            'can_join': can_join,
            'time_until_start': max(0, int((guest_lesson.scheduled_at - now).total_seconds() // 60)),
            'meeting_url': f'/guest/lesson/{guest_lesson.id}',
            'is_offer_signed': guest_lesson.is_offer_signed,
            'meeting_link': guest_lesson.meeting_link
        }