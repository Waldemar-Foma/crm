from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models.max_token import MAXToken
from app.services.max_service import send_max_message_sync, send_max_message_sync_detailed, get_bind_link

max_api_bp = Blueprint('max_api', __name__)


@max_api_bp.route('/bind', methods=['POST'])
@login_required
def bind_max():
    """
    Привязать аккаунт MAX через одноразовый токен.
    Генерирует токен и возвращает ссылку для перехода в MAX.
    """
    data = request.get_json() or {}
    max_username = data.get('max_username')

    if not max_username:
        return jsonify({'error': 'Укажите ваш MAX username'}), 400

    max_username = max_username.strip().lstrip('@')

    if not max_username:
        return jsonify({'error': 'Укажите корректный MAX username'}), 400

    # Сохраняем подсказку username, если атрибут объявлен в User
    if hasattr(current_user, 'max_username'):
        current_user.max_username = max_username
        db.session.commit()

    # Генерируем токен (15 минут)
    token = MAXToken.generate(current_user.id, ttl_minutes=15)
    bind_link = get_bind_link(token)

    return jsonify({
        'success': True,
        'message': 'Ссылка для привязки MAX создана',
        'requires_confirmation': True,
        'bind_link': bind_link,
        'expires_in': 15
    })


@max_api_bp.route('/unbind', methods=['POST'])
@login_required
def unbind_max():
    """Отвязать аккаунт MAX"""
    max_id = getattr(current_user, 'max_user_id', None)
    max_user = getattr(current_user, 'max_username', None)

    if not max_id and not max_user:
        return jsonify({'error': 'Аккаунт MAX не привязан'}), 400

    # Удаляем все неиспользованные токены пользователя
    MAXToken.query.filter_by(user_id=current_user.id, used=False).delete()

    if hasattr(current_user, 'max_user_id'):
        current_user.max_user_id = None
    if hasattr(current_user, 'max_username'):
        current_user.max_username = None

    db.session.commit()

    return jsonify({'success': True, 'message': 'Аккаунт MAX отвязан'})


@max_api_bp.route('/status', methods=['GET'])
@login_required
def max_status():
    """Статус привязки MAX в профиле"""
    return jsonify({
        'is_bound': bool(getattr(current_user, 'max_user_id', None)),
        'max_user_id': getattr(current_user, 'max_user_id', None),
        'max_username': getattr(current_user, 'max_username', None),
        'notifications_enabled': getattr(current_user, 'max_notifications', True)
    })


@max_api_bp.route('/send-test', methods=['POST'])
@login_required
def send_test_notification():
    """Отправить тестовое уведомление в MAX"""
    max_user_id = getattr(current_user, 'max_user_id', None)
    max_notifications = getattr(current_user, 'max_notifications', True)

    if not max_user_id:
        return jsonify({'error': 'MAX ID не привязан. Сначала привяжите аккаунт через бота.'}), 400

    if not max_notifications:
        return jsonify({'error': 'Уведомления отключены'}), 400

    success, detail = send_max_message_sync_detailed(
        max_user_id,
        "✅ <b>Тестовое уведомление</b>\n\n"
        "Если вы видите это сообщение, значит привязка MAX работает корректно!\n\n"
        "Теперь вы будете получать уведомления о:\n"
        "• Запросах на изменение данных\n"
        "• Занятиях\n"
        "• Счетах\n"
        "• Задачах"
    )

    if success:
        return jsonify({'success': True, 'message': 'Тестовое уведомление отправлено'})
    else:
        return jsonify({'error': f'Ошибка при отправке уведомления в MAX: {detail}'}), 500


@max_api_bp.route('/generate-bind-link', methods=['GET'])
@login_required
def generate_bind_link():
    """Сгенерировать ссылку привязки для фронтенда"""
    token = MAXToken.generate(current_user.id, ttl_minutes=15)
    link = get_bind_link(token)

    return jsonify({
        'link': link,
        'expires_in': 15
    })
