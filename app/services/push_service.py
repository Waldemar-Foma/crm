import base64
import json
import logging
import os

from flask import current_app
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app import db
from app.models.push_subscription import PushSubscription

logger = logging.getLogger(__name__)


def _b64url(raw):
    return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def _pem_and_public(private_key):
    pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode('ascii')
    point = private_key.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    return pem, _b64url(point)


def vapid_keys():
    folder = current_app.instance_path
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, 'vapid_private.pem')
    env_private = os.environ.get('VAPID_PRIVATE_KEY', '').strip()
    if env_private and os.path.isfile(env_private):
        path = env_private
    elif env_private and 'BEGIN' in env_private and not os.path.exists(path):
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(env_private.replace('\\n', '\n'))
    if not os.path.exists(path):
        key = ec.generate_private_key(ec.SECP256R1())
        pem, _public = _pem_and_public(key)
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(pem)
    public = os.environ.get('VAPID_PUBLIC_KEY', '').strip()
    if not public:
        from py_vapid import Vapid
        point = Vapid.from_file(path).public_key.public_bytes(
            serialization.Encoding.X962,
            serialization.PublicFormat.UncompressedPoint,
        )
        public = _b64url(point)
    return public, path


def ensure_table():
    PushSubscription.__table__.create(db.engine, checkfirst=True)


class PushService:
    @staticmethod
    def public_key():
        return vapid_keys()[0]

    @staticmethod
    def save(user_id, payload, user_agent=None):
        ensure_table()
        endpoint = (payload or {}).get('endpoint')
        keys = (payload or {}).get('keys') or {}
        p256dh = keys.get('p256dh')
        auth = keys.get('auth')
        if not endpoint or not p256dh or not auth:
            raise ValueError('Неполная подписка')
        row = PushSubscription.query.filter_by(endpoint=endpoint).first()
        if row is None:
            row = PushSubscription(endpoint=endpoint)
            db.session.add(row)
        row.user_id = user_id
        row.p256dh = p256dh
        row.auth = auth
        row.user_agent = (user_agent or '')[:300]
        db.session.commit()
        return row

    @staticmethod
    def send(user_id, title, body, url=None):
        try:
            ensure_table()
            from pywebpush import WebPushException, webpush
        except Exception as error:
            logger.error('Web Push недоступен: %s', error)
            return 'Модуль Web Push не установлен'

        _public, private = vapid_keys()
        subject = os.environ.get('VAPID_SUBJECT', 'mailto:director@crm.ru')
        payload = json.dumps({
            'title': title,
            'body': body,
            'icon': '/icons/icon-192.png',
            'url': url or '/',
        }, ensure_ascii=False)
        from py_vapid import Vapid
        vapid = Vapid.from_file(private)
        rows = PushSubscription.query.filter_by(user_id=user_id).all()
        if not rows:
            return 'Нет сохранённой подписки браузера'
        last_error = None
        for row in rows:
            try:
                webpush(
                    subscription_info={
                        'endpoint': row.endpoint,
                        'keys': {'p256dh': row.p256dh, 'auth': row.auth},
                    },
                    data=payload,
                    vapid_private_key=vapid,
                    vapid_claims={'sub': subject},
                )
            except WebPushException as error:
                status = getattr(getattr(error, 'response', None), 'status_code', None)
                if status in (404, 410):
                    db.session.delete(row)
                    last_error = 'Подписка браузера устарела. Включите уведомления ещё раз.'
                else:
                    last_error = str(error)
                    logger.error('Web Push не отправлен (user_id=%s): %s', user_id, error)
            except Exception as error:
                last_error = str(error)
                logger.error('Web Push не отправлен (user_id=%s): %s', user_id, error)
        db.session.commit()
        return last_error
