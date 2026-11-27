from app import db
from app.models.enums import LeadStatus, LeadOutcome, LeadTariff
from datetime import datetime


class Lead(db.Model):
    """
    Заявка (до конверсии в ученика).
    
    ИНВАРИАНТ: на этапе заявки запись в Student НЕ создаётся.
    """
    __tablename__ = 'leads'

    id = db.Column(db.Integer, primary_key=True)

    # ============================================================
    # Участники
    # ============================================================
    manager_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    tutor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    subject_id = db.Column(db.Integer, db.ForeignKey('subject_catalog.id'), nullable=False)

    # ============================================================
    # Данные ученика и родителя
    # ============================================================
    student_name = db.Column(db.String(100), nullable=False)
    student_email = db.Column(db.String(100), nullable=True)
    student_phone = db.Column(db.String(20), nullable=True)
    student_messenger = db.Column(db.String(20), nullable=True)
    parent_name = db.Column(db.String(100), nullable=True)
    parent_phone = db.Column(db.String(20), nullable=True)
    parent_messenger = db.Column(db.String(20), nullable=True)
    who_pays = db.Column(db.String(20), nullable=True)

    # ============================================================
    # Режим заявки
    # ============================================================
    mode = db.Column(db.String(30), default='FROM_IP', nullable=False)
    tutor_display_name = db.Column(db.String(150), nullable=True)

    # ============================================================
    # Экономика
    # ============================================================
    work_type = db.Column(db.String(20), nullable=False)
    tariff = db.Column(db.String(20), default=LeadTariff.RESPONSE.value, nullable=False)
    tariff_cost = db.Column(db.Integer, nullable=True)

    client_price = db.Column(db.Integer, nullable=False)
    tutor_rate_snapshot = db.Column(db.Integer, nullable=False)
    spread = db.Column(db.Integer, nullable=False)

    # ============================================================
    # Пробный урок
    # ============================================================
    trial_date = db.Column(db.DateTime, nullable=True)
    trial_status = db.Column(db.String(20), default=LeadStatus.NEW.value, nullable=False, index=True)
    outcome = db.Column(db.String(20), default=LeadOutcome.PENDING.value, nullable=False, index=True)
    agreed_at = db.Column(db.DateTime, nullable=True)

    # ============================================================
    # Фиксация заявки
    # ============================================================
    is_fixed = db.Column(db.Boolean, default=False, nullable=False)
    fixed_at = db.Column(db.DateTime, nullable=True)
    fixed_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    converted_at = db.Column(db.DateTime, nullable=True)

    # ============================================================
    # Снятие фиксации
    # ============================================================
    unfix_reason = db.Column(db.Text, nullable=True)
    unfix_requested_at = db.Column(db.DateTime, nullable=True)

    # ============================================================
    # Комментарий
    # ============================================================
    comment = db.Column(db.Text, nullable=True)

    # ============================================================
    # Служебные поля
    # ============================================================
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)

    # ============================================================
    # Relations
    # ============================================================
    manager = db.relationship('User', foreign_keys=[manager_id], back_populates='leads')
    tutor = db.relationship('User', foreign_keys=[tutor_id], back_populates='assigned_leads')
    subject = db.relationship('SubjectCatalog')
    fixed_by_user = db.relationship('User', foreign_keys=[fixed_by])

    student = db.relationship('Student', uselist=False, back_populates='lead')

    trial_lessons = db.relationship(
        'Lesson',
        back_populates='lead',
        lazy='dynamic'
    )

    document_acceptances = db.relationship(
        'DocumentAcceptanceLog',
        back_populates='lead',
        lazy='dynamic'
    )

    # ============================================================
    # Properties (без бизнес-логики)
    # ============================================================
    @property
    def get_spread_category(self):
        """Категория спреда (для UI)."""
        if self.spread < 1200:
            return 'danger', 'Недопустимый'
        elif self.spread < 1600:
            return 'warning', 'Слабый'
        elif self.spread < 2200:
            return 'info', 'Средний'
        else:
            return 'success', 'Сильный'

    # ⚠️ МЕТОД create_lead() УДАЛЁН — переехал в LeadService

    def __repr__(self):
        return f'<Lead {self.student_name} - {self.outcome}>'