from app import db
from datetime import datetime


class AuditLog(db.Model):

    __tablename__ = 'audit_logs'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=False,
        index=True
    )

    action = db.Column(db.String(50), nullable=False, index=True)
    entity_type = db.Column(db.String(50), nullable=False)
    entity_id = db.Column(db.Integer, nullable=False)

    old_value = db.Column(db.Text, nullable=True)
    new_value = db.Column(db.Text, nullable=True)
    reason = db.Column(db.Text, nullable=False)  # валидация len >= 30

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # Relations
    user = db.relationship('User', foreign_keys=[user_id], back_populates='audit_logs')

    def __repr__(self):
        return f'<AuditLog {self.action} entity={self.entity_type}#{self.entity_id}>'