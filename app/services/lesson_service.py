from app import db
from app.models.lesson import Lesson
from app.models.student import Student, StudentSubject
from app.models.user import User
from app.models.lead import Lead
from app.models.enums import LessonOutcome, Role, PayoutStatus
from app.services.balance_service import BalanceService
from app.services.audit_service import AuditService
from datetime import datetime
from app.utils.datetime_utils import DateTimeUtils
from decimal import Decimal


class LessonService:
    """
    Управление занятиями.
    
    Экономика:
    - tutor_earned_rub считается динамической ставкой в момент закрытия
    - is_paid = False → урок не оплачен
    - payout_status = PENDING → FROZEN → AVAILABLE → PAID
    """

    _STAFF = (Role.DIRECTOR.value, Role.MANAGER.value, Role.TUTOR.value)

    @staticmethod
    def assert_can_change(user: User, lesson: Lesson) -> None:
        """Создание и изменение занятия: роль и принадлежность объекта."""
        if not user or user.role not in LessonService._STAFF:
            raise PermissionError('Недостаточно прав')
        if user.role == Role.DIRECTOR.value:
            return
        if user.role == Role.TUTOR.value:
            if lesson.tutor_id != user.id:
                raise PermissionError('Это не ваше занятие')
            return
        student = lesson.student
        owner_id = student.manager_id if student is not None else None
        if owner_id is None and lesson.lead is not None:
            owner_id = lesson.lead.manager_id
        if owner_id != user.id:
            raise PermissionError('Занятие вне вашей зоны')

    # ============================================================
    # Создание занятия
    # ============================================================
    @staticmethod
    def create_lesson(
        student_subject_id: int,
        scheduled_at: datetime,
        user: User,
        duration_hours: float = 1.0,
        is_trial: bool = False,
        lead_id: int = None
    ) -> Lesson:
        """
        Создаёт занятие.
        Для пробного — is_trial=True, lead_id, guest_code.
        """
        if is_trial:
            # Пробный урок: student_subject может быть None
            if not lead_id:
                raise ValueError('Для пробного урока нужен lead_id')

            lead = Lead.query.get(lead_id)
            if not lead:
                raise ValueError('Заявка не найдена')

            lesson = Lesson(
                student_id=None,
                student_subject_id=None,
                tutor_id=lead.tutor_id,
                lead_id=lead_id,
                scheduled_at=scheduled_at,
                duration_hours=Decimal(str(duration_hours)),
                is_trial=True,
                guest_code=Lesson.generate_guest_code(),
                is_offer_signed=False
            )
            db.session.add(lesson)
            db.session.flush()
            return lesson

        # Обычный урок
        ss = StudentSubject.query.get(student_subject_id)
        if not ss:
            raise ValueError('Предмет ученика не найден')
        if not user or user.role not in LessonService._STAFF:
            raise PermissionError('Недостаточно прав')
        if user.role == Role.TUTOR.value and ss.tutor_id != user.id:
            raise PermissionError('Это не ваш ученик')
        if user.role == Role.MANAGER.value and (
            ss.student is None or ss.student.manager_id != user.id
        ):
            raise PermissionError('Это не ваш ученик')

        lesson = Lesson(
            student_id=ss.student_id,
            student_subject_id=ss.id,
            tutor_id=ss.tutor_id,
            scheduled_at=scheduled_at,
            duration_hours=Decimal(str(duration_hours)),
            is_trial=False,
            payout_status=PayoutStatus.PENDING.value
        )
        db.session.add(lesson)
        db.session.flush()
        return lesson

    # ============================================================
    # Закрытие занятия
    # ============================================================
    @staticmethod
    def close_lesson(
        lesson_id: int,
        user: User,
        outcome: str,
        comment: str = '',
        tutor_notes: str = None,
        curriculum_plan: str = None
    ) -> Lesson:
        """
        Закрывает занятие.
        Для репетитора: начисляет tutor_earned_rub.
        """
        lesson = Lesson.query.get(lesson_id)
        if not lesson:
            raise ValueError('Занятие не найдено')

        if lesson.outcome:
            raise ValueError('Занятие уже закрыто')

        LessonService.assert_can_change(user, lesson)

        if outcome not in [o.value for o in LessonOutcome]:
            raise ValueError(f'Неверный outcome: {outcome}')

        paid_outcomes = [
            LessonOutcome.CONDUCTED.value,
            LessonOutcome.CHARGED.value,
            LessonOutcome.CUSTOM.value,
        ]
        if outcome in paid_outcomes and not lesson.is_trial and lesson.student_subject:
            LessonService.snapshot_lesson_economics(lesson)

        lesson.outcome = outcome
        lesson.comment = comment

        if tutor_notes:
            lesson.tutor_notes = tutor_notes
        if curriculum_plan:
            lesson.curriculum_plan = curriculum_plan

        db.session.flush()
        if outcome in paid_outcomes and not lesson.is_trial:
            from app.services.balance_service import BalanceService
            BalanceService.consume_prepaid_on_close(lesson)
        return lesson

    # ============================================================
    # Откат закрытия
    # ============================================================
    @staticmethod
    def rollback_lesson(lesson_id: int, user: User, reason: str) -> Lesson:
        """
        Откатывает закрытие занятия.
        ⚠️ Требует AuditLog с reason >= 30.
        """
        lesson = Lesson.query.get(lesson_id)
        if not lesson:
            raise ValueError('Занятие не найдено')

        if not lesson.outcome:
            raise ValueError('Занятие не закрыто')

        if lesson.payout_status == PayoutStatus.PAID.value:
            raise ValueError('Час уже выплачен репетитору, откат через Консоль невозможен')

        if user.role not in [Role.DIRECTOR.value, Role.MANAGER.value]:
            raise PermissionError('Только директор/менеджер может откатывать')

        old_outcome = lesson.outcome
        old_earned = lesson.tutor_earned_rub

        lesson.is_rolled_back = True
        lesson.rollback_reason = reason
        lesson.rollback_by = user.id
        lesson.outcome = None
        lesson.tutor_earned_rub = 0
        lesson.rate_work_type = None
        lesson.rate_base = None
        lesson.rate_load_bonus = None
        lesson.rate_retention_bonus = None
        lesson.rate_per_hour = None
        lesson.rate_minutes = None
        lesson.rate_weekly_hours = None
        lesson.rate_active_days = None
        lesson.rate_summer = None
        lesson.client_amount_rub = None

        # Оплаченный клиентом час возвращается предоплатой, из выплаты уходит
        if lesson.is_paid and lesson.student_subject_id:
            from app.services.balance_service import BalanceService
            if old_earned and old_earned > 0:
                wallet = lesson.tutor.tutor_wallet
                if wallet:
                    wallet.frozen_balance = max(0, int(wallet.frozen_balance or 0) - int(old_earned))
            BalanceService.add_prepaid_hours(lesson.student_subject_id, lesson.duration_hours)
            lesson.is_paid = False
            lesson.paid_at = None
            lesson.payout_status = PayoutStatus.PENDING.value
            lesson.weekly_task_id = None

        # Аудит
        AuditService.log_rollback_lesson(
            user_id=user.id,
            lesson_id=lesson.id,
            reason=reason,
            old_outcome=old_outcome,
            new_outcome='None'
        )

        db.session.flush()
        return lesson

    # ============================================================
    # Перенос занятия
    # ============================================================
    @staticmethod
    def move_lesson(lesson_id: int, user: User, new_time: datetime, reason: str = None):
        """Переносит занятие на новое время."""
        lesson = Lesson.query.get(lesson_id)
        if not lesson:
            raise ValueError('Занятие не найдено')

        if lesson.outcome:
            raise ValueError('Нельзя перенести закрытое занятие')

        LessonService.assert_can_change(user, lesson)

        lesson.moved_from = lesson.scheduled_at
        lesson.scheduled_at = new_time
        lesson.move_reason = reason

        db.session.flush()
        return lesson

    # ============================================================
    # Отмена занятия
    # ============================================================
    @staticmethod
    def cancel_lesson(lesson_id: int, user: User, reason: str = None):
        """Отменяет занятие."""
        lesson = Lesson.query.get(lesson_id)
        if not lesson:
            raise ValueError('Занятие не найдено')

        if lesson.outcome:
            raise ValueError('Нельзя отменить закрытое занятие')

        LessonService.assert_can_change(user, lesson)

        lesson.outcome = LessonOutcome.CANCELLED.value
        lesson.comment = reason or 'Отменено'

        db.session.flush()
        return lesson

    # ============================================================
    # Редактирование ещё не закрытого занятия
    # ============================================================
    @staticmethod
    def update_lesson(
        lesson_id: int,
        user: User,
        scheduled_at: datetime,
        duration_hours: float,
        is_trial: bool = None,
    ) -> Lesson:
        """Меняет время, длительность и признак пробного у открытого занятия."""
        lesson = Lesson.query.get(lesson_id)
        if not lesson:
            raise ValueError('Занятие не найдено')
        if lesson.outcome:
            raise ValueError('Нельзя редактировать закрытое занятие')
        LessonService.assert_can_change(user, lesson)
        if scheduled_at is None:
            raise ValueError('Укажите дату и время')
        try:
            hours = Decimal(str(duration_hours))
        except Exception:
            raise ValueError('Некорректная длительность')
        if hours < Decimal('0.5') or hours > Decimal('8'):
            raise ValueError('Длительность должна быть от 0.5 до 8 часов')
        if is_trial is not None and bool(is_trial) != bool(lesson.is_trial):
            if lesson.is_paid:
                raise ValueError('Нельзя менять признак пробного у оплаченного занятия')
            lesson.is_trial = bool(is_trial)
        lesson.scheduled_at = scheduled_at
        lesson.duration_hours = hours
        db.session.flush()
        return lesson

    # ============================================================
    # Получение занятий
    # ============================================================
    @staticmethod
    def get_lessons(
        start_dt: datetime,
        end_dt: datetime,
        user: User,
        filter_type: str = 'all',
        tutor_id: int = None
    ) -> list:
        """Получает занятия за период с фильтрами."""
        query = Lesson.query.filter(
            Lesson.scheduled_at >= start_dt,
            Lesson.scheduled_at <= end_dt
        )

        if user.role == Role.TUTOR.value:
            query = query.filter(Lesson.tutor_id == user.id)
        elif user.role in (Role.STUDENT.value, Role.PARENT.value):
            if not user.student_id:
                return []
            query = query.filter(
                Lesson.student_id == user.student_id,
                Lesson.is_trial == False,
            )
        elif user.role == Role.MANAGER.value:
            student_ids = [s.id for s in Student.query.filter_by(manager_id=user.id).all()]
            if not student_ids:
                return []
            query = query.filter(Lesson.student_id.in_(student_ids))
            if tutor_id:
                query = query.filter(Lesson.tutor_id == tutor_id)
        elif user.role == Role.DIRECTOR.value:
            if tutor_id:
                query = query.filter(Lesson.tutor_id == tutor_id)
        else:
            return []

        # Фильтр по типу
        if filter_type == 'trial':
            query = query.filter_by(is_trial=True)
        elif filter_type == 'regular':
            query = query.filter_by(is_trial=False)
        elif filter_type == 'unpaid':
            query = query.filter_by(is_paid=False)

        return query.order_by(Lesson.scheduled_at).all()

    @staticmethod
    def snapshot_lesson_economics(lesson: Lesson) -> dict:
        """
        Один расчёт выплаты и стоимости занятия. Повторный вызов не пересчитывает снимок.
        """
        if lesson.rate_per_hour is not None:
            return {
                'work_type': lesson.rate_work_type,
                'rate': lesson.rate_per_hour,
                'payout': int(lesson.tutor_earned_rub or 0),
                'minutes': lesson.rate_minutes,
            }
        ss = lesson.student_subject
        if not ss:
            raise ValueError('Нет предмета для расчёта ставки')
        from app.services.dds_schema import ensure_dds_schema
        from app.services.dynamic_rate import quote_rate, context_for
        ensure_dds_schema()
        minutes = int(round(float(lesson.duration_hours or 0) * 60))
        weekly, active_days, summer = context_for(
            lesson.tutor_id, lesson.student_id, lesson.scheduled_at or datetime.utcnow()
        )
        quoted = quote_rate(
            ss.work_type,
            weekly_hours=weekly,
            active_days=active_days,
            minutes=minutes,
            summer=summer,
        )
        lesson.rate_work_type = quoted['work_type']
        lesson.rate_base = quoted['base']
        lesson.rate_load_bonus = quoted['load_bonus']
        lesson.rate_retention_bonus = quoted['retention_bonus']
        lesson.rate_per_hour = quoted['rate']
        lesson.rate_minutes = quoted['minutes']
        lesson.rate_weekly_hours = Decimal(str(weekly))
        lesson.rate_active_days = int(active_days or 0)
        lesson.rate_summer = bool(summer)
        lesson.tutor_earned_rub = int(quoted['payout'])
        lesson.client_amount_rub = int((
            Decimal(str(ss.client_price)) * Decimal(str(lesson.duration_hours or 0))
        ).quantize(Decimal('1')))
        return quoted

    def format_lesson(lesson: Lesson) -> dict:
        """Сериализует занятие в JSON. Рубли выплаты видят руководитель и менеджер."""
        payload = {
            'id': lesson.id,
            'student_id': lesson.student_id,
            'student_name': lesson.student.full_name if lesson.student else 'Гость',
            'student_subject_id': lesson.student_subject_id,
            'subject_name': (
                lesson.student_subject.subject.full_name
                if lesson.student_subject and lesson.student_subject.subject
                else 'Пробное'
            ),
            'tutor_id': lesson.tutor_id,
            'tutor_name': lesson.tutor.full_name if lesson.tutor else 'Репетитор',
            'scheduled_at': DateTimeUtils.utc_iso(lesson.scheduled_at),
            'duration_hours': float(lesson.duration_hours),
            'is_trial': lesson.is_trial,
            'is_offer_signed': lesson.is_offer_signed,
            'guest_code': lesson.guest_code,
            'meeting_link': lesson.meeting_link,
            'outcome': lesson.outcome,
            'comment': lesson.comment,
            'tutor_notes': lesson.tutor_notes,
            'curriculum_plan': lesson.curriculum_plan,
            'is_paid': lesson.is_paid,
            'payout_status': lesson.payout_status,
            'is_rolled_back': lesson.is_rolled_back
        }
        from flask import has_request_context
        from flask_login import current_user
        show_money = True
        if has_request_context() and getattr(current_user, 'is_authenticated', False):
            show_money = current_user.role in (Role.DIRECTOR.value, Role.MANAGER.value)
        if show_money:
            payload['tutor_earned_rub'] = lesson.tutor_earned_rub
        if has_request_context() and getattr(current_user, 'is_authenticated', False):
            if current_user.role == Role.TUTOR.value:
                payload.pop('guest_code', None)
        return payload

    @staticmethod
    def get_tutors_for_filter() -> list:
        """Список репетиторов для фильтра."""
        return User.query.filter_by(role=Role.TUTOR.value, is_active=True).all()