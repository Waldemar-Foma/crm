"""
Сервис для работы с Bot API мессенджера MAX.

Официальная документация: https://dev.max.ru/docs-api

ВАЖНО (актуально на момент написания):
  - Все запросы идут на домен platform-api2.max.ru (НЕ api.max.ru)
  - Токен передаётся в заголовке Authorization БЕЗ префикса "Bearer":
        Authorization: <token>
  - Отправка сообщения: POST /messages?user_id={id}  (chat_id для групп/каналов)
  - Кнопки: attachments[].type == "inline_keyboard",
    сами кнопки — attachments[].payload.buttons (список строк, строка — список кнопок)
  - Кнопка с обратным вызовом имеет type == "callback" и своё поле payload
    (это то, что прилетит нам обратно в update.callback.payload)
  - Ответ на нажатие кнопки (аналог answerCallbackQuery в Telegram):
    POST /answers?callback_id={callback_id}
  - Форматирование текста: format = "html" или "markdown"
"""

import requests


import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
requests.Session().verify = False

import os
import logging
from flask import current_app

from app import db
from app.models.user import User
from app.models.max_token import MAXToken

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# Конфигурация
# --------------------------------------------------------------------------

MAX_BOT_TOKEN = os.environ.get('MAX_BOT_TOKEN')
MAX_BOT_USERNAME = os.environ.get('MAX_BOT_USERNAME', 'your_crm_bot')

# В .env исторически мог быть указан голый хост (platform-api2.max.ru) —
# нормализуем его до полного https:// URL. Также поддерживаем старое имя
# переменной MAX_API_URL для обратной совместимости.
_raw_host = os.environ.get('MAX_API_BASE_URL') or os.environ.get('MAX_API_URL') or 'platform-api2.max.ru'
if _raw_host.startswith('http://') or _raw_host.startswith('https://'):
    MAX_API_URL = _raw_host.rstrip('/')
else:
    MAX_API_URL = f'https://{_raw_host.rstrip("/")}'

MAX_WEBHOOK_SECRET = os.environ.get('MAX_WEBHOOK_SECRET')

# Эмодзи для сообщений (MAX поддерживает обычные unicode-эмодзи, кастомные
# tg-emoji из телеграм-бота не переносим — их там всё равно нет)
EMOJI_WAVE = '🎆'
EMOJI_EDIT = '✍️'
EMOJI_USER = '👤'
EMOJI_EMAIL = '©'
EMOJI_FIELD = '🔄'
EMOJI_CURRENT = '🕔'
EMOJI_NEW = '🔖'
EMOJI_COMMENT = '💬'
EMOJI_ID = 'ℹ️'
EMOJI_CALENDAR = '🗓'
EMOJI_CHECK = '✅'
EMOJI_CROSS = '❌'
EMOJI_ARROW = '➡️'
EMOJI_LIGHT = '💡'
EMOJI_MONEY = '💰'
EMOJI_BOLT = '⚡️'
EMOJI_BELL = '📣'


def _get_token():
    return MAX_BOT_TOKEN or (current_app.config.get('MAX_BOT_TOKEN') if current_app else None)


def _headers():
    token = _get_token()
    return {
        'Authorization': token or '',
        'Content-Type': 'application/json'
    }


# ==========================================
# 1. НИЗКОУРОВНЕВЫЕ ВЫЗОВЫ API
# ==========================================

def send_max_message_sync(max_user_id: str, text: str, buttons: list = None, format: str = 'html') -> bool:
    """
    Синхронная отправка сообщения пользователю через API MAX.

    :param max_user_id: MAX user_id получателя (то, что раньше называлось chat_id)
    :param text: текст сообщения (до 4000 символов)
    :param buttons: список рядов кнопок в "сыром" формате MAX,
                     например [[{"type": "callback", "text": "...", "payload": "..."}]]
    :param format: "html" (по умолчанию) или "markdown"
    """
    success, _ = send_max_message_sync_detailed(max_user_id, text, buttons, format)
    return success


