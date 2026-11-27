from app import db
from app.models.enums import LessonOutcome, PayoutStatus
from datetime import datetime, timedelta
import secrets


class Lesson(db.Model):
    """
    Занятие (пробное или обычное).
    
    Пробный урок (is_trial=True):
    - Создаётся ДО появления Student
    - Привязан к lead_id
    - Имеет guest_code для гостевого входа
    - После конверсии связывается со student_id, guest_code сбрасывается
    
    Экономика:
    - tutor_earned_rub — начисление репетитору за урок
    - is_paid — оплачен ли клиентом
    - payout_status — PENDING → FROZEN → AVAILABLE → PAID
    """
    __tablename__ = 'lessons'

    id = db.Column(db.Integer, primary_key=True)

    # ============================================================
    # Участники
    # ============================================================
    student_id = db.Column(
        db.Integer,
        db.ForeignKey('students.id'),
        nullable=True,   # NULL для пробного до конверсии
        index=True
    )
    student_subject_id = db.Column(
        db.Integer,
        db.ForeignKey('student_subjects.id'),
        nullable=True    # NULL для пробного до конверсии
    )
    tutor_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=False,
        index=True
    )
    lead_id = db.Column(
        db.Integer,
        db.ForeignKey('leads.id'),
        nullable=True,   # для пробного урока
        index=True
    )

    # ============================================================
    # Время
    # ============================================================
    scheduled_at = db.Column(db.DateTime, nullable=False, index=True)
    duration_hours = db.Column(db.Numeric(4, 2), default=1.0, nullable=False)

    # ============================================================
    # Результат
    # ============================================================
    outcome = db.Column(db.String(30), nullable=True)
    comment = db.Column(db.String(500), nullable=True)

    # ============================================================
    # Пробный урок и гостевой контур
    # ============================================================
    is_trial = db.Column(db.Boolean, default=False, nullable=False, index=True)
    guest_code = db.Column(
        db.String(10),
        unique=True,
        index=True,
        nullable=True
    )
    is_offer_signed = db.Column(db.Boolean, default=False, nullable=False)
    meeting_link = db.Column(db.String(500), nullable=True)

    # ============================================================
    # Методические заметки репетитора
    # ============================================================
    tutor_notes = db.Column(db.Text, nullable=True)
    curriculum_plan = db.Column(db.Text, nullable=True)
    curriculum_attachments = db.Column(db.JSON, nullable=True)

    # ============================================================
    # Экономика и выплаты
    # ============================================================
    tutor_earned_rub = db.Column(db.Integer, default=0, nullable=False)
    # Неизменяемый снимок расчёта на момент закрытия. Поздние правки тарифов его не меняют.
    rate_work_type = db.Column(db.String(20), nullable=True)
    rate_base = db.Column(db.Integer, nullable=True)
    rate_load_bonus = db.Column(db.Integer, nullable=True)
    rate_retention_bonus = db.Column(db.Integer, nullable=True)
    rate_per_hour = db.Column(db.Integer, nullable=True)
    rate_minutes = db.Column(db.Integer, nullable=True)
    rate_weekly_hours = db.Column(db.Numeric(8, 2), nullable=True)
    rate_active_days = db.Column(db.Integer, nullable=True)
    rate_summer = db.Column(db.Boolean, nullable=True)
    client_amount_rub = db.Column(db.Integer, nullable=True)
    is_paid = db.Column(db.Boolean, default=False, nullable=False, index=True)
    paid_at = db.Column(db.DateTime, nullable=True)
    payout_status = db.Column(
        db.String(30),
        default=PayoutStatus.PENDING.value,
        nullable=False,
        index=True
    )
    weekly_task_id = db.Column(
        db.Integer,
        db.ForeignKey('console_weekly_tasks.id'),
        nullable=True,
        index=True
    )

    # ============================================================
    # Откат и перенос
    # ============================================================
    is_rolled_back = db.Column(db.Boolean, default=False, nullable=False)
    rollback_reason = db.Column(db.String(500), nullable=True)
    rollback_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    rescheduled_to = db.Column(db.DateTime, nullable=True)
    reschedule_reason = db.Column(db.String(500), nullable=True)

    # ============================================================
    # Серии
    # ============================================================
    is_series = db.Column(db.Boolean, default=False)
    series_id = db.Column(db.Integer, db.ForeignKey('series.id'), nullable=True)
    moved_from = db.Column(db.DateTime, nullable=True)
    move_reason = db.Column(db.String(500), nullable=True)

    # ============================================================
    # Служебные поля
    # ============================================================
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)

    # ============================================================
    # Relations
    # ============================================================
    student = db.relationship('Student', back_populates='lessons')
    student_subject = db.relationship('StudentSubject', back_populates='lessons')
    tutor = db.relationship('User', foreign_keys=[tutor_id])
    lead = db.relationship('Lead', back_populates='trial_lessons')
    rollback_by_user = db.relationship('User', foreign_keys=[rollback_by])
    series = db.relationship('Series', back_populates='lessons')

    # ============================================================
    # Methods
    # ============================================================
    @staticmethod
    def generate_guest_code(length=6):
        """
        Генерирует уникальный 6-символьный guest_code для пробного урока.
        
        Алфавит без визуально похожих символов:
        - Исключены: 0, O, 1, I, L, 5, S, B, 8
        - Осталось: 31 символ → 31^6 ≈ 887 млн комбинаций
        """
        alphabet = 'ACDEFGHJKMNPQRTUVWXYZ2346789'   # 28 символов
        max_attempts = 100

        for _ in range(max_attempts):
            code = ''.join(secrets.choice(alphabet) for _ in range(length))
            if not Lesson.query.filter_by(guest_code=code).first():
                return code

        raise RuntimeError(
            f'Не удалось сгенерировать уникальный guest_code за {max_attempts} попыток'
        )

    def generate_guest_link(self):
        """Генерирует ссылку для гостевого доступа."""
        from flask import url_for
        base_url = url_for('guest.login', _external=True)
        return f"{base_url}?code={self.guest_code}"

    def is_guest_code_valid(self):
        """Проверяет, действителен ли guest_code (не аннулирован)."""
        return bool(self.guest_code) and not self.student_id

    def __repr__(self):
        return f'<Lesson {self.id} - {self.outcome or "scheduled"}>'