from app import db
from datetime import datetime, timedelta
import secrets
import string


class MAXToken(db.Model):
    __tablename__ = 'max_tokens'

    id = db.Column(db.Integer, primary_key=True)
    token = db.Column(db.String(64), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    max_user_id = db.Column(db.String(64), unique=False, nullable=True, index=True)
    used = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)

    # Связи
    user = db.relationship(
        'User',
        foreign_keys=[user_id],
        back_populates='max_tokens'
    )

    @classmethod
    def generate(cls, user_id, ttl_minutes=15):
        cls.query.filter_by(user_id=user_id, used=False).delete()

        alphabet = string.ascii_letters + string.digits
        token = 'm_' + ''.join(secrets.choice(alphabet) for _ in range(16))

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
        """
        Проверить токен без привязки к конкретному max_user_id
        (аналог TelegramToken.validate_and_consume — используется, если
        нужно только узнать user_id, не сохраняя ещё сам max_user_id).
        """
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

    @classmethod
    def validate_and_link(cls, token, max_user_id):
        """Проверить токен и привязать max_user_id к пользователю CRM"""
        record = cls.query.filter_by(token=token).first()

        if not record:
            return None, 'Токен не найден'

        if record.used:
            return None, 'Токен уже использован'

        if record.expires_at < datetime.utcnow():
            return None, 'Токен истёк'

        # Очищаем max_user_id у старых (уже неактуальных) токенов этого
        # MAX-аккаунта, чтобы не копить мусор в таблице при повторных привязках
        cls.query.filter(
            cls.max_user_id == str(max_user_id),
            cls.id != record.id
        ).update({'max_user_id': None})

        record.used = True
        record.max_user_id = str(max_user_id)
        db.session.commit()

        return record.user_id, None

    @classmethod
    def get_user_by_max_id(cls, max_user_id):
        """Найти привязанный user_id по ID из MAX"""
        record = cls.query.filter_by(max_user_id=str(max_user_id), used=True).first()
        return record.user_id if record else None

    def __repr__(self):
        return f'<MAXToken {self.token[:8]}... (user_id={self.user_id}, max_id={self.max_user_id})>'