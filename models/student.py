from app import db
from app.models.enums import StudentStatus
from datetime import datetime, timedelta
from decimal import Decimal
import secrets


class Student(db.Model):

    __tablename__ = 'students'

    id = db.Column(db.Integer, primary_key=True)

    # ============================================================
    # Основные данные
    # ============================================================
    full_name = db.Column(db.String(100), nullable=False, index=True)
    email = db.Column(db.String(100), nullable=True)
    phone = db.Column(db.String(20), nullable=True)
    messenger = db.Column(db.String(20), nullable=True)
    messenger_id = db.Column(db.String(100), nullable=True)
    grade = db.Column(db.Integer, nullable=True)

    # ============================================================
    # Привязка к менеджеру и заявке
    # ============================================================
    manager_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=False,
        index=True
    )
    lead_id = db.Column(
        db.Integer,
        db.ForeignKey('leads.id'),
        nullable=True,
        unique=True
    )

    # ============================================================
    # Статус
    # ============================================================
    status = db.Column(
        db.String(20),
        default=StudentStatus.NEW.value,
        nullable=False,
        index=True
    )
    source = db.Column(db.String(30), nullable=False, default='LEAD')

    # ============================================================
    # Данные родителя (для связи)
    # ============================================================
    parent_name = db.Column(db.String(100), nullable=True)
    parent_phone = db.Column(db.String(20), nullable=True)
    parent_messenger = db.Column(db.String(20), nullable=True)
    who_pays = db.Column(db.String(20), default='parent')

    # ============================================================
    # Временные метки статусов
    # ============================================================
    activated_at = db.Column(db.DateTime, nullable=True)
    archived_at = db.Column(db.DateTime, nullable=True)
    paused_at = db.Column(db.DateTime, nullable=True)
    paused_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    no_lesson_days = db.Column(db.Integer, default=0, nullable=False)

    # ============================================================
    # Семейный код (PAR-XXXXXX) для привязки родителя
    # ============================================================
    family_access_code = db.Column(
        db.String(20),
        unique=True,
        index=True,
        nullable=True
    )
    family_code_expires_at = db.Column(db.DateTime, nullable=True)

    # ============================================================
    # Guest account (привязка к мессенджеру)
    # ============================================================
    guest_account_id = db.Column(
        db.Integer,
        db.ForeignKey('guest_accounts.id'),
        nullable=True
    )

    # ============================================================
    # Служебные поля
    # ============================================================
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)

    # ============================================================
    # Relations
    # ============================================================
    manager = db.relationship('User', foreign_keys=[manager_id])
    paused_by = db.relationship('User', foreign_keys=[paused_by_id])
    lead = db.relationship('Lead', back_populates='student')

    # Аккаунты (STUDENT + PARENT)
    accounts = db.relationship(
        'User',
        foreign_keys='User.student_id',
        back_populates='student_profile',
        lazy='select'
    )

    # Предметы
    subjects = db.relationship(
        'StudentSubject',
        back_populates='student',
        lazy='select',
        cascade='all, delete-orphan'
    )

    # Занятия
    lessons = db.relationship(
        'Lesson',
        back_populates='student',
        lazy='dynamic'
    )

    # Кошелёк (единый рублёвый)
    wallet = db.relationship(
        'ClientWallet',
        back_populates='student',
        uselist=False,
        cascade='all, delete-orphan'
    )

    # Транзакции Точки
    tochka_transactions = db.relationship(
        'TochkaTransaction',
        back_populates='student',
        lazy='dynamic'
    )

    invoices = db.relationship('Invoice', back_populates='student', lazy='dynamic')

    # Журнал акцепта документов
    document_acceptances = db.relationship(
        'DocumentAcceptanceLog',
        back_populates='student',
        lazy='dynamic'
    )

    # Guest account
    guest_account = db.relationship('GuestAccount', foreign_keys=[guest_account_id])

    # ============================================================
    # Methods
    # ============================================================
    def generate_family_code(self, ttl_days=14):
        """Генерирует семейный код PAR-XXXXXX для привязки родителя."""
        alphabet = '23456789ABCDEFGHJKLMNPQRSTUVWXYZ'
        while True:
            code = 'PAR-' + ''.join(secrets.choice(alphabet) for _ in range(6))
            if not Student.query.filter_by(family_access_code=code).first():
                break

        self.family_access_code = code
        self.family_code_expires_at = datetime.utcnow() + timedelta(days=ttl_days)
        return code

    def is_family_code_valid(self):
        """Проверяет, действителен ли семейный код."""
        if not self.family_access_code or not self.family_code_expires_at:
            return False
        return datetime.utcnow() < self.family_code_expires_at

    def __repr__(self):
        return f'<Student {self.full_name} ({self.status})>'


class StudentSubject(db.Model):
    """
    Предмет, который изучает ученик у конкретного репетитора.
    
    ⚠️ balance_hours УДАЛЁН — баланс ведётся единым рублёвым кошельком.
    """
    __tablename__ = 'student_subjects'

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer,
        db.ForeignKey('students.id'),
        nullable=False,
        index=True
    )
    subject_id = db.Column(
        db.Integer,
        db.ForeignKey('subject_catalog.id'),
        nullable=False
    )
    tutor_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=False,
        index=True
    )

    work_type = db.Column(db.String(20), nullable=False)
    client_price = db.Column(db.Integer, nullable=False)          # ₽/час
    tutor_rate_snapshot = db.Column(db.Integer, nullable=False)   # ₽/час
    spread = db.Column(db.Integer, nullable=False)                # client_price - tutor_rate_snapshot

    is_active = db.Column(db.Boolean, default=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)

    # Relations
    student = db.relationship('Student', back_populates='subjects')
    subject = db.relationship('SubjectCatalog')
    tutor = db.relationship('User', foreign_keys=[tutor_id])

    lessons = db.relationship(
        'Lesson',
        back_populates='student_subject',
        lazy='dynamic'
    )
    series = db.relationship(
        'Series',
        back_populates='student_subject',
        lazy='dynamic'
    )
    invoice_items = db.relationship(
        'InvoiceItem',
        back_populates='student_subject',
        lazy='dynamic',
    )
    hour_balance = db.relationship(
        'SubjectHourBalance',
        back_populates='student_subject',
        uselist=False,
    )

    def __repr__(self):
        return f'<StudentSubject student={self.student_id} subject={self.subject_id}>'


# Регистрация связанных моделей, чтобы связи счетов и часов резолвились
# даже если пакет models импортирован не целиком.
from app.models.invoice import Invoice, InvoiceItem  # noqa: E402,F401
from app.models.subject_hours import SubjectHourBalance  # noqa: E402,F401