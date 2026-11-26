import os
import logging
import asyncio
import threading
import time
from flask import current_app
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup

logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN')

# Кастомные эмодзи
EMOJI_EDIT = '<tg-emoji emoji-id="5258331647358540449">✍️</tg-emoji>'
EMOJI_USER = '<tg-emoji emoji-id="5258011929993026890">👤</tg-emoji>'
EMOJI_EMAIL = '<tg-emoji emoji-id="5258507474729704350">©</tg-emoji>'
EMOJI_FIELD = '<tg-emoji emoji-id="5260687119092817530">🔄</tg-emoji>'
EMOJI_CURRENT = '<tg-emoji emoji-id="5258419835922030550">🕔</tg-emoji>'
EMOJI_NEW = '<tg-emoji emoji-id="5359629206948976159">🔖</tg-emoji>'
EMOJI_COMMENT = '<tg-emoji emoji-id="5258215846450305872">💬</tg-emoji>'
EMOJI_ID = '<tg-emoji emoji-id="5258503720928288433">ℹ️</tg-emoji>'
EMOJI_CALENDAR = '<tg-emoji emoji-id="5258105663359294787">🗓</tg-emoji>'
EMOJI_CHECK = '<tg-emoji emoji-id="5260726538302660868">✅</tg-emoji>'
EMOJI_CROSS = '<tg-emoji emoji-id="5260342697075416641">❌</tg-emoji>'
EMOJI_ARROW = '<tg-emoji emoji-id="5258438568291576769">➡️</tg-emoji>'


def send_telegram_message_sync(chat_id: int, text: str, reply_markup=None, parse_mode='HTML') -> bool:
    """
    Синхронная обёртка для отправки сообщения через Telegram Bot API.
    ФИКС: используем asyncio.run() вместо создания нового цикла.
    """
    token = BOT_TOKEN or (current_app.config.get('TELEGRAM_BOT_TOKEN') if current_app else None)
    
    if not token:
        logger.warning("TELEGRAM_BOT_TOKEN не установлен.")
        return False

    async def _send():
        bot = Bot(token=token)
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=parse_mode,
                reply_markup=reply_markup
            )
            return True
        except Exception as e:
            logger.error(f"Ошибка отправки: {e}")
            return False
        finally:
            await bot.close()

    # ФИКС: используем asyncio.run() для выполнения асинхронной функции
    try:
        return asyncio.run(_send())
    except RuntimeError as e:
        # Если цикл уже запущен (например, в Jupyter/Flask debug)
        if "event loop" in str(e).lower():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(_send())
            finally:
                loop.close()
        else:
            logger.error(f"Ошибка выполнения: {e}")
            return False


def _send_in_thread(user_id, text, reply_markup=None, parse_mode=None):
    """Отправка сообщения в отдельном потоке"""
    result = [False]
    
    def run():
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                result[0] = loop.run_until_complete(
                    send_telegram_message_async(user_id, text, reply_markup, parse_mode)
                )
            finally:
                loop.close()
        except Exception as e:
            logger.error(f"Error sending message in thread: {e}")
            result[0] = False
    
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout=15)  # Ждем максимум 15 секунд
    
    return result[0]


async def send_telegram_message_async(user_id, text, reply_markup=None, parse_mode=None):
    """Асинхронная отправка сообщения в Telegram"""
    try:
        bot = Bot(token=BOT_TOKEN)
        await bot.send_message(
            chat_id=user_id,
            text=text,
            parse_mode=parse_mode,
            reply_markup=reply_markup
        )
        await bot.close()
        return True
    except Exception as e:
        logger.error(f"Error sending message async: {e}")
        return False


