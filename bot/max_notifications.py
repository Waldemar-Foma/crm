"""
Шаблоны уведомлений для MAX-бота.

Прямой аналог bot/notifications.py (Telegram): те же три сценария —
разовое уведомление с кнопкой "Ознакомлен", уведомление менеджеру о
запросе на изменение данных, и напоминание о занятии ученику+репетитору.

Используется из bot/scheduler.py (дублирует отправку в MAX рядом с Telegram)
и может вызываться напрямую откуда угодно в приложении.
"""

import logging
from app import create_app, db
from app.models import User, Notification
from app.services.max_keyboards import (
    get_ack_keyboard,
    get_approve_reject_keyboard,
    get_confirm_keyboard,
    get_ack_request_keyboard,
)
from app.services.max_service import send_max_message_sync

logger = logging.getLogger(__name__)

EMOJI_CHECK = '✅'
EMOJI_CROSS = '❌'
EMOJI_LIGHT = '💡'
EMOJI_MONEY = '💰'
EMOJI_BOLT = '⚡️'
EMOJI_EDIT = '✍️'
EMOJI_USER = '👤'
EMOJI_EMAIL = '©'
EMOJI_FIELD = '🔄'
EMOJI_CURRENT = '🕔'
EMOJI_COMMENT = '💬'
EMOJI_ID = 'ℹ️'
EMOJI_CALENDAR = '🗓'
EMOJI_ARROW = '➡️'


def send_notification(user, title, message, notif_type='info', extra_buttons=None):
    """Отправить уведомление пользователю в MAX (и создать запись Notification)"""
    if not user or not getattr(user, 'max_user_id', None) or not getattr(user, 'max_notifications', True):
        return False

    app = create_app()
    with app.app_context():
        notif = Notification(
            user_id=user.id,
            title=title,
            message=message,
            type=notif_type
        )
        db.session.add(notif)
        db.session.commit()

        buttons = get_ack_keyboard(notif.id)

        return send_max_message_sync(
            user.max_user_id,
            f"{EMOJI_BOLT} {title}\n\n{message}",
            buttons,
        )


def send_change_request_to_manager(change_request, manager):
    """Отправить уведомление менеджеру о запросе в MAX"""
    if not manager or not getattr(manager, 'max_user_id', None) or not getattr(manager, 'max_notifications', True):
        return False

    field_name_ru = change_request.field_name_ru or change_request.field_name

    message = (
        f"{EMOJI_LIGHT} <b>Новый запрос на изменение данных</b>\n\n"
        f"{EMOJI_USER} Ученик: {change_request.user.full_name}\n"
        f"{EMOJI_EMAIL} Логин: {change_request.user.email}\n"
        f"{EMOJI_FIELD} Поле: {field_name_ru}\n"
        f"{EMOJI_CURRENT} Текущее: {change_request.current_value or '-'}\n"
        f"{EMOJI_ARROW} Новое: {change_request.requested_value}\n"
        f"{EMOJI_COMMENT} Причина: {change_request.reason or 'Не указана'}\n\n"
        f"{EMOJI_ID} Запрос #{change_request.id}\n"
        f"{EMOJI_CALENDAR} Создан: {change_request.created_at.strftime('%d.%m.%Y %H:%M')}"
    )

    buttons = get_approve_reject_keyboard(change_request.id)

    return send_max_message_sync(manager.max_user_id, message, buttons)


def send_lesson_reminder(lesson, minutes):
    """Отправить напоминание о занятии в MAX (ученику и репетитору)"""
    app = create_app()
    with app.app_context():
        from app.models import Lesson
        lesson = Lesson.query.get(lesson.id)
        if not lesson:
            return

        buttons = get_confirm_keyboard(lesson.id)

        # Ученику
        if lesson.student and lesson.student.user:
            student_user = lesson.student.user
            if getattr(student_user, 'max_user_id', None) and getattr(student_user, 'max_notifications', True):
                send_max_message_sync(
                    student_user.max_user_id,
                    f"{EMOJI_BOLT} Напоминание о занятии через {minutes} мин!\n\n"
                    f"Предмет: {lesson.student_subject.subject.full_name}\n"
                    f"Репетитор: {lesson.tutor.full_name}\n"
                    f"Дата: {lesson.scheduled_at.strftime('%d.%m.%Y %H:%M')}",
                    buttons,
                )

        # Репетитору
        if lesson.tutor and getattr(lesson.tutor, 'max_user_id', None) and getattr(lesson.tutor, 'max_notifications', True):
            send_max_message_sync(
                lesson.tutor.max_user_id,
                f"{EMOJI_BOLT} Напоминание о занятии через {minutes} мин!\n\n"
                f"Предмет: {lesson.student_subject.subject.full_name}\n"
                f"Ученик: {lesson.student.full_name}\n"
                f"Дата: {lesson.scheduled_at.strftime('%d.%m.%Y %H:%M')}",
                buttons,
            )
