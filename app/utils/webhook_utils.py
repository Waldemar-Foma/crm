import hmac
import hashlib
import time
from flask import current_app, request, jsonify
from functools import wraps

def verify_webhook_signature(data: bytes, signature: str, secret: str) -> bool:
    """
    Проверяет подпись вебхука с использованием HMAC-SHA256.
    """
    if not signature or not secret:
        return False
    
    expected = hmac.new(
        secret.encode('utf-8'),
        data,
        hashlib.sha256
    ).hexdigest()
    
    # Используем постоянное время сравнения для защиты от timing-атак
    return hmac.compare_digest(signature, expected)


def webhook_required(f):
    """
    Декоратор для проверки подписи вебхука.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Получаем секрет из конфига
        secret = current_app.config.get('WEBHOOK_SECRET')
        if not secret:
            return jsonify({'error': 'Webhook secret not configured'}), 500
        
        # Получаем подпись из заголовка
        signature_header = current_app.config.get('WEBHOOK_SIGNATURE_HEADER', 'X-Webhook-Signature')
        signature = request.headers.get(signature_header)
        
        if not signature:
            return jsonify({'error': 'Missing signature'}), 401
        
        # Получаем тело запроса
        data = request.get_data()
        
        # Проверяем подпись
        if not verify_webhook_signature(data, signature, secret):
            return jsonify({'error': 'Invalid signature'}), 401
        
        # Проверяем timestamp (защита от replay-атак)
        timestamp = request.headers.get('X-Webhook-Timestamp')
        if timestamp:
            try:
                ts = int(timestamp)
                current = int(time.time())
                # Разрешено отклонение в 5 минут
                if abs(current - ts) > 300:
                    return jsonify({'error': 'Request too old'}), 401
            except (ValueError, TypeError):
                pass  # Игнорируем, если timestamp невалидный
        
        return f(*args, **kwargs)
    
    return decorated_function


def generate_webhook_signature(data: bytes, secret: str) -> str:
    """
    Генерирует подпись для вебхука (для отправки тестов).
    """
    return hmac.new(
        secret.encode('utf-8'),
        data,
        hashlib.sha256
    ).hexdigest()