# app/services/guest_service.py
from app import db
from app.models import GuestSession, Lesson, User, Student, StudentSubject, GuestAccount
from app.models.enums import Role, LessonOutcome
from datetime import datetime, timedelta
import secrets


class GuestService:
    @staticmethod
    def create_guest_session(lesson_id, ttl_days=7):
        """Создаёт гостевую сессию для пробного занятия."""
        lesson = Lesson.query.get(lesson_id)
        if not lesson:
            raise ValueError('Занятие не найдено')

        if not lesson.is_trial:
            raise ValueError('Занятие не является пробным')

        # Если guest_code нет — генерируем
        if not lesson.guest_code:
            lesson.guest_code = Lesson.generate_guest_code()
            db.session.flush()

        # Проверяем, есть ли уже сессия
        existing = GuestSession.query.filter_by(lesson_id=lesson_id).first()
        if existing:
            # Проверяем, не истекла ли
            if not existing.is_valid():
                existing.extend(days=ttl_days)
            return existing

        session = GuestSession.create(
            lesson_id=lesson_id,
            ttl_days=ttl_days
        )
        return session

    # ============================================================
    # Генерация ссылки
    # ============================================================
    @staticmethod
    def generate_guest_link(lead_id: int) -> str:
        """
        Генерирует гостевую ссылку для заявки.

        ⚠️ Принимает ТОЛЬКО lead_id. Не путает с lesson_id.
        Если пробного урока для этого лида ещё нет — создаёт его.
        Если guest_code у урока нет — генерирует.

        Возвращает относительный URL: /guest/login?code=XXXXXX
        """
        from app.models.lead import Lead
        from app.models.lesson import Lesson
        from datetime import datetime, timedelta

        # 1. Ищем заявку (а не урок — так безопаснее)
        lead = Lead.query.get(lead_id)
        if not lead:
            raise ValueError('Заявка не найдена')

        # 2. Ищем существующий пробный урок для этой заявки
        lesson = Lesson.query.filter_by(
            lead_id=lead.id,
            is_trial=True,
        ).order_by(Lesson.created_at.desc()).first()

        # 3. Если нет — создаём
        if not lesson:
            scheduled_at = lead.trial_date
            if not scheduled_at:
                # Дефолт: завтра в 10:00
                tomorrow = datetime.utcnow() + timedelta(days=1)
                scheduled_at = tomorrow.replace(
                    hour=10, minute=0, second=0, microsecond=0
                )

            lesson = Lesson(
                student_id=None,
                student_subject_id=None,
                tutor_id=lead.tutor_id,
                lead_id=lead.id,
                scheduled_at=scheduled_at,
                duration_hours=1,
                is_trial=True,
                guest_code=Lesson.generate_guest_code(),
                is_offer_signed=False,
            )
            db.session.add(lesson)
            db.session.flush()

        # 4. Гарантируем, что код есть
        if not lesson.guest_code:
            lesson.guest_code = Lesson.generate_guest_code()
            db.session.flush()

        db.session.commit()

        return f'/guest/login?code={lesson.guest_code}'

    @staticmethod
    def authenticate_guest(code):
        """
        Авторизовать гостя по коду (из Lesson.guest_code).
        Возвращает (session, error).
        """
        if not code:
            return None, 'Введите код приглашения'

        # Нормализуем — только буквы и цифры, верхний регистр
        code = code.strip().upper()

        # Ищем урок по guest_code
        lesson = Lesson.query.filter_by(guest_code=code).first()
        if not lesson:
            return None, 'Код не найден. Проверьте правильность ввода.'

        # Проверяем, что это пробный урок
        if not lesson.is_trial:
            return None, 'Это не пробный урок'

        # Если урок уже связан со студентом — код аннулирован
        if lesson.student_id:
            return None, 'Код уже использован'

        # Создаём или получаем гостевую сессию
        session = GuestSession.query.filter_by(lesson_id=lesson.id).first()
        if not session:
            session = GuestSession.create(lesson_id=lesson.id, ttl_days=7)
        elif not session.is_valid():
            return None, 'Сессия истекла. Запросите новую ссылку у преподавателя.'

        session.last_activity = datetime.utcnow()
        db.session.commit()

        return session, None

    # ============================================================
    # Дашборд гостя
    # ============================================================
    @staticmethod
    def get_guest_dashboard(session):
        """Данные для дашборда гостя."""
        lesson = session.lesson
        if not lesson:
            return {}

        now = datetime.utcnow()
        lesson_start = lesson.scheduled_at
        can_join = now >= lesson_start - timedelta(minutes=10)

        subject = lesson.student_subject.subject if lesson.student_subject else None
        tutor = lesson.tutor

        # Если занятие привязано к lead — берём оттуда subject
        if not subject and lesson.lead:
            subject = lesson.lead.subject

        return {
            'lesson_id': lesson.id,
            'subject': subject.full_name if subject else 'Пробное занятие',
            'subject_code': subject.code if subject else None,
            'tutor': tutor.full_name if tutor else '—',
            'tutor_avatar': tutor.avatar if tutor else None,
            'lesson_date': lesson.scheduled_at.strftime('%d.%m.%Y %H:%M'),
            'duration': float(lesson.duration_hours),
            'can_join': can_join,
            'time_until_start_seconds': max(0, int((lesson_start - now).total_seconds())),
            'meeting_url': f'/guest/lesson/{lesson.id}',
            'meeting_link': lesson.meeting_link,
            'is_conducted': lesson.outcome == LessonOutcome.CONDUCTED.value,
            'guest_code': lesson.guest_code,
            'is_offer_signed': lesson.is_offer_signed,
        }

    # ============================================================
    # Апгрейд гостя в ученика
    # ============================================================
    @staticmethod
    def upgrade_guest_to_student(session, email=None, password=None, full_name=None):
        """Конвертирует гостя в ученика (используется редко)."""
        lesson = session.lesson
        if not lesson:
            raise ValueError('Занятие не найдено')

        from werkzeug.security import generate_password_hash

        if not full_name:
            full_name = lesson.student.full_name if lesson.student else 'Ученик'

        user = None
        if session.user_id:
            user = User.query.get(session.user_id)

        if not user:
            user = User(
                email=email or f'guest_{lesson.guest_code}@crm.local',
                password_hash=generate_password_hash(password or 'guest123'),
                full_name=full_name,
                role=Role.STUDENT.value,
                is_active=True
            )
            db.session.add(user)
            db.session.flush()

        # Создаём или обновляем Student
        student = None
        if lesson.student_id:
            student = Student.query.get(lesson.student_id)

        if not student:
            student = Student(
                full_name=full_name,
                email=user.email,
                phone=None,
                messenger=None,
                manager_id=lesson.tutor.manager_id or 1,
                source='GUEST',
                status='NEW',
                activated_at=datetime.utcnow()
            )
            db.session.add(student)
            db.session.flush()

        user.student_id = student.id
        lesson.student_id = student.id
        lesson.guest_code = None  # аннулируем

        # GuestAccount
        guest_account = GuestAccount.query.filter_by(user_id=user.id).first()
        if not guest_account:
            guest_account = GuestAccount(
                messenger='TELEGRAM',
                messenger_id=str(session.id),
                user_id=user.id
            )
            db.session.add(guest_account)

        db.session.commit()

        return {
            'user': user,
            'student': student,
            'session': session
        }

    # ============================================================
    # Поиск урока по коду
    # ============================================================
    @staticmethod
    def get_lesson_by_code(code):
        """Получить пробный урок по guest_code."""
        if not code:
            return None
        return Lesson.query.filter_by(guest_code=code.strip().upper()).first()