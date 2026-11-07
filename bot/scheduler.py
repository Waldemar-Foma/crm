import threading
import time
import logging
from datetime import datetime, timedelta
import schedule
from app import db
from app.models import Lesson, Invoice, Task
from app.models.enums import InvoiceStatus, TaskStatus
from bot.notifications import send_notification, send_lesson_reminder
from bot.max_notifications import (
    send_notification as send_max_notification_tpl,
    send_lesson_reminder as send_max_lesson_reminder,
)

logger = logging.getLogger(__name__)

_app = None


def check_lesson_reminders():
    """Проверка напоминаний о занятиях (дублируется в Telegram и MAX)"""
    global _app
    if not _app:
        return
    with _app.app_context():
        now = datetime.utcnow()

        # Через 30 минут
        target_30 = now + timedelta(minutes=30)
        lessons_30 = Lesson.query.filter(
            Lesson.scheduled_at.between(target_30 - timedelta(minutes=1), target_30 + timedelta(minutes=1)),
            Lesson.outcome.is_(None)
        ).all()

        for lesson in lessons_30:
            send_lesson_reminder(lesson, 30)
            send_max_lesson_reminder(lesson, 30)

        # Через 5 минут
        target_5 = now + timedelta(minutes=5)
        lessons_5 = Lesson.query.filter(
            Lesson.scheduled_at.between(target_5 - timedelta(minutes=1), target_5 + timedelta(minutes=1)),
            Lesson.outcome.is_(None)
        ).all()

        for lesson in lessons_5:
            send_lesson_reminder(lesson, 5)
            send_max_lesson_reminder(lesson, 5)


def check_expired_invoices():
    global _app
    if not _app:
        return
    with _app.app_context():
        now = datetime.utcnow()
        # Сравниваем напрямую с Enum (без .value)
        expired = Invoice.query.filter(
            Invoice.status == InvoiceStatus.CREATED,
            Invoice.expires_at < now
        ).all()

        for invoice in expired:
            invoice.status = InvoiceStatus.EXPIRED
            # Уведомляем ученика при наличии связи
            if invoice.student and invoice.student.user:
                send_notification(
                    invoice.student.user,
                    '💵 Счёт просрочен!',
                    f"Счёт #{invoice.id} просрочен\nСумма: {invoice.total_amount} ₽",
                    'danger'
                )
                send_max_notification_tpl(
                    invoice.student.user,
                    '💵 Счёт просрочен!',
                    f"Счёт #{invoice.id} просрочен\nСумма: {invoice.total_amount} ₽",
                    'danger'
                )

        _app.extensions['sqlalchemy'].db.session.commit()

def check_task_deadlines():
    """Проверка дедлайнов задач (дублируется в Telegram и MAX)"""
    global _app
    if not _app:
        return
    with _app.app_context():
        now = datetime.utcnow()
        urgent_tasks = Task.query.filter(
            Task.status != TaskStatus.DONE,
            Task.deadline.isnot(None),
            Task.deadline <= now
        ).all()

        for task in urgent_tasks:
            if task.assigned_to:
                send_notification(
                    task.assigned_to,
                    '⚡️ Дедлайн завтра!',
                    f"Задача '{task.title}' просрочена!",
                    'warning'
                )
                send_max_notification_tpl(
                    task.assigned_to,
                    '⚡️ Дедлайн завтра!',
                    f"Задача '{task.title}' просрочена!",
                    'warning'
                )

def run_scheduler():
    """Запуск планировщика в потоке"""
    logger.info("Scheduler started")

    schedule.every(1).minutes.do(check_lesson_reminders)
    schedule.every(1).hours.do(check_expired_invoices)
    schedule.every().day.at("10:00").do(check_task_deadlines)

    while True:
        try:
            schedule.run_pending()
            time.sleep(30)
        except Exception as e:
            logger.error(f"Ошибка в планировщике: {e}")
            time.sleep(60)


def start_scheduler(app):
    """
    Запуск планировщика в фоновом потоке.

    Планировщик дублирует напоминания в оба мессенджера (Telegram и MAX),
    поэтому его достаточно запустить один раз — из bot/bot.py (телеграм-бот)
    ИЛИ из run.py (если телеграм-бота решат не поднимать, а MAX должен
    получать напоминания всё равно). Двойной вызов start_scheduler безопасен
    не будет — не запускайте его из обоих мест одновременно.
    """
    global _app
    _app = app

    thread = threading.Thread(target=run_scheduler, daemon=True)
    thread.start()
    logger.info("Scheduler started in background")
