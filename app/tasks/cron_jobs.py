"""
Cron-задачи для интеграции с Консоль.Про.

Расписание (по ТЗ):
  - каждые 30 минут: check_task_assignments_and_contracts
      проверка откликов, статусов договоров, напоминания директору.
  - каждый час: poll_unpaid_acts → sync_payout_execution
      опрос актов, pay_act после согласия репетитора, валидация чеков НПД.
  - раз в сутки (06:00): create_period_tasks
      подготовка заданий на следующую неделю (за 2 дня до старта).

Все задачи оборачиваются в app.app_context(),
логируются и не валят процесс при исключении.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


# ============================================================
# Обёртки (запускают бизнес-логику в контексте приложения)
# ============================================================

def _safe_run(name: str, fn, *args, **kwargs) -> None:
    """Запускает fn в app_context с логированием ошибок."""
    from app import create_app
    app = create_app()
    with app.app_context():
        try:
            result = fn(*args, **kwargs)
            logger.info('[cron:%s] OK → %s', name, result)
        except Exception as e:
            logger.exception('[cron:%s] FAIL: %s', name, e)


def _console_configured() -> bool:
    from flask import current_app
    return bool(current_app.config.get('CONSOLE_API_TOKEN'))


def _run_if_console(name: str, fn) -> None:
    def _wrapped():
        if not _console_configured():
            return 'skip: нет CONSOLE_API_TOKEN'
        return fn()
    _safe_run(name, _wrapped)


def job_check_assignments() -> None:
    """Каждые 30 минут: проверка откликов и договоров."""
    from app.services.console_service import ConsoleService
    _run_if_console(
        'check_task_assignments_and_contracts',
        ConsoleService.check_task_assignments_and_contracts,
    )


def job_poll_unpaid_acts() -> None:
    """Каждый час: опрос актов, оплата, проверка чеков."""
    from app.services.console_service import ConsoleService
    _run_if_console('sync_payout_execution', ConsoleService.sync_payout_execution)


def job_create_period_tasks() -> None:
    """Задания по фактически проведённым и оплаченным часам. Без токена Консоли ничего не создаётся."""
    from app.models import User
    from app.models.enums import Role
    from app.services.console_service import ConsoleService

    def _run():
        if not _console_configured():
            return 'skip: нет CONSOLE_API_TOKEN'
        director = User.query.filter_by(role=Role.DIRECTOR.value, is_active=True).first()
        if not director:
            return 'skip: нет руководителя'
        return ConsoleService.issue_tasks_for_paid_hours(director.id)

    _safe_run('create_period_tasks', _run)


# ============================================================
# Инициализация APScheduler
# ============================================================

def init_scheduler() -> BackgroundScheduler:
    """
    Создаёт и запускает BackgroundScheduler с тремя задачами.
    Безопасен к повторному вызову (возвращает существующий).
    """
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return _scheduler

    _scheduler = BackgroundScheduler(
        timezone='Europe/Moscow',
        job_defaults={
            'coalesce': True,          # объединять пропущенные запуски
            'max_instances': 1,        # не запускать задачу параллельно с самой собой
            'misfire_grace_time': 300, # прощать опоздание до 5 минут
        },
    )

    # 1. Каждые 30 минут
    _scheduler.add_job(
        job_check_assignments,
        trigger=IntervalTrigger(minutes=30),
        id='console_check_assignments',
        name='Консоль: проверка откликов и договоров',
        replace_existing=True,
    )

    # 2. Каждый час
    _scheduler.add_job(
        job_poll_unpaid_acts,
        trigger=IntervalTrigger(hours=1),
        id='console_poll_acts',
        name='Консоль: опрос актов и оплата',
        replace_existing=True,
    )

    # 3. Раз в сутки в 06:00 (Мск)
    _scheduler.add_job(
        job_create_period_tasks,
        trigger=CronTrigger(hour=6, minute=0),
        id='console_create_period_tasks',
        name='Консоль: создание заданий на следующую неделю',
        replace_existing=True,
    )

    _scheduler.start()
    logger.info('APScheduler запущен: %d задач', len(_scheduler.get_jobs()))
    return _scheduler


def shutdown_scheduler() -> None:
    """Останавливает планировщик (вызывать при shutdown)."""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info('APScheduler остановлен')
    _scheduler = None