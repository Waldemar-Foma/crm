import secrets
import hmac
from flask import session, request, current_app, jsonify
from functools import wraps
from datetime import datetime, timedelta


class CSRFProtection:
    """
    CSRF-защита для форм и API.
    Использует double-submit cookie pattern.
    """

    # Время жизни токена
    TOKEN_TTL = timedelta(hours=1)

    @staticmethod
    def generate_token():
        """Генерирует CSRF-токен и сохраняет его в сессии."""
        if 'csrf_token' not in session:
            token = secrets.token_urlsafe(32)
            session['csrf_token'] = token
            session['csrf_token_created'] = datetime.utcnow().isoformat()
            session.permanent = True
            if current_app:
                current_app.logger.debug(
                    f"CSRF: сгенерирован новый токен {token[:8]}... "
                    f"(session keys: {list(session.keys())})"
                )
        return session['csrf_token']

    @staticmethod
    def validate_token(token):
        """Проверяет CSRF-токен с подробным логированием."""
        if not token:
            if current_app:
                current_app.logger.warning("CSRF: токен не передан")
            return False

        stored = session.get('csrf_token')
        if not stored:
            if current_app:
                current_app.logger.warning(
                    f"CSRF: session пуст. session keys: {list(session.keys())}. "
                    f"Переданный токен: {token[:8]}..."
                )
            return False

        # Проверяем TTL
        created = session.get('csrf_token_created')
        if created:
            try:
                created_dt = datetime.fromisoformat(created)
                if datetime.utcnow() - created_dt > CSRFProtection.TOKEN_TTL:
                    if current_app:
                        current_app.logger.warning(
                            f"CSRF: токен устарел "
                            f"(создан {created}, возраст > {CSRFProtection.TOKEN_TTL})"
                        )
                    session.pop('csrf_token', None)
                    session.pop('csrf_token_created', None)
                    return False
            except (ValueError, TypeError) as e:
                if current_app:
                    current_app.logger.warning(f"CSRF: ошибка парсинга даты: {e}")

        # Сравнение постоянным временем
        match = hmac.compare_digest(stored, token)
        if not match and current_app:
            current_app.logger.warning(
                f"CSRF: несовпадение. "
                f"stored={stored[:8]}... token={token[:8]}..."
            )
        return match

    @staticmethod
    def require_csrf(f):
        """Декоратор для проверки CSRF-токена в запросах."""
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if request.method in ('GET', 'HEAD', 'OPTIONS', 'TRACE'):
                return f(*args, **kwargs)

            token = (
                request.headers.get('X-CSRFToken')
                or request.headers.get('X-CSRF-Token')
            )

            if not token and request.is_json:
                data = request.get_json(silent=True) or {}
                token = data.get('csrf_token')

            if not token:
                token = request.form.get('csrf_token')

            if not token:
                token = request.args.get('csrf_token')

            if not CSRFProtection.validate_token(token):
                if request.is_json:
                    return jsonify({'error': 'CSRF token validation failed'}), 403
                from flask import render_template
                return render_template('errors/csrf_error.html'), 403

            return f(*args, **kwargs)

        return decorated_function


# ============================================
# ХЕЛПЕРЫ ДЛЯ ШАБЛОНОВ
# ============================================

def csrf_token():
    """Возвращает CSRF-токен для шаблонов."""
    return CSRFProtection.generate_token()


def csrf_input():
    """Возвращает HTML-инпут со CSRF-токеном."""
    token = CSRFProtection.generate_token()
    return f'<input type="hidden" name="csrf_token" value="{token}">'


def validate_csrf(token):
    """Проверка токена для API."""
    return CSRFProtection.validate_token(token)