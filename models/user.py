from flask_login import UserMixin
from app import db
from app.models.enums import Role
from datetime import datetime


class User(db.Model, UserMixin):
    __tablename__ = 'users'

    # ============================================================
    # Основные поля
    # ============================================================
    id = db.Column(db.Integer, primary_key=True)
    uid = db.Column(db.String(20), unique=True, nullable=True)
    email = db.Column(db.String(100), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(200), nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), nullable=False, default=Role.MANAGER.value, index=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # ============================================================
    # Иерархия сотрудников
    # ============================================================
    manager_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)

    # ============================================================
    # Профиль (общее)
    # ============================================================
    phone = db.Column(db.String(20), nullable=True)
    timezone = db.Column(db.String(50), default='Europe/Moscow')
    avatar = db.Column(db.Integer, default=1)
    display_name = db.Column(db.String(100), nullable=True)

    # ============================================================
    # Репетитор
    # ============================================================
    subject = db.Column(db.String(50), nullable=True)
    hourly_rate = db.Column(db.Integer, nullable=True)
    hours = db.Column(db.Integer, default=0)

    # ============================================================
    # Экономика сотрудника (вводит Директор)
    # ============================================================
    fixed_salary = db.Column(db.Integer, default=0)
    bonus_per_trial = db.Column(db.Integer, default=0)
    hr_fixed_salary = db.Column(db.Integer, default=0)
    hr_bonus_per_task = db.Column(db.Integer, default=0)
    premium_account = db.Column(db.Integer, default=0)
    account_status = db.Column(db.String(20), default='active')

    # ============================================================
    # Ученик (роль STUDENT)
    # ============================================================
    grade = db.Column(db.Integer, nullable=True)
    parent_phone = db.Column(db.String(20), nullable=True)

    # ============================================================
    # Связь с единым учебным делом (STUDENT / PARENT)
    # ============================================================
    student_id = db.Column(
        db.Integer,
        db.ForeignKey('students.id'),
        nullable=True,
        index=True
    )

    # ============================================================
    # Telegram
    # ============================================================
    telegram_id = db.Column(db.String(100), unique=True, nullable=True)
    telegram_username = db.Column(db.String(100), nullable=True)
    telegram_full_name = db.Column(db.String(200), nullable=True)
    telegram_notifications = db.Column(db.Boolean, default=True)

    # ============================================================
    # MAX
    # ============================================================
    max_user_id = db.Column(db.String(100), unique=True, nullable=True)
    max_username = db.Column(db.String(100), nullable=True)
    max_full_name = db.Column(db.String(200), nullable=True)
    max_notifications = db.Column(db.Boolean, default=True)

    # ============================================================
    # Личные настройки
    # ============================================================
    telegram = db.Column(db.String(100), nullable=True)  # @username (для связи)
    max_id = db.Column(db.String(100), nullable=True)    # legacy
    notification_settings = db.Column(db.JSON, default=lambda: {
        'lesson_reminder_minutes': 15,
        'email_notifications': True,
        'push_notifications': True
    })

    # ============================================================
    # Relations
    # ============================================================
    # Иерархия
    managed_users = db.relationship(
        'User',
        foreign_keys=[manager_id],
        backref='manager',
        remote_side=[id]
    )

    # Единое учебное дело (для STUDENT и PARENT)
    student_profile = db.relationship(
        'Student',
        foreign_keys=[student_id],
        back_populates='accounts'
    )

    # Кошелёк репетитора
    tutor_wallet = db.relationship(
        'TutorWallet',
        back_populates='tutor',
        uselist=False,
        cascade='all, delete-orphan'
    )

    # Задания Консоль.Про
    weekly_tasks = db.relationship(
        'ConsoleWeeklyTask',
        foreign_keys='ConsoleWeeklyTask.tutor_id',
        back_populates='tutor',
        lazy='dynamic'
    )

    audit_logs = db.relationship(
        'AuditLog',
        foreign_keys='AuditLog.user_id',
        back_populates='user',
        lazy='dynamic'
    )

    # Лиды
    leads = db.relationship(
        'Lead',
        foreign_keys='Lead.manager_id',
        back_populates='manager',
        lazy='dynamic'
    )
    assigned_leads = db.relationship(
        'Lead',
        foreign_keys='Lead.tutor_id',
        back_populates='tutor',
        lazy='dynamic'
    )

    # Уведомления
    notifications = db.relationship(
        'Notification',
        back_populates='user',
        lazy='dynamic'
    )

    # Запросы на изменение
    change_requests = db.relationship(
        'ChangeRequest',
        foreign_keys='ChangeRequest.user_id',
        back_populates='user',
        lazy='dynamic'
    )
    managed_requests = db.relationship(
        'ChangeRequest',
        foreign_keys='ChangeRequest.manager_id',
        back_populates='manager',
        lazy='dynamic'
    )

    # Guest accounts
    guest_accounts = db.relationship(
        'GuestAccount',
        foreign_keys='GuestAccount.user_id',
        back_populates='user',
        overlaps="guest_account,user_guest"
    )

    tutor_subjects = db.relationship(
        'TutorSubject',
        foreign_keys='TutorSubject.tutor_id',
        back_populates='tutor',
        cascade='all, delete-orphan',
        lazy='selectin'
    )

    # Токены Telegram/MAX
    telegram_tokens = db.relationship(
        'TelegramToken',
        foreign_keys='TelegramToken.user_id',
        back_populates='user',
        lazy='dynamic',
        cascade='all, delete-orphan'
    )
    max_tokens = db.relationship(
        'MAXToken',
        foreign_keys='MAXToken.user_id',
        back_populates='user',
        lazy='dynamic',
        cascade='all, delete-orphan'
    )

    @property
    def display_id(self):
        if self.uid:
            return self.uid
        role_prefix = {
            'DIRECTOR': 'DR',
            'MANAGER': 'MG',
            'TUTOR': 'TT',
            'STUDENT': 'ST',
            'PARENT': 'PR',
            'GUEST': 'GS',
            'HR': 'HR',
        }.get(self.role, 'US')
        return f"{role_prefix}{self.id:03d}"

    @property
    def subject_names(self):
        """Список названий предметов репетитора (для отображения)."""
        return [ts.subject.full_name for ts in self.tutor_subjects if ts.is_active and ts.subject]

    @property
    def primary_subject(self):
        """Основной предмет репетитора (для карточки)."""
        for ts in self.tutor_subjects:
            if ts.is_primary and ts.is_active and ts.subject:
                return ts.subject
        # fallback — первый активный
        for ts in self.tutor_subjects:
            if ts.is_active and ts.subject:
                return ts.subject
        return None

    @property
    def primary_subject_name(self):
        """Название основного предмета (для отображения в карточке)."""
        subj = self.primary_subject
        return subj.full_name if subj else (self.subject or '—')

    @property
    def is_director(self):
        return self.role == Role.DIRECTOR.value

    @property
    def is_manager(self):
        return self.role == Role.MANAGER.value

    @property
    def is_tutor(self):
        return self.role == Role.TUTOR.value

    @property
    def is_student(self):
        return self.role == Role.STUDENT.value

    @property
    def is_parent(self):
        return self.role == Role.PARENT.value

    @property
    def is_guest(self):
        return self.role == Role.GUEST.value

    @property
    def is_hr(self):
        return self.role == Role.HR.value

    def get_id(self):
        return str(self.id)

    def __repr__(self):
        return f'<User {self.full_name} ({self.role})>'