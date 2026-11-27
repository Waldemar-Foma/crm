"""План занятий на один календарный месяц.

Репетитор отмечает повтор — слоты того же дня недели до конца месяца
становятся предложениями. Руководитель принимает их по одному или все сразу.
Следующий месяц собирается заново, в том числе копией прошлого.
"""

from datetime import datetime, timedelta
from decimal import Decimal

from app import db
from app.models import Lesson, LessonProposal, StudentSubject, Task, User
from app.models.enums import LessonOutcome, Role, TaskStatus
from app.services.lesson_service import LessonService
from app.utils.datetime_utils import DateTimeUtils


MONTHS = [
    'январь', 'февраль', 'март', 'апрель', 'май', 'июнь',
    'июль', 'август', 'сентябрь', 'октябрь', 'ноябрь', 'декабрь',
]


def month_key(moment):
    return f'{moment.year:04d}-{moment.month:02d}'


def month_label(key):
    year, month = key.split('-')
    return f'{MONTHS[int(month) - 1]} {year}'


def shift_month(key, delta):
    year, month = [int(part) for part in key.split('-')]
    month += delta
    while month < 1:
        month += 12
        year -= 1
    while month > 12:
        month -= 12
        year += 1
    return f'{year:04d}-{month:02d}'


def as_wall(moment, timezone_name):
    local = DateTimeUtils.to_user_timezone(moment, timezone_name)
    if local is None:
        return moment
    return local.replace(tzinfo=None)


def weekly_in_month(start, timezone_name):
    """Еженедельные повторы строго внутри календарного месяца, как его видит репетитор."""
    local = as_wall(start, timezone_name)
    moments = []
    cursor = local
    while cursor.year == local.year and cursor.month == local.month and len(moments) < 6:
        moments.append(DateTimeUtils.parse_wall(cursor, timezone_name))
        cursor = cursor + timedelta(weeks=1)
    return moments


def dates_of_weekday(year, month, weekday):
    """Все даты месяца с тем же днём недели (понедельник = 0)."""
    if month == 12:
        last = datetime(year + 1, 1, 1) - timedelta(days=1)
    else:
        last = datetime(year, month + 1, 1) - timedelta(days=1)
    cursor = datetime(year, month, 1)
    shift = (weekday - cursor.weekday()) % 7
    cursor = cursor + timedelta(days=shift)
    days = []
    while cursor.date() <= last.date():
        days.append(cursor.date())
        cursor = cursor + timedelta(days=7)
    return days


