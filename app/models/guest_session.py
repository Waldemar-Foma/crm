from app import db
from datetime import datetime, timedelta
import secrets


class GuestSession(db.Model):
    """
    Сессия гостя (только session_token и expires_at).
    
    ⚠️ guest_code УДАЛЁН — теперь он в Lesson.guest_code.
    GuestSession используется только для поддержания сессии после входа.
    """
    __tablename__ = 'guest_sessions'

    id = db.Column(db.Integer, primary_key=True)
    lesson_id = db.Column(
        db.Integer,
        db.ForeignKey('lessons.id'),
        nullable=False,
        index=True
    )
    session_token = db.Column(
        db.String(64),
        unique=True,
        nullable=False,
        index=True
    )
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)
    last_activity = db.Column(db.DateTime, default=datetime.utcnow)

    # Relations
    lesson = db.relationship('Lesson', backref='guest_sessions')
    user = db.relationship('User', foreign_keys=[user_id])

    @staticmethod
    def generate_token():
        """Генерирует уникальный токен сессии."""
        return secrets.token_urlsafe(32)

    @staticmethod
    def create(lesson_id, user_id=None, ttl_days=7):
        """Создаёт новую гостевую сессию."""
        token = GuestSession.generate_token()
        session = GuestSession(
            lesson_id=lesson_id,
            session_token=token,
            user_id=user_id,
            expires_at=datetime.utcnow() + timedelta(days=ttl_days)
        )
        db.session.add(session)
        db.session.commit()
        return session

    def is_valid(self):
        """Проверяет, действительна ли сессия."""
        return self.expires_at > datetime.utcnow()

    def extend(self, days=7):
        """Продлевает сессию."""
        self.expires_at = datetime.utcnow() + timedelta(days=days)
        db.session.commit()

    def __repr__(self):
        return f'<GuestSession {self.id} - lesson={self.lesson_id}>'