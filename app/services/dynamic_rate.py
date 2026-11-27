"""Динамическая ставка репетитора: база + нагрузка + удержание, коридор 600–1000 ₽.

Репетитор видит свою ставку и состав. Цену клиента и спред этот модуль наружу не отдаёт.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

PRESET_600 = {
    'rate_min': 600,
    'rate_max': 1000,
    'base': {'PROGRESS': 600, 'OGE': 650, 'EGE': 700},
    'ceil': {'PROGRESS': 900, 'OGE': 950, 'EGE': 1000},
    'load_thresholds': (10, 15, 20),
    'load_bonuses': (0, 50, 100, 150),
    'summer_thresholds': (5, 7.5, 10),
    'retention_thresholds': (60, 120, 180),
    'retention_bonuses': (0, 50, 100, 150),
}


def _band(value: float, thresholds: tuple, bonuses: tuple) -> int:
    bonus = bonuses[0]
    for threshold, step in zip(thresholds, bonuses[1:]):
        if value + 1e-9 >= threshold:
            bonus = step
        else:
            break
    return int(bonus)


def normalize_work_type(work_type: str) -> str:
    """Неизвестная категория не подменяется стандартной."""
    code = (work_type or '').strip().upper()
    if code not in ('OGE', 'EGE', 'PROGRESS'):
        raise ValueError(f'Неизвестная категория работ: {work_type or "пусто"}')
    return code


def context_for(tutor_id, student_id, at):
    """Нагрузка прошлого месяца и дни удержания связки. Разрыв больше 30 дней обнуляет старт."""
    from datetime import timedelta
    from app.models.lesson import Lesson
    from app.services.balance_service import BalanceService

    when = at.date() if hasattr(at, 'date') else at
    month_start = when.replace(day=1)
    prev_end = month_start - timedelta(days=1)
    prev_start = prev_end.replace(day=1)
    prev_lessons = Lesson.query.filter(
        Lesson.tutor_id == tutor_id,
        Lesson.is_trial == False,
        Lesson.is_rolled_back == False,
        Lesson.outcome.in_(BalanceService.PAID_OUTCOMES),
        Lesson.scheduled_at >= prev_start,
        Lesson.scheduled_at < month_start,
    ).all()
    hours = sum(float(item.duration_hours or 0) for item in prev_lessons)
    span_days = max((prev_end - prev_start).days + 1, 1)
    weekly = hours / span_days * 7

    active_days = 0
    if student_id:
        pair = Lesson.query.filter(
            Lesson.tutor_id == tutor_id,
            Lesson.student_id == student_id,
            Lesson.is_trial == False,
            Lesson.is_rolled_back == False,
            Lesson.outcome.in_(BalanceService.PAID_OUTCOMES),
            Lesson.scheduled_at <= at,
        ).order_by(Lesson.scheduled_at.asc()).all()
        start = None
        last = None
        for item in pair:
            if not item.scheduled_at:
                continue
            day = item.scheduled_at.date()
            if last is not None and (day - last).days > 30:
                start = day
            elif start is None:
                start = day
            last = day
        if last is not None and (when - last).days > 30:
            active_days = 0
        elif start is not None:
            active_days = max(0, (when - start).days)
    return round(weekly, 2), active_days, when.month in (6, 7, 8)


def quote_rate(
    work_type: str,
    weekly_hours: float,
    active_days: int,
    minutes: int,
    summer: bool = False,
) -> dict:
    """Считает ставку и начисление. Числа совпадают с тест-кейсами пресета 600–1000."""
    preset = PRESET_600
    kind = normalize_work_type(work_type)
    base = preset['base'][kind]
    thresholds = preset['summer_thresholds'] if summer else preset['load_thresholds']
    load_bonus = _band(float(weekly_hours or 0), thresholds, preset['load_bonuses'])
    retention_bonus = _band(int(active_days or 0), preset['retention_thresholds'], preset['retention_bonuses'])
    raw = base + load_bonus + retention_bonus
    ceiling = min(preset['rate_max'], preset['ceil'][kind])
    rate = max(preset['rate_min'], min(ceiling, raw))
    minutes = max(0, int(minutes or 0))
    payout = int((Decimal(rate) * Decimal(minutes) / Decimal(60)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    return {
        'work_type': kind,
        'base': base,
        'load_bonus': load_bonus,
        'retention_bonus': retention_bonus,
        'rate': rate,
        'minutes': minutes,
        'payout': payout,
        'clamped': rate != raw,
    }