class PlanService:

    @staticmethod
    def propose_month(user, student_subject_id, scheduled_at, duration_hours,
                      is_trial=False, meeting_link='', comment=''):
        if not user or user.role != Role.TUTOR.value:
            raise PermissionError('Повтор на месяц отправляет репетитор')
        ss = StudentSubject.query.get(student_subject_id)
        if not ss or ss.tutor_id != user.id:
            raise PermissionError('Это не ваш ученик')

        timezone_name = user.timezone or DateTimeUtils.DEFAULT_TIMEZONE
        created = []
        for moment in weekly_in_month(scheduled_at, timezone_name):
            if PlanService._slot_taken(ss.id, moment):
                continue
            row = LessonProposal(
                tutor_id=user.id,
                student_subject_id=ss.id,
                scheduled_at=moment,
                duration_hours=Decimal(str(duration_hours)),
                month_key=month_key(as_wall(moment, timezone_name)),
                status='pending',
                is_trial=bool(is_trial),
                meeting_link=(meeting_link or '')[:500] or None,
                comment=(comment or '')[:500] or None,
            )
            db.session.add(row)
            created.append(row)
        if not created:
            raise ValueError('На этот месяц такие занятия уже есть')

        db.session.flush()
        key = created[0].month_key
        PlanService._notify_directors(user, key, len(created))
        db.session.commit()
        return created

    @staticmethod
    def copy_previous_month(tutor, target_key):
        if tutor.role != Role.TUTOR.value:
            raise PermissionError('Копировать месяц может репетитор')
        year, month = [int(part) for part in target_key.split('-')]
        if month < 1 or month > 12:
            raise ValueError('Укажите месяц')
        timezone_name = tutor.timezone or DateTimeUtils.DEFAULT_TIMEZONE
        source_key = shift_month(target_key, -1)
        source_year, source_month = [int(part) for part in source_key.split('-')]
        source_start = DateTimeUtils.parse_wall(datetime(source_year, source_month, 1), timezone_name)
        source_end = DateTimeUtils.parse_wall(datetime(year, month, 1), timezone_name)

        lessons = Lesson.query.filter(
            Lesson.tutor_id == tutor.id,
            Lesson.scheduled_at >= source_start,
            Lesson.scheduled_at < source_end,
            Lesson.student_subject_id.isnot(None),
        ).all()
        lessons = [
            lesson for lesson in lessons
            if lesson.outcome != LessonOutcome.CANCELLED.value
        ]
        if not lessons:
            raise ValueError(f'В {month_label(source_key)} нет занятий, которые можно перенести')

        patterns = {}
        for lesson in lessons:
            stamp = as_wall(lesson.scheduled_at, timezone_name)
            key = (
                lesson.student_subject_id,
                stamp.weekday(),
                stamp.hour,
                stamp.minute,
                str(lesson.duration_hours),
            )
            patterns[key] = lesson

        created = []
        for (ss_id, weekday, hour, minute, duration), _lesson in patterns.items():
            for day in dates_of_weekday(year, month, weekday):
                moment = DateTimeUtils.parse_wall(
                    datetime(day.year, day.month, day.day, hour, minute),
                    timezone_name,
                )
                if PlanService._slot_taken(ss_id, moment):
                    continue
                row = LessonProposal(
                    tutor_id=tutor.id,
                    student_subject_id=ss_id,
                    scheduled_at=moment,
                    duration_hours=Decimal(duration),
                    month_key=target_key,
                    status='pending',
                )
                db.session.add(row)
                created.append(row)
        if not created:
            raise ValueError(f'План на {month_label(target_key)} уже заполнен')

        db.session.flush()
        PlanService._notify_directors(tutor, target_key, len(created))
        db.session.commit()
        return created

    @staticmethod
    def pending_groups():
        rows = (
            LessonProposal.query
            .filter_by(status='pending')
            .order_by(LessonProposal.scheduled_at.asc())
            .all()
        )
        groups = {}
        for row in rows:
            key = (row.tutor_id, row.month_key)
            groups.setdefault(key, []).append(row)
        ordered = []
        for (tutor_id, key), items in groups.items():
            tutor = User.query.get(tutor_id)
            ordered.append({
                'tutor': tutor,
                'month_key': key,
                'month_label': month_label(key),
                'items': items,
            })
        ordered.sort(key=lambda group: (group['month_key'], group['tutor'].full_name if group['tutor'] else ''))
        return ordered

    @staticmethod
    def accept(director, ids=None, tutor_id=None, month=None):
        if director.role != Role.DIRECTOR.value:
            raise PermissionError('Принимает план руководитель')
        query = LessonProposal.query.filter_by(status='pending')
        if ids:
            query = query.filter(LessonProposal.id.in_(ids))
        if tutor_id:
            query = query.filter_by(tutor_id=tutor_id)
        if month:
            query = query.filter_by(month_key=month)
        rows = query.order_by(LessonProposal.scheduled_at.asc()).all()
        if not rows:
            raise ValueError('Нет предложений для принятия')

        accepted = 0
        for row in rows:
            if PlanService._lesson_exists(row.student_subject_id, row.scheduled_at):
                row.status = 'accepted'
                accepted += 1
                continue
            lesson = LessonService.create_lesson(
                student_subject_id=row.student_subject_id,
                scheduled_at=row.scheduled_at,
                user=director,
                duration_hours=float(row.duration_hours or 1),
                is_trial=False,
            )
            if row.is_trial:
                lesson.is_trial = True
            if row.meeting_link:
                lesson.meeting_link = row.meeting_link
            if row.comment:
                lesson.comment = row.comment
            row.lesson_id = lesson.id
            row.status = 'accepted'
            accepted += 1
        db.session.commit()
        return accepted

    @staticmethod
    def reject(director, ids):
        if director.role != Role.DIRECTOR.value:
            raise PermissionError('Отклоняет план руководитель')
        rows = LessonProposal.query.filter(
            LessonProposal.id.in_(ids),
            LessonProposal.status == 'pending',
        ).all()
        if not rows:
            raise ValueError('Нет предложений для отклонения')
        for row in rows:
            row.status = 'rejected'
        db.session.commit()
        return len(rows)

    @staticmethod
    def _slot_taken(student_subject_id, moment):
        pending = LessonProposal.query.filter_by(
            student_subject_id=student_subject_id,
            scheduled_at=moment,
            status='pending',
        ).first()
        if pending:
            return True
        return PlanService._lesson_exists(student_subject_id, moment)

    @staticmethod
    def _lesson_exists(student_subject_id, moment):
        lesson = Lesson.query.filter_by(
            student_subject_id=student_subject_id,
            scheduled_at=moment,
        ).first()
        return bool(lesson and lesson.outcome != LessonOutcome.CANCELLED.value)

    @staticmethod
    def _notify_directors(tutor, key, count):
        directors = User.query.filter_by(role=Role.DIRECTOR.value, is_active=True).all()
        if not directors:
            return
        title = f'План занятий на {month_label(key)}'
        description = (
            f'{tutor.full_name} предлагает {count} занятий. '
            f'Примите их выборочно или все сразу в плане месяца.'
        )
        task = Task(
            from_user_id=tutor.id,
            to_user_id=directors[0].id,
            title=title,
            description=description,
            status=TaskStatus.ISSUED.value,
        )
        db.session.add(task)
        db.session.flush()
        try:
            from flask import url_for
            from app.services.notification_service import NotificationService
            link = url_for('lessons.month_plan')
            for director in directors:
                NotificationService.send(
                    user_id=director.id,
                    title=title,
                    message=description,
                    type='info',
                    is_sticky=True,
                    link=link,
                )
        except Exception:
            db.session.commit()