def send_max_message_sync_detailed(max_user_id: str, text: str, buttons: list = None, format: str = 'html') -> tuple[bool, str]:
    """
    То же самое, что send_max_message_sync, но дополнительно возвращает
    человекочитаемую причину ошибки (для отображения в UI / логах), а не
    просто True/False.

    :returns: (success, error_detail). error_detail is None при успехе.
    """
    token = _get_token()

    if not token:
        msg = "MAX_BOT_TOKEN не установлен на сервере."
        logger.warning(msg)
        return False, msg

    if not max_user_id:
        msg = "max_user_id не указан (аккаунт не привязан)."
        logger.warning(msg)
        return False, msg

    url = f"{MAX_API_URL}/messages"
    params = {"user_id": str(max_user_id)}

    payload = {
        "text": text[:4000],
        "format": format,
    }

    if buttons:
        payload["attachments"] = [
            {
                "type": "inline_keyboard",
                "payload": {"buttons": buttons}
            }
        ]

    try:
        response = requests.post(url, params=params, json=payload, headers=_headers(), timeout=10, verify=False)
        if response.status_code != 200:
            detail = f"{response.status_code}: {response.text[:300]}"
            logger.error(f"Ошибка отправки в MAX (user_id={max_user_id}): {detail}")
            return False, detail
        return True, None
    except requests.RequestException as e:
        detail = str(e)
        logger.error(f"Ошибка отправки в MAX (user_id={max_user_id}): {detail}")
        return False, detail


def answer_max_callback(callback_id: str, text: str = None, new_message_text: str = None, buttons: list = None) -> bool:
    """
    Ответ на нажатие inline-кнопки (аналог answerCallbackQuery / edit_message_text в Telegram).

    :param callback_id: пришедший в update.callback.callback_id
    :param text: всплывающее уведомление пользователю (необязательно)
    :param new_message_text: если передан — сообщение с кнопкой будет отредактировано
    :param buttons: новая клавиатура для отредактированного сообщения
    """
    token = _get_token()
    if not token:
        logger.warning("MAX_BOT_TOKEN не установлен.")
        return False

    if not callback_id:
        return False

    url = f"{MAX_API_URL}/answers"
    params = {"callback_id": callback_id}
    body = {}

    if text:
        body["notification"] = text

    if new_message_text is not None:
        message_body = {"text": new_message_text[:4000], "format": "html"}
        if buttons:
            message_body["attachments"] = [
                {"type": "inline_keyboard", "payload": {"buttons": buttons}}
            ]
        body["message"] = message_body

    try:
        response = requests.post(url, params=params, json=body, headers=_headers(), timeout=10, verify=False)
        if response.status_code != 200:
            logger.error(f"Ошибка ответа на callback {callback_id}: {response.status_code} {response.text}")
            return False
        return True
    except requests.RequestException as e:
        logger.error(f"Ошибка ответа на callback {callback_id}: {e}")
        return False


def get_me() -> dict:
    """Информация о боте (GET /me) — удобно для проверки токена."""
    token = _get_token()
    if not token:
        return {}
    try:
        response = requests.get(f"{MAX_API_URL}/me", headers=_headers(), timeout=10, verify=False)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        logger.error(f"Ошибка получения информации о боте MAX: {e}")
        return {}


def subscribe_webhook(webhook_url: str, secret: str = None, update_types: list = None) -> dict:
    """
    Подписка бота на события через Webhook (POST /subscriptions).
    Нужно вызвать один раз (при деплое/настройке), см. bot/max_bot.py.
    """
    token = _get_token()
    if not token:
        logger.warning("MAX_BOT_TOKEN не установлен.")
        return {'success': False, 'message': 'MAX_BOT_TOKEN не установлен'}

    body = {
        "url": webhook_url,
        "update_types": update_types or [
            "bot_started",
            "bot_stopped",
            "message_created",
            "message_callback",
        ]
    }
    if secret:
        body["secret"] = secret

    try:
        response = requests.post(f"{MAX_API_URL}/subscriptions", json=body, headers=_headers(), timeout=10, verify=False)
        data = response.json() if response.content else {}
        if response.status_code != 200 or not data.get('success', True):
            logger.error(f"Не удалось подписаться на Webhook MAX: {response.status_code} {response.text}")
        return data
    except requests.RequestException as e:
        logger.error(f"Ошибка подписки на Webhook MAX: {e}")
        return {'success': False, 'message': str(e)}


def verify_webhook_secret(headers) -> bool:
    """
    Проверка заголовка X-Max-Bot-Api-Secret на входящем webhook-запросе.
    Если MAX_WEBHOOK_SECRET не задан в окружении — проверка пропускается
    (удобно для локальной разработки), но в проде секрет обязателен.
    """
    if not MAX_WEBHOOK_SECRET:
        return True
    incoming = headers.get('X-Max-Bot-Api-Secret')
    return incoming == MAX_WEBHOOK_SECRET


