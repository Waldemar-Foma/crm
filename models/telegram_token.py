from app import db
from datetime import datetime, timedelta
import secrets
import string


class TelegramToken(db.Model):
    __tablename__ = 'telegram_tokens'

    id = db.Column(db.Integer, primary_key=True)
    token = db.Column(db.String(64), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    used = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)

    # Связи
    user = db.relationship(
        'User',
        foreign_keys=[user_id],
        back_populates='telegram_tokens'
    )

    @classmethod
    def generate(cls, user_id, ttl_minutes=15):
        """Сгенерировать новый токен для пользователя"""
        cls.query.filter_by(user_id=user_id, used=False).delete()

        alphabet = string.ascii_letters + string.digits
        token = 't_' + ''.join(secrets.choice(alphabet) for _ in range(16))

        token_record = cls(
            token=token,
            user_id=user_id,
            expires_at=datetime.utcnow() + timedelta(minutes=ttl_minutes)
        )
        db.session.add(token_record)
        db.session.commit()

        return token

    @classmethod
    def validate_and_consume(cls, token):
        """Проверить и сразу использовать токен (идемпотентно)"""
        record = cls.query.filter_by(token=token).first()

        if not record:
            return None, 'Токен не найден'

        if record.used:
            return None, 'Токен уже использован'

        if record.expires_at < datetime.utcnow():
            return None, 'Токен истёк'

        record.used = True
        db.session.commit()

        return record.user_id, None

    def __repr__(self):
        return f'<TelegramToken {self.token[:8]}... (user_id={self.user_id})>'