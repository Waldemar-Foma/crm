import logging
from app import create_app, db
from app.models import User, Notification
from bot.keyboards import (
    get_ack_keyboard,
    get_approve_reject_keyboard,
    get_confirm_keyboard,
    get_invoice_keyboard,
    get_task_keyboard,
    get_ack_request_keyboard
)
from app.services.telegram_service import send_telegram_message_sync

logger = logging.getLogger(__name__)

# Кастомные эмодзи
EMOJI_CHECK = '<tg-emoji emoji-id="5260726538302660868">✅</tg-emoji>'
EMOJI_CROSS = '<tg-emoji emoji-id="5260342697075416641">❌</tg-emoji>'
EMOJI_LIGHT = '<tg-emoji emoji-id="5258216851472654189">💡</tg-emoji>'
EMOJI_MONEY = '<tg-emoji emoji-id="5258204546391351475">💰</tg-emoji>'
EMOJI_BOLT = '<tg-emoji emoji-id="5323761960829862762">⚡️</tg-emoji>'
EMOJI_EDIT = '<tg-emoji emoji-id="5258331647358540449">✍️</tg-emoji>'
EMOJI_USER = '<tg-emoji emoji-id="5258011929993026890">👤</tg-emoji>'
EMOJI_EMAIL = '<tg-emoji emoji-id="5258507474729704350">©</tg-emoji>'
EMOJI_FIELD = '<tg-emoji emoji-id="5260687119092817530">🔄</tg-emoji>'
EMOJI_CURRENT = '<tg-emoji emoji-id="5258419835922030550">🕔</tg-emoji>'
EMOJI_COMMENT = '<tg-emoji emoji-id="5258215846450305872">💬</tg-emoji>'
EMOJI_ID = '<tg-emoji emoji-id="5258503720928288433">ℹ️</tg-emoji>'
EMOJI_CALENDAR = '<tg-emoji emoji-id="5258105663359294787">🗓</tg-emoji>'
EMOJI_ARROW = '<tg-emoji emoji-id="5258438568291576769">➡️</tg-emoji>'


def send_notification(user, title, message, notif_type='info', extra_buttons=None):
    """Отправить уведомление пользователю"""
    if not user or not user.telegram_id or not user.telegram_notifications:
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
        
        reply_markup = get_ack_keyboard(notif.id)
        
        return send_telegram_message_sync(
            user.telegram_id,
            f"{EMOJI_BOLT} {title}\n\n{message}",
            reply_markup,
            parse_mode='HTML'
        )


def send_change_request_to_manager(change_request, manager):
    """Отправить уведомление менеджеру о запросе"""
    if not manager or not manager.telegram_id or not manager.telegram_notifications:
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
    
    reply_markup = get_approve_reject_keyboard(change_request.id)
    
    return send_telegram_message_sync(manager.telegram_id, message, reply_markup, parse_mode='HTML')


def send_lesson_reminder(lesson, minutes):
    """Отправить напоминание о занятии"""
    app = create_app()
    with app.app_context():
        from app.models import Lesson
        lesson = Lesson.query.get(lesson.id)
        if not lesson:
            return
        
        reply_markup = get_confirm_keyboard(lesson.id)
        
        # Ученику
        if lesson.student and lesson.student.user:
            send_telegram_message_sync(
                lesson.student.user.telegram_id,
                f"{EMOJI_BOLT} Напоминание о занятии через {minutes} мин!\n\n"
                f"Предмет: {lesson.student_subject.subject.full_name}\n"
                f"Репетитор: {lesson.tutor.full_name}\n"
                f"Дата: {lesson.scheduled_at.strftime('%d.%m.%Y %H:%M')}",
                reply_markup,
                parse_mode='HTML'
            )
        
        # Репетитору
        if lesson.tutor:
            send_telegram_message_sync(
                lesson.tutor.telegram_id,
                f"{EMOJI_BOLT} Напоминание о занятии через {minutes} мин!\n\n"
                f"Предмет: {lesson.student_subject.subject.full_name}\n"
                f"Ученик: {lesson.student.full_name}\n"
                f"Дата: {lesson.scheduled_at.strftime('%d.%m.%Y %H:%M')}",
                reply_markup,
                parse_mode='HTML'
            )