# ==========================================
# 2. ЛОГИКА ПРИВЯЗКИ И ОТВЯЗКИ АККАУНТА (MAXToken)
# ==========================================

def generate_max_bind_token(user_id: int) -> str:
    """Генерирует одноразовый токен привязки через модель MAXToken."""
    return MAXToken.generate(user_id=user_id, ttl_minutes=15)


def get_bind_link(token: str) -> str:
    """Формирует диплинк для запуска бота в MAX с передачей токена привязки."""
    return f"https://max.ru/{MAX_BOT_USERNAME}?start={token}"


def verify_and_bind_max_user(
    token: str,
    max_user_id: str,
    max_username: str = None,
    max_full_name: str = None,
) -> tuple[bool, str]:
    """Проверяет токен в БД и связывает max_user_id с пользователем CRM."""
    user_id, error_msg = MAXToken.validate_and_link(token, str(max_user_id))

    if error_msg:
        return False, f"Ошибка привязки: {error_msg}"

    user = User.query.get(user_id)
    if not user:
        return False, 'Пользователь CRM не найден.'

    # Проверка: не привязан ли этот MAX-аккаунт к другому пользователю
    existing_user = User.query.filter_by(max_user_id=str(max_user_id)).first()
    if existing_user and existing_user.id != user.id:
        return False, f'Этот аккаунт MAX уже привязан к пользователю {existing_user.full_name or existing_user.email}.'

    # Если целевой пользователь уже привязан к другому MAX-аккаунту
    if user.max_user_id and user.max_user_id != str(max_user_id):
        return False, 'К этому аккаунту CRM уже привязан другой аккаунт MAX. Сначала отвяжите его в веб-интерфейсе.'

    user.max_user_id = str(max_user_id)
    if max_username:
        user.max_username = max_username
    if max_full_name:
        user.max_full_name = max_full_name
    user.max_notifications = True

    db.session.commit()
    return True, f'Аккаунт {user.full_name or user.email} успешно привязан!'


def bind_max_user_by_login(login: str, max_user_id: str, max_username: str = None, max_full_name: str = None) -> tuple[bool, str]:
    """
    Привязка аккаунта по логину (email) — аналог команды /bind в телеграм-боте.
    """
    user = User.query.filter_by(email=login).first()
    if not user:
        return False, f'Пользователь с {login} не найден'

    if user.max_user_id:
        if user.max_user_id == str(max_user_id):
            return True, f'Ваш аккаунт уже привязан к этому MAX!\n\nИмя: {user.full_name}\nПочта: {user.email}\nРоль: {user.role}'
        return False, 'К этому аккаунту уже привязан другой аккаунт MAX! Если это вы, сначала отвяжите старый аккаунт через веб-интерфейс.'

    existing = User.query.filter_by(max_user_id=str(max_user_id)).first()
    if existing and existing.id != user.id:
        return False, f'Этот аккаунт MAX уже привязан к другому аккаунту!\n\nАккаунт: {existing.email}\nИмя: {existing.full_name}'

    user.max_user_id = str(max_user_id)
    if max_username:
        user.max_username = max_username
    if max_full_name:
        user.max_full_name = max_full_name
    user.max_notifications = True
    db.session.commit()

    return True, f'Аккаунт привязан!\n\nИмя: {user.full_name}\nПочта: {user.email}\nРоль: {user.role}'


def unbind_max_user(user_id: int) -> tuple[bool, str]:
    """Отвязывает MAX от пользователя CRM и удаляет токены привязки."""
    user = User.query.get(user_id)
    if not user:
        return False, 'Пользователь не найден.'

    MAXToken.query.filter_by(user_id=user.id).delete()

    user.max_user_id = None
    user.max_username = None
    user.max_full_name = None
    user.max_notifications = False

    db.session.commit()
    return True, 'Аккаунт MAX отвязан.'


def get_user_by_max_id(max_user_id: str):
    """Найти пользователя CRM, привязанного к данному MAX user_id."""
    return User.query.filter_by(max_user_id=str(max_user_id)).first()


# ==========================================
# 3. ВЫСОКОУРОВНЕВАЯ ОТПРАВКА (совместимость со старым кодом)
# ==========================================

