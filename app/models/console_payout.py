from app import db
from datetime import datetime
from app.models.enums import ConsoleTaskStatus, ConsoleBatchStatus


class ConsoleWeeklyTask(db.Model):
    """
    Жизненный цикл:
    - Пн 06:00: создаётся RESERVED (1 занятие)
    - Вс 23:59: reconcile → CONFIRMED / EXPANDED / CANCELLED
    - Пн 00:00: разморозка (TutorWallet.available_balance += frozen)
    - После подтверждения директором → PAID
    """
    __tablename__ = 'console_weekly_tasks'

    id = db.Column(db.Integer, primary_key=True)
    tutor_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=False,
        index=True
    )

    week_start = db.Column(db.Date, nullable=False, index=True)
    week_end = db.Column(db.Date, nullable=False)

    reserve_task_id = db.Column(db.String(100), nullable=True)
    additional_task_id = db.Column(db.String(100), nullable=True)

    status = db.Column(
        db.String(30),
        default=ConsoleTaskStatus.RESERVED.value,
        nullable=False,
        index=True
    )

    conducted_lessons_count = db.Column(db.Integer, default=0, nullable=False)
    conducted_hours = db.Column(db.Numeric(10, 2), nullable=True)
    total_payout_amount = db.Column(db.Integer, default=0, nullable=False)

    batch_id = db.Column(
        db.Integer,
        db.ForeignKey('console_payout_batches.id'),
        nullable=True,
        index=True
    )

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # Relations
    tutor = db.relationship(
        'User',
        foreign_keys=[tutor_id],
        back_populates='weekly_tasks'
    )
    batch = db.relationship('ConsolePayoutBatch', back_populates='tasks')
    lessons = db.relationship('Lesson', backref='weekly_task', lazy='dynamic')

    def __repr__(self):
        return f'<ConsoleWeeklyTask tutor={self.tutor_id} week={self.week_start} status={self.status}>'


class ConsolePayoutBatch(db.Model):
    """
    Пачка выплат в Консоль.Про (создаётся директором при закрытии недели).
    """
    __tablename__ = 'console_payout_batches'

    id = db.Column(db.Integer, primary_key=True)
    director_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=False
    )

    week_start = db.Column(db.Date, nullable=False)
    week_end = db.Column(db.Date, nullable=False)

    total_amount = db.Column(db.Integer, default=0, nullable=False)
    tutors_count = db.Column(db.Integer, default=0, nullable=False)

    status = db.Column(
        db.String(30),
        default=ConsoleBatchStatus.DRAFT.value,
        nullable=False,
        index=True
    )

    console_batch_id = db.Column(db.String(100), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    approved_at = db.Column(db.DateTime, nullable=True)

    # Relations
    director = db.relationship('User', foreign_keys=[director_id], backref='approved_batches')
    tasks = db.relationship('ConsoleWeeklyTask', back_populates='batch', lazy='dynamic')

    def __repr__(self):
        return f'<ConsolePayoutBatch week={self.week_start} status={self.status} total={self.total_amount}>'