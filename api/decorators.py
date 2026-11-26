from functools import wraps
from flask import request, jsonify
from flask_login import login_required, current_user
from app.utils.csrf import CSRFProtection


# ============================================================
# ПУБЛИЧНЫЕ API-ПУТИ (CSRF не проверяется вообще)
# ============================================================
PUBLIC_API_PATHS = {
    '/api/auth/login',
    '/api/auth/register',
    '/api/guest/auth',
}


def api_csrf_required(f):
    """
    Проверяет CSRF-токен, но НЕ требует авторизации.
    Используется для публичных POST-эндпоинтов.
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        if request.path.startswith('/api/webhooks/'):
            return f(*args, **kwargs)

        if request.path in PUBLIC_API_PATHS:
            return f(*args, **kwargs)

        if request.method in ('GET', 'HEAD', 'OPTIONS', 'TRACE'):
            return f(*args, **kwargs)

        token = (
            request.headers.get('X-CSRFToken')
            or request.headers.get('X-CSRF-Token')
        )

        if not token and request.is_json:
            data = request.get_json(silent=True)
            if isinstance(data, dict):
                token = data.get('csrf_token')

        if not token:
            token = request.form.get('csrf_token')

        if not token:
            return jsonify({'error': 'CSRF token required'}), 403

        if not CSRFProtection.validate_token(token):
            return jsonify({'error': 'CSRF token validation failed'}), 403

        return f(*args, **kwargs)

    return decorated


def api_protected(f):
    """Защита API: требует авторизации + CSRF для POST/PUT/DELETE/PATCH."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return jsonify({'error': 'Не авторизован'}), 401

        if request.method in ('POST', 'PUT', 'DELETE', 'PATCH'):
            csrf_token = request.headers.get('X-CSRFToken')

            if not csrf_token and request.is_json:
                data = request.get_json(silent=True) or {}
                csrf_token = data.get('csrf_token')

            if not csrf_token:
                csrf_token = request.form.get('csrf_token')

            if not CSRFProtection.validate_token(csrf_token):
                return jsonify({'error': 'CSRF токен недействителен'}), 403

        return f(*args, **kwargs)

    return decorated_function


def public_api(f):
    """Публичный эндпоинт без CSRF и авторизации."""
    @wraps(f)
    def decorated(*args, **kwargs):
        return f(*args, **kwargs)

    return decorated