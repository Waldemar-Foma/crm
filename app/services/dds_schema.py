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

    Invoice.__table__.create(db.engine, checkfirst=True)
    InvoiceItem.__table__.create(db.engine, checkfirst=True)
    SubjectHourBalance.__table__.create(db.engine, checkfirst=True)

    _add_column('tochka_transactions', 'bank_operation_id', 'VARCHAR(120)')
    _add_column('tochka_transactions', 'line_items', 'TEXT')
    _add_column('tochka_transactions', 'purpose', 'VARCHAR(200)')
    _add_column('tochka_transactions', 'receipt_status', 'VARCHAR(40)')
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
