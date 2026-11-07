from app import db
from datetime import datetime


class SupportTicket(db.Model):
    __tablename__ = 'support_tickets'

    id = db.Column(db.Integer, primary_key=True)

    # user_id теперь nullable — для публичных обращений с логина
    user_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=True,
        index=True
    )

    manager_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=True,
        index=True
    )

    category = db.Column(db.String(50), nullable=False)
    title = db.Column(db.String(200), nullable=True)
    email_or_id = db.Column(db.String(100), nullable=True)
    description = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), default='new', nullable=False, index=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    resolved_at = db.Column(db.DateTime, nullable=True)

    # Relations
    user = db.relationship(
        'User',
        foreign_keys=[user_id],
        backref='support_tickets'
    )
    manager = db.relationship(
        'User',
        foreign_keys=[manager_id],
        backref='managed_support_tickets'
    )

    def __repr__(self):
        return f'<SupportTicket {self.id} - {self.category} ({self.status})>'