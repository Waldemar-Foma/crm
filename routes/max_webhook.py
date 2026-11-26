"""
Webhook-эндпоинт для чат-бота MAX.

Функционально это прямой аналог bot/handlers.py + bot/bot.py из телеграм-бота,
только устроенный вокруг вебхука (MAX работает по HTTPS push, а не по
long polling): вместо `Application`/`CommandHandler` тут один Flask-роут,
который разбирает объект Update и вызывает нужный обработчик.

Поддерживаемые команды (1:1 с телеграм-ботом):
    /start [токен]  — стартовое сообщение / привязка по диплинку
    /bind <email>   — привязка аккаунта по логину
    /stop           — отключить уведомления
    /help           — список команд
    /status         — статус привязки
    /notify_on      — включить уведомления

Поддерживаемые callback'и (payload кнопок, 1:1 с телеграм-ботом):
    confirm_bind_<user_id>[_<email>], cancel_bind_<user_id>,
    enable_notif,
    ack_<notification_id>, ack_request_<request_id>,
    approve_request_<request_id>, reject_request_<request_id>, view_request_<request_id>,
    confirm_<lesson_id>,
    view_invoice_<invoice_id>,
    view_task_<task_id>
"""

import logging
from datetime import datetime

from flask import Blueprint, request, jsonify

from app import db
from app.models import User, Notification, ChangeRequest
from app.models.max_token import MAXToken
from app.services.max_service import (
    send_max_message,
    send_max_message_sync,
    answer_max_callback,
    verify_and_bind_max_user,
    bind_max_user_by_login,
    verify_webhook_secret,
    MAX_BOT_USERNAME,
)
from app.services.max_keyboards import (
    get_confirm_bind_keyboard,
    get_ack_keyboard,
    get_ack_request_keyboard,
    get_approve_reject_keyboard,
    get_confirm_keyboard,
    get_invoice_keyboard,
    get_task_keyboard,
)

logger = logging.getLogger(__name__)

max_webhook_bp = Blueprint('max_webhook_bp', __name__)

# Эмодзи (без кастомных tg-emoji — в MAX используются обычные unicode)
EMOJI_WAVE = '🎆'
EMOJI_CHECK = '✅'
EMOJI_CROSS = '❌'
EMOJI_LIGHT = '💡'
EMOJI_MONEY = '💰'
EMOJI_BOLT = '⚡️'
EMOJI_BELL = '📣'
EMOJI_EDIT = '✍️'
EMOJI_USER = '👤'
EMOJI_EMAIL = '©'
EMOJI_FIELD = '🔄'
EMOJI_CURRENT = '🕔'
EMOJI_COMMENT = '💬'
EMOJI_ID = 'ℹ️'
EMOJI_CALENDAR = '🗓'
EMOJI_ARROW = '➡️'


# --------------------------------------------------------------------------
# Точка входа Webhook
# --------------------------------------------------------------------------

@max_webhook_bp.route('/webhook/max', methods=['POST'])
def handle_max_webhook():
    """Приём вебхуков от платформы MAX (объект Update)."""
    if not verify_webhook_secret(request.headers):
        logger.warning("MAX webhook: неверный X-Max-Bot-Api-Secret")
        return jsonify({'status': 'forbidden'}), 200  # 200, чтобы MAX не ретраил бесконечно

    update = request.get_json(silent=True) or {}
    update_type = update.get('update_type')

    try:
        if update_type == 'bot_started':
            _handle_bot_started(update)
        elif update_type == 'message_created':
            _handle_message_created(update)
        elif update_type == 'message_callback':
            _handle_message_callback(update)
        # bot_stopped / dialog_removed и прочее — молча игнорируем, как и
        # телеграм-бот не имеет для них отдельного обработчика
    except Exception:
        logger.exception(f"Ошибка обработки MAX update ({update_type})")

    return jsonify({'status': 'ok'}), 200


# --------------------------------------------------------------------------
# /start (и запуск бота по диплинку)
# --------------------------------------------------------------------------

def _handle_bot_started(update: dict):
    """
    Событие bot_started приходит, когда пользователь впервые запускает бота
    или переходит по диплинку https://max.ru/<bot>?start=<payload>.
    Это прямой аналог команды /start с аргументом в телеграм-боте.
    """
    # ВАЖНО: для приватных диалогов 1-на-1 сообщения адресуются по user_id
    # собеседника (update.user.user_id), а НЕ по update.chat_id — это разные
    # идентификаторы в MAX (chat_id — идентификатор диалога, user_id — адрес
    # доставки). Раньше здесь по ошибке в первую очередь брался chat_id, из-за
    # чего POST /messages?user_id=<chat_id> отвечал 404 dialog.not.found.
    user_info = update.get('user') or {}
    chat_id = str(user_info.get('user_id') or update.get('chat_id') or '')
    token = update.get('payload')  # None, если пользователь просто нажал "Начать"

    if not chat_id:
        return

    if token:
        _bind_by_token(chat_id, token, user_info)
    else:
        _send_plain_start(chat_id, user_info)