def send_max_notification(max_user_id: str, message: str, buttons: list = None):
    """
    Отправить уведомление в MAX с поддержкой кнопок в "телеграм-подобном" формате
    (как использовалось в NotificationService: [{'text': ..., 'callback': ...}]).
    """
    formatted_buttons = None

    if buttons:
        if isinstance(buttons[0], dict):
            formatted_buttons = [[
                {"type": "callback", "text": btn['text'], "payload": btn.get('callback', btn.get('payload'))}
                for btn in buttons
            ]]
        elif isinstance(buttons[0], list):
            formatted_buttons = [
                [
                    {"type": "callback", "text": btn['text'], "payload": btn.get('callback', btn.get('payload'))}
                    for btn in row
                ]
                for row in buttons
            ]

    return send_max_message_sync(max_user_id, message, formatted_buttons)


def send_max_message(max_user_id: str, text: str, buttons: list = None):
    return send_max_notification(max_user_id, text, buttons)


# ==========================================
# 4. ШАБЛОНЫ УВЕДОМЛЕНИЙ (1:1 с bot/notifications.py)
# ==========================================
#
# Клавиатуры теперь живут в app/services/max_keyboards.py — модуле без
# собственных зависимостей (не под пакетом `bot`), поэтому обычный импорт
# на уровне модуля здесь совершенно безопасен и не тянет за собой
# python-telegram-bot/schedule в основное Flask-приложение.

from app.services.max_keyboards import get_approve_reject_keyboard, get_ack_request_keyboard


def send_change_request_notification_max(change_request, manager) -> bool:
    """Отправить уведомление менеджеру о запросе изменений в MAX"""
    max_user_id = getattr(manager, 'max_user_id', None)
    max_enabled = getattr(manager, 'max_notifications', True)

    if not manager or not max_user_id or not max_enabled:
        return False

    field_name_ru = change_request.field_name_ru or change_request.field_name

    message = (
        f"{EMOJI_EDIT} <b>Новый запрос на изменение данных</b>\n\n"
        f"{EMOJI_USER} Ученик: {change_request.user.full_name}\n"
        f"{EMOJI_EMAIL} Email: {change_request.user.email}\n"
        f"{EMOJI_FIELD} Поле: {field_name_ru}\n"
        f"{EMOJI_CURRENT} Текущее: {change_request.current_value or '—'}\n"
        f"{EMOJI_ARROW} Новое: {change_request.requested_value}\n"
        f"{EMOJI_COMMENT} Причина: {change_request.reason or 'Не указана'}\n\n"
        f"{EMOJI_ID} Запрос #{change_request.id}\n"
        f"{EMOJI_CALENDAR} Создан: {change_request.created_at.strftime('%d.%m.%Y %H:%M')}"
    )

    buttons = get_approve_reject_keyboard(change_request.id)
    return send_max_message_sync(max_user_id, message, buttons)


def send_request_approved_notification_max(change_request) -> bool:
    """Уведомить ученика об одобрении запроса в MAX"""
    user = change_request.user
    max_user_id = getattr(user, 'max_user_id', None)
    max_enabled = getattr(user, 'max_notifications', True)

    if not user or not max_user_id or not max_enabled:
        return False

    field_name_ru = change_request.field_name_ru or change_request.field_name

    message = (
        f"{EMOJI_CHECK} <b>Ваш запрос одобрен!</b>\n\n"
        f"{EMOJI_FIELD} Поле: {field_name_ru}\n"
        f"{EMOJI_ARROW} Новое значение: {change_request.requested_value}\n"
        f"{EMOJI_COMMENT} Комментарий: {change_request.review_comment or 'Без комментария'}\n\n"
        f"{EMOJI_ID} Запрос #{change_request.id}"
    )

    buttons = get_ack_request_keyboard(change_request.id)
    return send_max_message_sync(max_user_id, message, buttons)


def send_request_rejected_notification_max(change_request) -> bool:
    """Уведомить ученика об отклонении запроса в MAX"""
    user = change_request.user
    max_user_id = getattr(user, 'max_user_id', None)
    max_enabled = getattr(user, 'max_notifications', True)

    if not user or not max_user_id or not max_enabled:
        return False

    field_name_ru = change_request.field_name_ru or change_request.field_name

    message = (
        f"{EMOJI_CROSS} <b>Ваш запрос отклонён</b>\n\n"
        f"{EMOJI_FIELD} Поле: {field_name_ru}\n"
        f"{EMOJI_COMMENT} Причина: {change_request.review_comment or 'Не указана'}\n\n"
        f"{EMOJI_ID} Запрос #{change_request.id}"
    )

    buttons = get_ack_request_keyboard(change_request.id)
    return send_max_message_sync(max_user_id, message, buttons)
