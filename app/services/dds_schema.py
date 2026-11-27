"""Создаёт таблицы и колонки денежного контура на уже существующей базе."""

from __future__ import annotations

import logging

from sqlalchemy import inspect, text

from app import db

logger = logging.getLogger(__name__)

_ready = False


def ensure_dds_schema() -> None:
    global _ready
    if _ready:
        return

    from app.models.invoice import Invoice, InvoiceItem
    from app.models.subject_hours import SubjectHourBalance
    from app.models.lesson_proposal import LessonProposal
    from app.models.tochka_transaction import TochkaWebhookEvent

    LessonProposal.__table__.create(db.engine, checkfirst=True)
    Invoice.__table__.create(db.engine, checkfirst=True)
    InvoiceItem.__table__.create(db.engine, checkfirst=True)
    SubjectHourBalance.__table__.create(db.engine, checkfirst=True)
    TochkaWebhookEvent.__table__.create(db.engine, checkfirst=True)

    _add_column('tochka_transactions', 'bank_operation_id', 'VARCHAR(120)')
    _add_column('tochka_transactions', 'line_items', 'TEXT')
    _add_column('tochka_transactions', 'purpose', 'VARCHAR(200)')
    _add_column('tochka_transactions', 'receipt_status', 'VARCHAR(40)')
    _add_column('leads', 'student_email', 'VARCHAR(100)')
    _add_column('leads', 'converted_at', 'DATETIME')
    _add_column('lessons', 'rate_work_type', 'VARCHAR(20)')
    _add_column('lessons', 'rate_base', 'INTEGER')
    _add_column('lessons', 'rate_load_bonus', 'INTEGER')
    _add_column('lessons', 'rate_retention_bonus', 'INTEGER')
    _add_column('lessons', 'rate_per_hour', 'INTEGER')
    _add_column('lessons', 'rate_minutes', 'INTEGER')
    _add_column('lessons', 'rate_weekly_hours', 'NUMERIC(8, 2)')
    _add_column('lessons', 'rate_active_days', 'INTEGER')
    _add_column('lessons', 'rate_summer', 'BOOLEAN')
    _add_column('lessons', 'client_amount_rub', 'INTEGER')
    _add_column('console_weekly_tasks', 'conducted_hours', 'NUMERIC(10, 2)')
    _ready = True


def _add_column(table: str, column: str, ddl_type: str) -> None:
    insp = inspect(db.engine)
    if table not in insp.get_table_names():
        return
    names = {c['name'] for c in insp.get_columns(table)}
    if column in names:
        return
    db.session.execute(text(f'ALTER TABLE {table} ADD COLUMN {column} {ddl_type}'))
    db.session.commit()
    logger.info('Добавлена колонка %s.%s', table, column)