def _bind_by_token(chat_id: str, token: str, user_info: dict):
    max_username = user_info.get('username')
    max_full_name = user_info.get('name')

    success, msg = verify_and_bind_max_user(
        token=token,
        max_user_id=chat_id,
        max_username=max_username,
        max_full_name=max_full_name or f"user_{chat_id}",
    )

    if not success:
        send_max_message_sync(
            chat_id,
            f"{EMOJI_CROSS} <b>Ошибка привязки</b>\n\n{msg}\n\nПопробуйте снова через веб-интерфейс CRM.",
        )
        return

    user = User.query.filter_by(max_user_id=chat_id).first()
    send_max_message_sync(
        chat_id,
        f"{EMOJI_CHECK} <b>Привязка успешно выполнена!</b>\n\n"
        f"MAX привязан к аккаунту:\n"
        f"{EMOJI_USER} {user.full_name}\n"
        f"{EMOJI_EMAIL} {user.email}\n\n"
        f"Теперь вы будете получать уведомления в MAX.\n\n"
        f"Команды:\n"
        f"/help — список команд\n"
        f"/notify_on — включить уведомления\n"
        f"/stop — отключить уведомления",
    )


def _send_plain_start(chat_id: str, user_info: dict):
    user = User.query.filter_by(max_user_id=chat_id).first()

    if user:
        status = "включены" if user.max_notifications else "отключены"
        send_max_message_sync(
            chat_id,
            f"{EMOJI_WAVE} Привет, {user.full_name}!\n"
            f"{EMOJI_CHECK} Аккаунт привязан\n"
            f"{EMOJI_BELL} Уведомления: {status}\n\n"
            f"Команды:\n"
            f"/help — список команд\n"
            f"/notify_on — включить уведомления\n"
            f"/stop — отключить уведомления",
        )
    else:
        send_max_message_sync(
            chat_id,
            f"{EMOJI_WAVE} Добро пожаловать в TutorDesk!\n\n"
            f"Для привязки аккаунта:\n"
            f"1. В веб-интерфейсе нажмите «Подключить MAX»\n"
            f"2. Перейдите по ссылке в MAX\n"
            f"3. Нажмите «Начать»\n\n"
            f"Или привяжите аккаунт вручную:\n"
            f"/bind ваш_email@example.ru\n\n"
            f"Команды:\n"
            f"/help — список команд",
        )


# --------------------------------------------------------------------------
# Текстовые сообщения / команды
# --------------------------------------------------------------------------

def _handle_message_created(update: dict):
    message = update.get('message') or {}
    sender = message.get('sender') or {}
    body = message.get('body') or {}
    text = (body.get('text') or '').strip()

    chat_id = str(sender.get('user_id') or '')
    if not chat_id or not text:
        return

    if not text.startswith('/'):
        # Бот работает только по командам — как и телеграм-версия, которая
        # регистрирует лишь CommandHandler'ы и не отвечает на произвольный текст
        return

    parts = text.split()
    command = parts[0].lower()
    args = parts[1:]

    if command == '/start':
        # Пользователь мог вручную набрать "/start <токен>" текстом —
        # обрабатываем это так же, как bot_started с payload
        if args:
            user_info = {'username': sender.get('username'), 'name': sender.get('name')}
            _bind_by_token(chat_id, args[0], user_info)
        else:
            _send_plain_start(chat_id, sender)

    elif command == '/bind':
        _handle_bind_command(chat_id, sender, args)

    elif command == '/stop':
        _handle_stop_command(chat_id)

    elif command == '/help':
        _handle_help_command(chat_id)

    elif command == '/status':
        _handle_status_command(chat_id)

    elif command == '/notify_on':
        _handle_notify_on_command(chat_id)

    else:
        send_max_message_sync(chat_id, "Команда не распознана. Введите /help.")


