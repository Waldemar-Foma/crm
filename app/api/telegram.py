from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import User, TelegramToken

telegram_api_bp = Blueprint('telegram_api', __name__)


@telegram_api_bp.route('/bind', methods=['POST'])
@login_required
def bind_telegram():
    """
    Привязать Telegram аккаунт через токен.
    Теперь просто генерируем токен и возвращаем ссылку.
    """
    data = request.get_json()
    telegram_username = data.get('telegram_username')
    
    if not telegram_username:
        return jsonify({'error': 'Укажите ваш Telegram username'}), 400
    
    # Очищаем username от @
    telegram_username = telegram_username.strip().lstrip('@')
    
    if not telegram_username:
        return jsonify({'error': 'Укажите корректный Telegram username'}), 400
    
    # Сохраняем username (пока только как подсказку для пользователя)
    current_user.telegram_username = telegram_username
    db.session.commit()
    
    # Генерируем токен (живёт 15 минут)
    token = TelegramToken.generate(current_user.id, ttl_minutes=15)
    
    # Формируем ссылку для бота
    bot_username = 'Tut0rDeskCRM_bot'
    bind_link = f"https://t.me/{bot_username}?start={token}"
    
    return jsonify({
        'success': True,
        'message': f'Ссылка для привязки Telegram создана',
        'requires_confirmation': True,
        'bind_link': bind_link,
        'expires_in': 15  # минут
    })


@telegram_api_bp.route('/unbind', methods=['POST'])
@login_required
def unbind_telegram():
    """Отвязать Telegram аккаунт"""
    if not current_user.telegram_id and not current_user.telegram_username:
        return jsonify({'error': 'Telegram аккаунт не привязан'}), 400
    
    # Удаляем все неиспользованные токены пользователя
    TelegramToken.query.filter_by(user_id=current_user.id, used=False).delete()
    
    current_user.telegram_id = None
    current_user.telegram_username = None
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Telegram аккаунт отвязан'})


@telegram_api_bp.route('/status', methods=['GET'])
@login_required
def telegram_status():
    """Статус привязки Telegram"""
    return jsonify({
        'is_bound': bool(current_user.telegram_id),
        'telegram_id': current_user.telegram_id,
        'telegram_username': current_user.telegram_username,
        'notifications_enabled': current_user.telegram_notifications
    })


@telegram_api_bp.route('/send-test', methods=['POST'])
@login_required
def send_test_notification():
    """Отправить тестовое уведомление в Telegram"""
    if not current_user.telegram_id:
        return jsonify({'error': 'Telegram ID не привязан. Сначала привяжите аккаунт через бота.'}), 400
    
    if not current_user.telegram_notifications:
        return jsonify({'error': 'Уведомления отключены'}), 400
    
    from app.services.telegram_service import send_telegram_message_sync
    
    success = send_telegram_message_sync(
        current_user.telegram_id,
        "✅ **Тестовое уведомление**\n\n"
        "Если вы видите это сообщение, значит привязка Telegram работает корректно!\n\n"
        "Теперь вы будете получать уведомления о:\n"
        "• Запросах на изменение данных\n"
        "• Занятиях\n"
        "• Счетах\n"
        "• Задачах",
        parse_mode='HTML'
    )
    
    if success:
        return jsonify({'success': True, 'message': 'Тестовое уведомление отправлено'})
    else:
        return jsonify({'error': 'Ошибка при отправке уведомления'}), 500


@telegram_api_bp.route('/generate-bind-link', methods=['GET'])
@login_required
def generate_bind_link():
    """
    Сгенерировать ссылку для привязки Telegram через бота.
    Используем токен вместо email.
    """
    # Генерируем токен (живёт 15 минут)
    token = TelegramToken.generate(current_user.id, ttl_minutes=15)
    
    bot_username = 'Tut0rDeskCRM_bot'
    link = f"https://t.me/{bot_username}?start={token}"
    
    return jsonify({
        'link': link,
        'expires_in': 15
    })