def send_telegram_notification(user_id, message, buttons=None, parse_mode='HTML'):
    """Отправить уведомление в Telegram с поддержкой кнопок"""
    reply_markup = None
    
    if buttons:
        keyboard = []
        
        if buttons and isinstance(buttons[0], dict):
            keyboard = [[
                InlineKeyboardButton(btn['text'], callback_data=btn['callback'])
                for btn in buttons
            ]]
        elif buttons and isinstance(buttons[0], list):
            keyboard = [
                [InlineKeyboardButton(btn['text'], callback_data=btn['callback'])
                 for btn in row]
                for row in buttons
            ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
    
    return send_telegram_message_sync(user_id, message, reply_markup, parse_mode)


def send_telegram_message(user_id, text, buttons=None, parse_mode='HTML'):
    return send_telegram_notification(user_id, text, buttons, parse_mode)


def send_change_request_notification(change_request, manager):
    """Отправить уведомление менеджеру о запросе"""
    # Используем импорт внутри функции, чтобы избежать циклических импортов
    try:
        from bot.keyboards import get_approve_reject_keyboard
    except ImportError:
        # Если бот не установлен, используем упрощенный вариант
        def get_approve_reject_keyboard(request_id):
            keyboard = [
                [
                    InlineKeyboardButton("✓ Одобрить", callback_data=f"approve_request_{request_id}"),
                    InlineKeyboardButton("✕ Отклонить", callback_data=f"reject_request_{request_id}")
                ],
                [
                    InlineKeyboardButton("Посмотреть", callback_data=f"view_request_{request_id}")
                ]
            ]
            return InlineKeyboardMarkup(keyboard)
    
    if not manager or not manager.telegram_id or not manager.telegram_notifications:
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
    
    reply_markup = get_approve_reject_keyboard(change_request.id)
    
    return send_telegram_message_sync(manager.telegram_id, message, reply_markup, parse_mode='HTML')


def send_request_approved_notification(change_request):
    """Уведомить ученика об одобрении"""
    try:
        from bot.keyboards import get_ack_request_keyboard
    except ImportError:
        def get_ack_request_keyboard(request_id):
            keyboard = [[InlineKeyboardButton(f"{EMOJI_CHECK} Ознакомлен", callback_data=f"ack_request_{request_id}")]]
            return InlineKeyboardMarkup(keyboard)
    
    user = change_request.user
    if not user or not user.telegram_id or not user.telegram_notifications:
        return False
    
    field_name_ru = change_request.field_name_ru or change_request.field_name
    
    message = (
        f"{EMOJI_CHECK} <b>Ваш запрос одобрен!</b>\n\n"
        f"{EMOJI_FIELD} Поле: {field_name_ru}\n"
        f"{EMOJI_ARROW} Новое значение: {change_request.requested_value}\n"
        f"{EMOJI_COMMENT} Комментарий: {change_request.review_comment or 'Без комментария'}\n\n"
        f"{EMOJI_ID} Запрос #{change_request.id}"
    )
    
    reply_markup = get_ack_request_keyboard(change_request.id)
    
    return send_telegram_message_sync(user.telegram_id, message, reply_markup, parse_mode='HTML')


def send_request_rejected_notification(change_request):
    """Уведомить ученика об отклонении"""
    try:
        from bot.keyboards import get_ack_request_keyboard
    except ImportError:
        def get_ack_request_keyboard(request_id):
            keyboard = [[InlineKeyboardButton(f"{EMOJI_CHECK} Ознакомлен", callback_data=f"ack_request_{request_id}")]]
            return InlineKeyboardMarkup(keyboard)
    
    user = change_request.user
    if not user or not user.telegram_id or not user.telegram_notifications:
        return False
    
    field_name_ru = change_request.field_name_ru or change_request.field_name
    
    message = (
        f"{EMOJI_CROSS} <b>Ваш запрос отклонён</b>\n\n"
        f"{EMOJI_FIELD} Поле: {field_name_ru}\n"
        f"{EMOJI_COMMENT} Причина: {change_request.review_comment or 'Не указана'}\n\n"
        f"{EMOJI_ID} Запрос #{change_request.id}"
    )
    
    reply_markup = get_ack_request_keyboard(change_request.id)
    
    return send_telegram_message_sync(user.telegram_id, message, reply_markup, parse_mode='HTML')