def _handle_bind_command(chat_id: str, sender: dict, args: list):
    """Команда /bind email@example.com — привязка по логину без токена."""
    if not args:
        send_max_message_sync(chat_id, "Укажите логин:\n/bind user@example.com")
        return

    login = args[0]
    success, msg = bind_max_user_by_login(
        login,
        chat_id,
        max_username=sender.get('username'),
        max_full_name=sender.get('name'),
    )

    if success and 'ознакомлен' not in msg.lower():
        # Если это была новая привязка — прикладываем клавиатуру подтверждения,
        # как в телеграм-версии (get_ack_keyboard(0))
        send_max_message_sync(chat_id, f"{EMOJI_CHECK} {msg}", get_ack_keyboard(0))
    else:
        prefix = EMOJI_CHECK if success else EMOJI_CROSS
        send_max_message_sync(chat_id, f"{prefix} {msg}")


def _handle_stop_command(chat_id: str):
    user = User.query.filter_by(max_user_id=chat_id).first()
    if user:
        user.max_notifications = False
        db.session.commit()
        send_max_message_sync(
            chat_id,
            f"{EMOJI_CROSS} Уведомления отключены\n\nЧтобы включить снова: /notify_on",
        )
    else:
        send_max_message_sync(chat_id, "Аккаунт не привязан\nИспользуйте /bind user@example.com")


def _handle_help_command(chat_id: str):
    send_max_message_sync(
        chat_id,
        f"{EMOJI_LIGHT} Команды TutorDesk\n\n"
        "/start — Начать работу\n"
        "/bind логин — Привязать аккаунт\n"
        "/notify_on — Включить уведомления\n"
        "/stop — Отключить уведомления\n"
        "/status — Статус привязки\n"
        "/help — Помощь\n\n"
        f"{EMOJI_BELL} Уведомления:\n"
        "• Занятия за 30 и 5 минут\n"
        "• Счета (создание/оплата)\n"
        "• Задачи (назначение/дедлайн)\n"
        "• Заявки (новые/изменения)\n"
        "• Запросы на изменение данных",
    )


def _handle_status_command(chat_id: str):
    user = User.query.filter_by(max_user_id=chat_id).first()
    if user:
        send_max_message_sync(
            chat_id,
            f"{EMOJI_WAVE} Статус\n\n"
            f"Имя: {user.full_name}\n"
            f"Почта: {user.email}\n"
            f"Роль: {user.role}\n"
            f"Уведомления: {'Включены' if user.max_notifications else 'Отключены'}",
        )
    else:
        send_max_message_sync(chat_id, "Аккаунт не привязан\nИспользуйте /bind user@example.com")


def _handle_notify_on_command(chat_id: str):
    user = User.query.filter_by(max_user_id=chat_id).first()
    if not user:
        send_max_message_sync(chat_id, "Аккаунт не привязан\nИспользуйте /bind user@example.com")
        return

    user.max_notifications = True
    db.session.commit()
    send_max_message_sync(
        chat_id,
        f"{EMOJI_CHECK} Уведомления включены!\n\n"
        f"Теперь вы будете получать уведомления о:\n"
        f"• Занятиях (за 30 и 5 минут)\n"
        f"• Счетах\n"
        f"• Задачах\n"
        f"• Заявках на изменение данных",
    )


# --------------------------------------------------------------------------
# Обработка нажатий на inline-кнопки (message_callback)
# --------------------------------------------------------------------------

