from app import db
from datetime import datetime, timedelta
import secrets


class ManagerInviteCode(db.Model):
    """
    Индивидуальный код менеджера для привязки ученика (MGR-XXXXXX).
    Генерируется при конверсии заявки в ученика.
    """
    __tablename__ = 'manager_invite_codes'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    manager_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=False,
        index=True
    )
    student_id = db.Column(
        db.Integer,
        db.ForeignKey('students.id'),
        nullable=True,
        index=True
    )

    is_used = db.Column(db.Boolean, default=False, nullable=False)
    used_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=True)

    # Relations
    manager = db.relationship('User', foreign_keys=[manager_id], backref='invite_codes')
    student = db.relationship('Student', foreign_keys=[student_id], backref='invite_code')

    @staticmethod
    def generate_code(manager_id, ttl_days=14):
        """Генерирует уникальный код MGR-XXXXXX."""
        alphabet = '23456789ABCDEFGHJKLMNPQRSTUVWXYZ'
        while True:
            code = 'MGR-' + ''.join(secrets.choice(alphabet) for _ in range(6))
            if not ManagerInviteCode.query.filter_by(code=code).first():
                break

        return ManagerInviteCode(
            code=code,
            manager_id=manager_id,
            expires_at=datetime.utcnow() + timedelta(days=ttl_days)
        )

    def __repr__(self):
        return f'<ManagerInviteCode {self.code} manager={self.manager_id}>'