def _handle_message_callback(update: dict):
    callback = update.get('callback') or {}
    callback_id = callback.get('callback_id')
    data = callback.get('payload') or ''

    click_user = callback.get('user') or (update.get('message') or {}).get('sender') or {}
    chat_id = str(click_user.get('user_id') or '')

    user = User.query.filter_by(max_user_id=chat_id).first() if chat_id else None

    # ============================================
    # ПОДТВЕРЖДЕНИЕ ПРИВЯЗКИ (confirm_bind_)
    # Допускается вызов до того, как max_user_id привязан в БД
    # ============================================
    if data.startswith('confirm_bind_'):
        parts = data.split('_')
        target_user_id = int(parts[2])

        target_user = User.query.get(target_user_id)
        if not target_user:
            _answer(callback_id, "Пользователь не найден")
            return

        target_user.max_user_id = chat_id
        if click_user.get('username'):
            target_user.max_username = click_user.get('username')
        target_user.max_notifications = True
        db.session.commit()

        _answer(
            callback_id,
            new_text=(
                f"{EMOJI_CHECK} <b>Привязка подтверждена!</b>\n\n"
                f"MAX успешно привязан к аккаунту:\n"
                f"{EMOJI_USER} {target_user.full_name}\n"
                f"{EMOJI_EMAIL} {target_user.email}\n\n"
                f"Теперь вы будете получать уведомления в MAX."
            ),
        )
        return

    # ============================================
    # ОТМЕНА ПРИВЯЗКИ (cancel_bind_)
    # ============================================
    if data.startswith('cancel_bind_'):
        target_user_id = int(data.split('_')[2])
        target_user = User.query.get(target_user_id)
        if target_user:
            target_user.max_username = None
            db.session.commit()

        _answer(callback_id, new_text=f"{EMOJI_CROSS} Привязка отменена")
        return

    # Проверка привязки аккаунта для остальных команд
    if not user:
        _answer(callback_id, "Аккаунт не привязан")
        return

    # ============================================
    # ВКЛЮЧИТЬ УВЕДОМЛЕНИЯ
    # ============================================
    if data == "enable_notif":
        user.max_notifications = True
        db.session.commit()
        _answer(callback_id, new_text=f"{EMOJI_CHECK} Уведомления включены!")
        return

    # ============================================
    # ОЗНАКОМЛЕН С УВЕДОМЛЕНИЕМ (ack_)
    # ============================================
    if data.startswith('ack_') and not data.startswith('ack_request_'):
        notif_id = int(data.split('_')[1])
        notif = Notification.query.get(notif_id)
        if notif and notif.user_id == user.id:
            notif.is_read = True
            db.session.commit()
            _answer(callback_id, new_text=f"{EMOJI_CHECK} Ознакомлен")
        else:
            _answer(callback_id, "Уведомление не найдено")
        return

    # ============================================
    # ОЗНАКОМЛЕН С ЗАПРОСОМ (ack_request_)
    # ============================================
    if data.startswith('ack_request_'):
        request_id = int(data.split('_')[2])
        change_request = ChangeRequest.query.get(request_id)
        if change_request:
            _answer(callback_id, new_text=f"{EMOJI_CHECK} Вы ознакомлены с запросом #{request_id}")
        else:
            _answer(callback_id, "Запрос не найден")
        return

    # ============================================
    # ОДОБРИТЬ ЗАПРОС (approve_request_)
    # ============================================
    if data.startswith('approve_request_'):
        request_id = int(data.split('_')[2])
        change_request = ChangeRequest.query.get(request_id)

        if not change_request:
            _answer(callback_id, f"Запрос #{request_id} не найден")
            return
        if change_request.status != 'pending':
            _answer(callback_id, f"Запрос уже {change_request.status}")
            return

        target_user = User.query.get(change_request.user_id)
        if not target_user:
            _answer(callback_id, "Пользователь не найден")
            return

        field_name = change_request.field_name
        requested_value = change_request.requested_value

        if hasattr(target_user, field_name):
            if field_name in ['grade']:
                setattr(target_user, field_name, int(requested_value) if requested_value else None)
            else:
                setattr(target_user, field_name, requested_value)

        change_request.status = 'approved'
        change_request.reviewed_at = datetime.utcnow()
        db.session.commit()

        _answer(
            callback_id,
            new_text=(
                f"{EMOJI_CHECK} Запрос #{request_id} одобрен!\n\n"
                f"Пользователь: {target_user.full_name}\n"
                f"Поле: {change_request.field_name_ru}\n"
                f"Новое значение: {requested_value}"
            ),
        )

        # Уведомляем ученика
        if target_user.max_user_id and target_user.max_notifications:
            send_max_message_sync(
                target_user.max_user_id,
                f"{EMOJI_CHECK} Ваш запрос одобрен!\n\n"
                f"Поле: {change_request.field_name_ru}\n"
                f"Новое значение: {requested_value}\n\n"
                f"Запрос #{change_request.id}",
                get_ack_request_keyboard(change_request.id),
            )
        return

    # ============================================
    # ОТКЛОНИТЬ ЗАПРОС (reject_request_)
    # ============================================
    if data.startswith('reject_request_'):
        request_id = int(data.split('_')[2])
        change_request = ChangeRequest.query.get(request_id)

        if not change_request:
            _answer(callback_id, f"Запрос #{request_id} не найден")
            return
        if change_request.status != 'pending':
            _answer(callback_id, f"Запрос уже {change_request.status}")
            return

        change_request.status = 'rejected'
        change_request.reviewed_at = datetime.utcnow()
        db.session.commit()

        _answer(callback_id, new_text=f"{EMOJI_CROSS} Запрос #{request_id} отклонён")

        target_user = User.query.get(change_request.user_id)
        if target_user and target_user.max_user_id and target_user.max_notifications:
            send_max_message_sync(
                target_user.max_user_id,
                f"{EMOJI_CROSS} Ваш запрос отклонён\n\n"
                f"Поле: {change_request.field_name_ru}\n"
                f"Причина: {change_request.review_comment or 'Не указана'}\n\n"
                f"Запрос #{change_request.id}",
                get_ack_request_keyboard(change_request.id),
            )
        return

    # ============================================
    # ПОСМОТРЕТЬ ЗАПРОС (view_request_)
    # ============================================
    if data.startswith('view_request_'):
        request_id = int(data.split('_')[2])
        change_request = ChangeRequest.query.get(request_id)

        if not change_request:
            _answer(callback_id, f"Запрос #{request_id} не найден")
            return

        status_map = {
            'pending': 'На рассмотрении',
            'approved': 'Одобрен',
            'rejected': 'Отклонён'
        }

        _answer(
            callback_id,
            new_text=(
                f"{EMOJI_WAVE} Запрос #{request_id}\n\n"
                f"{EMOJI_USER} Пользователь: {change_request.user.full_name}\n"
                f"{EMOJI_EMAIL} Почта: {change_request.user.email}\n"
                f"{EMOJI_FIELD} Поле: {change_request.field_name_ru}\n"
                f"{EMOJI_CURRENT} Текущее: {change_request.current_value or '-'}\n"
                f"{EMOJI_ARROW} Новое: {change_request.requested_value}\n"
                f"{EMOJI_COMMENT} Причина: {change_request.reason or 'Не указана'}\n"
                f"{EMOJI_CALENDAR} Создан: {change_request.created_at.strftime('%d.%m.%Y %H:%M')}\n"
                f"{EMOJI_ID} Статус: {status_map.get(change_request.status, change_request.status)}"
            ),
        )
        return

    # ============================================
    # ПОДТВЕРДИТЬ ЗАНЯТИЕ (confirm_)
    # ============================================
    if data.startswith('confirm_'):
        lesson_id = int(data.split('_')[1])
        from app.models import Lesson
        lesson = Lesson.query.get(lesson_id)
        if lesson:
            _answer(
                callback_id,
                new_text=(
                    f"{EMOJI_CHECK} Занятие подтверждено!\n\n"
                    f"Предмет: {lesson.student_subject.subject.full_name}\n"
                    f"Репетитор: {lesson.tutor.full_name}\n"
                    f"Дата: {lesson.scheduled_at.strftime('%d.%m.%Y %H:%M')}"
                ),
            )
        else:
            _answer(callback_id, "Занятие не найдено")
        return

    # ============================================
    # СЧЕТА (view_invoice_)
    # ============================================
    if data.startswith('view_invoice_'):
        invoice_id = int(data.split('_')[2])
        from app.models import Invoice
        invoice = Invoice.query.get(invoice_id)
        if invoice:
            _answer(
                callback_id,
                new_text=(
                    f"{EMOJI_MONEY} Счет #{invoice.id}\n\n"
                    f"Ученик: {invoice.student.full_name}\n"
                    f"Сумма: {invoice.total_amount} ₽\n"
                    f"Статус: {invoice.status}\n"
                    f"Создан: {invoice.created_at.strftime('%d.%m.%Y %H:%M')}"
                ),
            )
        else:
            _answer(callback_id, "Счёт не найден")
        return

    # ============================================
    # ЗАДАЧИ (view_task_)
    # ============================================
    if data.startswith('view_task_'):
        task_id = int(data.split('_')[2])
        from app.models import Task
        task = Task.query.get(task_id)
        if task:
            _answer(
                callback_id,
                new_text=(
                    f"{EMOJI_WAVE} Задача #{task.id}\n\n"
                    f"Название: {task.title}\n"
                    f"От: {task.from_user.full_name}\n"
                    f"Кому: {task.to_user.full_name}\n"
                    f"Статус: {task.status}\n"
                    f"Создана: {task.created_at.strftime('%d.%m.%Y %H:%M')}"
                ),
            )
        else:
            _answer(callback_id, "Задача не найдена")
        return

    # ============================================
    # НЕИЗВЕСТНЫЙ CALLBACK
    # ============================================
    logger.warning(f"Unknown MAX callback: {data}")
    _answer(callback_id, new_text=f"Неизвестная команда: {data}")


def _answer(callback_id: str, notification_text: str = None, new_text: str = None):
    """
    Небольшой хелпер: отвечает на callback всплывающим уведомлением и/или
    редактирует исходное сообщение (аналог query.answer() + query.edit_message_text()).
    """
    if not callback_id:
        return
    answer_max_callback(
        callback_id,
        text=notification_text if notification_text and not new_text else None,
        new_message_text=new_text,
    )
